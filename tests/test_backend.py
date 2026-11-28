"""Backend testleri. Çalıştırma (proje kök klasöründen):  pytest -q

Kamera ve gerçek insan gerektirmez: landmark çıkarıcı yerine, bileğin yukarıda
ya da aşağıda olduğu sahte pozlar üreten bir çıkarıcı kullanılır.
"""

import json

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

import backend.main as main
from backend import recording
from backend.classifier import KNNClassifier
from backend.recognizer import SENTENCE_END, SIGN_DISCARD, SIGN_END, Recognizer, SignSegmenter, StubClassifier
from backend.sentence import build_sentence, tone_for, tr_lower
from ml.landmarks import N_FACE, N_HAND, N_POSE, framing_state, hands_active


def fake_pose(up: bool) -> np.ndarray:
    pose = np.zeros((N_POSE, 4), np.float32)
    pose[:, 3] = 1
    pose[11, :2], pose[12, :2] = (0.6, 0.3), (0.4, 0.3)    # omuzlar
    pose[23, :2], pose[24, :2] = (0.58, 0.8), (0.42, 0.8)  # kalçalar
    pose[15, 1] = 0.85                                     # sol bilek aşağıda
    pose[16, 1] = 0.4 if up else 0.85                      # sağ bilek
    return pose


class FakeExtractor:
    """Karenin parlaklığına göre poz üretir: açık kare = el yukarıda."""

    def __init__(self):
        self.closed = False

    def process(self, rgb, timestamp_ms):
        return {
            "pose": fake_pose(bool(rgb.mean() > 127)),
            "lh": np.zeros((N_HAND, 3), np.float32),
            "rh": np.zeros((N_HAND, 3), np.float32),
            "face": np.zeros((N_FACE, 3), np.float32),
        }

    def close(self):
        self.closed = True


def jpeg(up: bool) -> bytes:
    ok, buf = cv2.imencode(".jpg", np.full((48, 64, 3), 255 if up else 0, np.uint8))
    return buf.tobytes()


def run(rec: Recognizer, pattern: list[tuple[bool, float]], fps: int = 15, t0: float = 0.0) -> tuple[list[dict], float]:
    """pattern: (el yukarıda mı, kaç saniye) listesi. Üretilen mesajları ve bitiş zamanını döndürür."""
    out, t = [], t0
    for up, seconds in pattern:
        for _ in range(int(seconds * fps)):
            out += [m for m in rec.process_frame(jpeg(up), t) if m["type"] != "status"]
            t += 1 / fps
    return out, t


# ---------- hands_active ----------

def test_hands_active():
    for aspect in (4 / 3, 9 / 16):  # yatay kamera ve dik telefon videosu
        assert hands_active(fake_pose(True)[None], aspect)[0]
        assert not hands_active(fake_pose(False)[None], aspect)[0]


# ---------- SignSegmenter ----------

def feed(seg, pattern, fps=15):
    events, t = [], 0.0
    for up, seconds in pattern:
        for _ in range(int(seconds * fps)):
            events += seg.update(up, t)
            t += 1 / fps
    return events


def test_segmenter_two_signs_then_sentence():
    events = feed(SignSegmenter(), [(False, 0.5), (True, 1.0), (False, 0.6), (True, 1.0), (False, 2.5)])
    assert events == [SIGN_END, SIGN_END, SENTENCE_END]


def test_segmenter_short_dip_does_not_split():
    events = feed(SignSegmenter(), [(True, 0.5), (False, 0.15), (True, 0.5), (False, 2.5)])
    assert events == [SIGN_END, SENTENCE_END]


def test_segmenter_too_short_movement_is_discarded():
    events = feed(SignSegmenter(), [(True, 0.15), (False, 3.0)])
    assert events == [SIGN_DISCARD]


def test_segmenter_overlong_movement_is_discarded_until_hands_drop():
    # 14 sn boyunca el yukarıda (sınır 12 sn): bir kez atılır, eller inmeden yeni işaret başlamaz.
    events = feed(SignSegmenter(), [(True, 14.0), (False, 0.5), (True, 1.0), (False, 2.0)])
    assert events == [SIGN_DISCARD, SIGN_END, SENTENCE_END]


def test_segmenter_no_sentence_without_signs():
    assert feed(SignSegmenter(), [(False, 5.0)]) == []


# ---------- cümle katmanı ----------

def test_sentence_from_scenario_table():
    assert build_sentence(["ACIL", "YARDIM", "ISTEMEK"]) == ("Acil yardım istiyorum.", "acil")
    assert build_sentence(["AILE", "NEREDE"]) == ("Ailem nerede?", "soru")


def test_sentence_fallback_shows_turkish_words():
    text, tone = build_sentence(["AGRI", "ILAC", "ISTEMEK"])
    assert text == "Ağrı ilaç istemek"
    assert tone == "normal"


def test_tone_priority_and_turkish_lower():
    assert tone_for(["NEREDE", "YANGIN"]) == "acil"
    assert tone_for(["SU"]) == "normal"
    assert tr_lower("İlaç") == "ilaç" and tr_lower("ISI") == "ısı"


def test_whole_sentence_class_uses_its_own_text():
    # CUMLE_02..08 (PDF güncel hali); CUMLE_09 kaldırıldı
    assert build_sentence(["CUMLE_04"]) == ("Annem içeride.", "acil")
    assert build_sentence(["CUMLE_05"]) == ("Şeker hastalığım var.", "normal")
    assert build_sentence(["CUMLE_07"]) == ("Yumurtaya alerjim var.", "acil")
    assert build_sentence(["CUMLE_08"]) == ("Hamileyim.", "normal")
    assert build_sentence(["MERHABA", "CUMLE_08"])[0] == "Merhaba Hamileyim."


def test_sentence_joins_fingerspelled_letters():
    assert build_sentence(["HARF_A", "HARF_B", "HARF_C_CENGELLI"])[0] == "ABÇ"
    assert build_sentence(["MERHABA", "HARF_I_NOKTASIZ", "HARF_I_NOKTALI", "EVET"])[0] == "Merhaba Iİ evet"


# ---------- gerçek sınıflandırıcı (yapay şablonlarla) ----------

def test_knn_classifier_nearest_reject_and_confidence():
    X = np.array([[0.0, 0.0], [0.2, 0.0], [10.0, 0.0], [10.2, 0.0]], np.float32)
    clf = KNNClassifier(X, ["A", "A", "B", "B"], reject_distance=3.0)
    label, conf = clf.predict(np.array([0.1, 0.0], np.float32))
    assert label == "A" and conf > 0.99
    label, conf = clf.predict(np.array([5.05, 0.0], np.float32))  # ikisinin ortası ve uzak
    assert conf == 0.0                                            # tanınmadı
    clf_wide = KNNClassifier(X, ["A", "A", "B", "B"], reject_distance=100.0)
    assert 0.4 < clf_wide.predict(np.array([5.1, 0.0], np.float32))[1] < 0.6  # kararsız -> düşük güven


class FixedClassifier:
    """Her çağrıda sıradaki (etiket, güven) çiftini verir."""
    name, is_stub = "fixed", False

    def __init__(self, answers):
        self.answers = list(answers)
        self.lengths = []

    def classify(self, frames, size):
        self.lengths.append(len(frames["pose"]))
        return self.answers.pop(0)

    def sentence_done(self):
        pass


def test_recognizer_hides_low_confidence_and_idle_class():
    clf = FixedClassifier([("MERHABA", 0.9), ("EVET", 0.3), ("BOS", 0.95), ("HAYIR", 0.8)])
    rec = Recognizer(FakeExtractor(), clf)
    out, _ = run(rec, [(True, 1.0), (False, 0.6)] * 4 + [(False, 2.5)])
    assert [m.get("gloss") for m in out if m["type"] == "prediction"] == ["MERHABA", "HAYIR"]
    assert out[-1]["type"] == "sentence" and out[-1]["glosses"] == ["MERHABA", "HAYIR"]
    assert "stub" not in out[0]  # gerçek sınıflandırıcıda sahte işareti olmaz


def test_recognizer_segment_matches_training_trim():
    # 15 fps, 1 sn işaret: 15 aktif kare + sonda PAD (0,15 sn) payı. İlk işaretten
    # önce kare olmadığı için baş payı yok; ikinci işarette baş payı da eklenir.
    clf = FixedClassifier([("EVET", 0.9), ("EVET", 0.9)])
    rec = Recognizer(FakeExtractor(), clf)
    run(rec, [(True, 1.0), (False, 0.6), (True, 1.0), (False, 0.6)])
    assert clf.lengths[0] in (17, 18)
    assert clf.lengths[1] in (19, 20, 21)


# ---------- Recognizer ----------

def test_recognizer_emits_predictions_then_sentence():
    saved = []
    rec = Recognizer(FakeExtractor(), StubClassifier(), on_sentence=saved.append)
    out, _ = run(rec, [(False, 0.5), (True, 1.0), (False, 0.6), (True, 1.0), (False, 0.6), (True, 1.0), (False, 2.5)])
    assert [m["type"] for m in out] == ["prediction", "prediction", "prediction", "sentence"]
    assert [m["gloss"] for m in out[:3]] == ["ACIL", "YARDIM", "ISTEMEK"]
    sentence = out[3]
    assert sentence["glosses"] == ["ACIL", "YARDIM", "ISTEMEK"]
    assert sentence["text"] == "Acil yardım istiyorum." and sentence["tone"] == "acil"
    assert all(m["stub"] is True for m in out)  # sahte tahmin olduğu belli olmalı
    assert saved and saved[0]["id"] == sentence["id"]


def test_recognizer_reset_clears_pending_signs():
    rec = Recognizer(FakeExtractor(), StubClassifier())
    out, t = run(rec, [(True, 1.0), (False, 0.6)])
    assert [m["type"] for m in out] == ["prediction"]
    rec.reset()
    out, _ = run(rec, [(False, 3.0)], t0=t)
    assert out == []  # bekleyen işaret silindi, cümle çıkmamalı


def test_recognizer_ignores_broken_frame():
    rec = Recognizer(FakeExtractor(), StubClassifier())
    assert rec.process_frame(b"jpeg degil", 0.0) == []


def test_framing_state_and_status_message():
    ok_pose = fake_pose(False)                       # omuzlar y=0.3: altında bol yer var
    assert framing_state(ok_pose, 4 / 3) == "ok"
    close = fake_pose(False); close[11, 1] = close[12, 1] = 0.9  # omuzlar görüntünün dibinde
    assert framing_state(close, 4 / 3) == "too_close"
    nobody = np.zeros((N_POSE, 4), np.float32)
    assert framing_state(nobody, 4 / 3) == "no_person"

    rec = Recognizer(FakeExtractor(), StubClassifier())
    out = []
    for i in range(30):
        out += rec.process_frame(jpeg(False), i / 15)
    assert [m for m in out if m["type"] == "status"] == [{"type": "status", "framing": "ok"}]  # bir kez


# ---------- kayıt modu ----------

def test_clean_person():
    assert recording.clean_person("Ayşe K.") == "aysek"
    assert recording.clean_person("../../etc") == "etc"   # klasör dışına çıkılamaz
    assert recording.clean_person("IŞIK") == "isik"
    assert recording.clean_person("  ") == ""


def fake_segment(n=10):
    return {"pose": np.zeros((n, N_POSE, 4), np.float32), "lh": np.zeros((n, N_HAND, 3), np.float32),
            "rh": np.zeros((n, N_HAND, 3), np.float32), "face": np.zeros((n, N_FACE, 3), np.float32)}


def test_recording_save_count_undo(monkeypatch, tmp_path):
    monkeypatch.setattr(recording, "LANDMARK_DIR", tmp_path)
    assert recording.save_segment("MERHABA", "emir", fake_segment(), (640, 480), 15.0) == 1
    assert recording.save_segment("MERHABA", "emir", fake_segment(), (640, 480), 15.0) == 2
    assert recording.save_segment("MERHABA", "ayse", fake_segment(), (640, 480), 15.0) == 1
    assert recording.dataset_counts() == {"MERHABA": {"ayse": 1, "emir": 2}}
    saved = np.load(tmp_path / "MERHABA" / "emir_02.npz")
    assert saved["pose"].shape == (10, N_POSE, 4) and list(saved["size"]) == [640, 480]
    assert recording.delete_last("MERHABA", "emir") == 1
    assert recording.save_segment("MERHABA", "emir", fake_segment(), (640, 480), 15.0) == 2  # numara yeniden kullanılır
    with pytest.raises(ValueError):
        recording.save_segment("OLMAYAN_ISARET", "emir", fake_segment(), (640, 480), 15.0)
    with pytest.raises(ValueError):
        recording.save_segment("MERHABA", "../x", fake_segment(), (640, 480), 15.0)


# ---------- HTTP ve WebSocket ----------

@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "make_extractor", FakeExtractor)
    monkeypatch.setattr(main, "make_classifier", StubClassifier)  # bilgisayarda şablon dosyası olsa da sahte mod
    monkeypatch.setattr(main, "LOG_DIR", tmp_path)
    main.SENTENCES.clear()
    return TestClient(main.app)


def test_health_and_vocabulary(client):
    assert client.get("/health").json() == {"ok": True, "model": "stub", "stub": True}
    vocab = client.get("/vocabulary").json()
    assert len(vocab) >= 50 and len({v["id"] for v in vocab}) == len(vocab)  # id'ler benzersiz
    assert {"id": "AGRI", "turkce": "Ağrı", "ton": "normal"} in vocab


def test_cors_allows_frontend_origin(client):
    r = client.options("/feedback", headers={"Origin": "http://localhost:5500", "Access-Control-Request-Method": "POST"})
    assert r.headers["access-control-allow-origin"] == "http://localhost:5500"
    r = client.options("/feedback", headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in r.headers


def test_feedback_is_logged(client, tmp_path):
    assert client.post("/feedback", json={"id": "x1", "correct": True}).json() == {"ok": True}
    assert client.post("/feedback", json={"id": "x2", "correct": False, "corrected_text": ""}).json() == {"ok": True}
    assert client.post("/feedback", json={"id": "x3", "correct": False, "corrected_text": " Su istiyorum. "}).json() == {"ok": True}
    correct = [json.loads(line) for line in (tmp_path / "correct_logs.jsonl").read_text(encoding="utf-8").splitlines()]
    errors = [json.loads(line) for line in (tmp_path / "error_logs.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [e["id"] for e in correct] == ["x1"]
    assert [e["corrected_text"] for e in errors] == [None, "Su istiyorum."]
    assert client.post("/feedback", json={"correct": True}).status_code == 422  # id zorunlu


def test_websocket_end_to_end(client, monkeypatch):
    # Gerçek zamana bağlı kalmamak için sunucunun saatini kare başına 1/15 sn ilerlet.
    clock = {"t": 0.0}

    def fake_monotonic():
        clock["t"] += 1 / 15
        return clock["t"]

    monkeypatch.setattr(main, "now", fake_monotonic)
    # Test kareleri bir anda yollar; hiçbiri atlanmasın ki sonuç her seferinde aynı olsun.
    monkeypatch.setattr(main, "DROP_STALE_FRAMES", False)

    with client.websocket_connect("/ws") as ws:
        ws.send_text("bozuk json {")                      # yok sayılmalı
        ws.send_text(json.dumps({"type": "bilinmeyen"}))  # yok sayılmalı

        def send(up, seconds):
            for _ in range(int(seconds * 15)):
                ws.send_bytes(jpeg(up))

        def receive():
            while True:
                m = ws.receive_json()
                if m["type"] != "status":
                    return m

        send(True, 1.0); send(False, 0.6)
        first = receive()
        assert first == {"type": "prediction", "gloss": "ACIL", "confidence": 1.0, "stub": True}
        send(True, 1.0); send(False, 0.6)
        assert receive()["gloss"] == "YARDIM"
        send(False, 2.5)
        sentence = receive()
        assert sentence["type"] == "sentence" and sentence["glosses"] == ["ACIL", "YARDIM"]

    # cümle kaydı geri bildirimle eşleşmeli
    client.post("/feedback", json={"id": sentence["id"], "correct": False, "corrected_text": "Acil yardım."})
    entry = json.loads((main.LOG_DIR / "error_logs.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert entry["prediction"]["glosses"] == ["ACIL", "YARDIM"] and entry["prediction"]["model"] == "stub"


def test_record_page_and_dataset(client, monkeypatch, tmp_path):
    monkeypatch.setattr(recording, "LANDMARK_DIR", tmp_path)
    page = client.get("/kayit")
    assert page.status_code == 200 and "Kaydı başlat" in page.text
    assert client.get("/dataset").json() == {}
    assert client.post("/train").status_code == 400  # kayıt yokken eğitim yapılmaz


def test_websocket_record_mode(client, monkeypatch, tmp_path):
    monkeypatch.setattr(recording, "LANDMARK_DIR", tmp_path)
    monkeypatch.setattr(main, "DROP_STALE_FRAMES", False)
    clock = {"t": 0.0}

    def fake_now():
        clock["t"] += 1 / 15
        return clock["t"]

    monkeypatch.setattr(main, "now", fake_now)
    with client.websocket_connect("/ws") as ws:
        def receive(kind):
            while True:
                m = ws.receive_json()
                if m["type"] == kind:
                    return m

        def sign():
            for up, seconds in ((True, 1.0), (False, 0.6)):
                for _ in range(int(seconds * 15)):
                    ws.send_bytes(jpeg(up))

        ws.send_text(json.dumps({"type": "record", "label": "YOK_BOYLE", "person": "emir"}))
        assert receive("error")["message"].startswith("Bilinmeyen işaret")
        ws.send_text(json.dumps({"type": "record", "label": "MERHABA", "person": "Emir"}))
        assert receive("record_state") == {"type": "record_state", "recording": True, "label": "MERHABA", "person": "emir", "count": 0}
        sign()
        first = receive("recorded")
        assert first["count"] == 1 and first["label"] == "MERHABA" and first["person"] == "emir"
        sign()
        assert receive("recorded")["count"] == 2
        ws.send_text(json.dumps({"type": "record_undo", "label": "MERHABA", "person": "emir"}))
        assert receive("recorded") == {"type": "recorded", "label": "MERHABA", "person": "emir", "count": 1, "undone": True}
        ws.send_text(json.dumps({"type": "record_stop"}))
        assert receive("record_state") == {"type": "record_state", "recording": False}
        sign()  # kayıt kapalı: artık sınıflandırılır, kaydedilmez
        assert receive("prediction")["stub"] is True
    assert sorted(p.name for p in (tmp_path / "MERHABA").glob("*.npz")) == ["emir_01.npz"]
