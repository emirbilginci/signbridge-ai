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
from backend.recognizer import SENTENCE_END, SIGN_DISCARD, SIGN_END, Recognizer, SignSegmenter, StubClassifier
from backend.sentence import build_sentence, tone_for, tr_lower
from ml.landmarks import N_FACE, N_HAND, N_POSE, hands_active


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
            out += rec.process_frame(jpeg(up), t)
            t += 1 / fps
    return out, t


# ---------- hands_active ----------

def test_hands_active():
    assert hands_active(fake_pose(True)[None])[0]
    assert not hands_active(fake_pose(False)[None])[0]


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


# ---------- HTTP ve WebSocket ----------

@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "make_extractor", FakeExtractor)
    monkeypatch.setattr(main, "LOG_DIR", tmp_path)
    main.SENTENCES.clear()
    return TestClient(main.app)


def test_health_and_vocabulary(client):
    assert client.get("/health").json() == {"ok": True, "model": "stub", "stub": True}
    vocab = client.get("/vocabulary").json()
    assert len(vocab) == 50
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

        send(True, 1.0); send(False, 0.6)
        first = ws.receive_json()
        assert first == {"type": "prediction", "gloss": "ACIL", "confidence": 1.0, "stub": True}
        send(True, 1.0); send(False, 0.6)
        assert ws.receive_json()["gloss"] == "YARDIM"
        send(False, 2.5)
        sentence = ws.receive_json()
        assert sentence["type"] == "sentence" and sentence["glosses"] == ["ACIL", "YARDIM"]

    # cümle kaydı geri bildirimle eşleşmeli
    client.post("/feedback", json={"id": sentence["id"], "correct": False, "corrected_text": "Acil yardım."})
    entry = json.loads((main.LOG_DIR / "error_logs.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert entry["prediction"]["glosses"] == ["ACIL", "YARDIM"] and entry["prediction"]["model"] == "stub"
