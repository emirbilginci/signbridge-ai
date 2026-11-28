"""SIGNBRIDGE AI sunucusu.

Çalıştırma (proje kök klasöründen):
    uvicorn backend.main:app --port 8000

Uç noktalar (ayrıntı: CLAUDE.md, "Arayüz–backend sözleşmesi"):
    WS   /ws           tarayıcı JPEG kare yollar, sunucu tahmin ve cümle yollar
    POST /feedback     Doğru/Yanlış geri bildirimi
    GET  /vocabulary   kelime listesi (id, Türkçe yazım, ton)
    GET  /health       sunucu ayakta mı, hangi sınıflandırıcı çalışıyor
    GET  /kayit        kayıt sayfası (web kamerasından eğitim verisi toplama)
    GET  /dataset      hangi işaretten kimin kaç tekrarı var
    POST /train        tanıyıcıyı güncel kayıtlarla yeniden kurar
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from collections import OrderedDict
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import base64
import urllib.request

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from backend import recording
from backend.classifier import TEMPLATES_PATH, KNNClassifier
from backend.recognizer import Classifier, Recognizer, StubClassifier
from backend.sentence import load_vocabulary
from ml.landmarks import HolisticExtractor

ROOT = Path(__file__).resolve().parent.parent
LOG_DIR = ROOT / "data" / "logs"  # data/ depoya girmez; kayıtlar yalnızca bu bilgisayarda kalır
MAX_SENTENCES = 500  # geri bildirim için bellekte tutulan son cümle sayısı
# SIGNBRIDGE_DEBUG=1 ile başlatılırsa sunucu teşhis satırları yazar ve gelen son
# kareyi data/logs/son_kare.jpg dosyasına (üzerine yazarak) kaydeder.
DEBUG = os.environ.get("SIGNBRIDGE_DEBUG") == "1"
DROP_STALE_FRAMES = True  # kuyrukta kare birikirse yalnızca sonuncuyu işle (testlerde kapatılır)

app = FastAPI(title="SIGNBRIDGE AI")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5500", "http://127.0.0.1:5500"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

# id -> cümle kaydı. Geri bildirim geldiğinde hangi tahmine ait olduğunu bulmak için.
SENTENCES: OrderedDict[str, dict] = OrderedDict()


@lru_cache
def load_real_classifier() -> KNNClassifier | None:
    """models/sign_templates.npz varsa gerçek tanıyıcıyı yükler (bir kez)."""
    return KNNClassifier.load() if TEMPLATES_PATH.exists() else None


def make_classifier() -> Classifier:
    """Şablon dosyası varsa gerçek tanıyıcı, yoksa sahte tahmin modu.

    Şablon dosyası `python ml/train.py` ile üretilir ve depoya girmez.
    """
    return load_real_classifier() or StubClassifier()


def now() -> float:
    """Karenin geliş zamanı (sn). Ayrı işlev olması testlerde saati değiştirmeyi sağlar."""
    return time.monotonic()


def make_extractor():
    return HolisticExtractor()


def remember_sentence(record: dict) -> None:
    record["time"] = datetime.now(timezone.utc).isoformat()
    SENTENCES[record["id"]] = record
    while len(SENTENCES) > MAX_SENTENCES:
        SENTENCES.popitem(last=False)


@app.get("/health")
def health() -> dict:
    classifier = make_classifier()
    return {"ok": True, "model": classifier.name, "stub": classifier.is_stub}


@app.get("/vocabulary")
def vocabulary() -> list[dict]:
    return load_vocabulary()


@app.get("/kayit")
def record_page() -> FileResponse:
    return FileResponse(Path(__file__).resolve().parent / "static" / "kayit.html", media_type="text/html")


@app.get("/dataset")
def dataset() -> dict:
    return recording.dataset_counts()


@app.post("/train")
def retrain() -> dict:
    """Şablon dosyasını güncel kayıtlarla yeniden üretir. Yeni bağlantılar yeni tanıyıcıyı kullanır."""
    from ml.train import train

    if not any(recording.LANDMARK_DIR.glob("*/*.npz")):
        raise HTTPException(status_code=400, detail="Hiç kayıt yok.")
    summary = train()
    load_real_classifier.cache_clear()
    return summary


class Feedback(BaseModel):
    id: str
    correct: bool
    corrected_text: str | None = None


class SmsRequest(BaseModel):
    text: str
    tone: str = "normal"
    to: str | None = None  # boşsa .env'deki SMS_TO kullanılır


# SMS API ayarları — .env dosyasına koy, koda yazma:
#   SMS_URL=https://smslogin.nac.com.tr:9588/sms/create
#   SMS_AUTH=<base64 kullanıcı:şifre>
#   SMS_SENDER=SIGNBRIDGE
#   SMS_TO=+905XXXXXXXXX   (varsayılan alıcı; frontend'den override edilebilir)
_SMS_URL = os.environ.get("SMS_URL", "")
_SMS_AUTH = os.environ.get("SMS_AUTH", "")
_SMS_SENDER = os.environ.get("SMS_SENDER", "SOLVELINE")
_SMS_TO_DEFAULT = os.environ.get("SMS_TO", "")


@app.post("/sms")
def send_sms(body: SmsRequest) -> dict:
    """SMS gönderir. SMS_URL ve SMS_AUTH env değişkenleri zorunlu."""
    if not _SMS_URL or not _SMS_AUTH:
        raise HTTPException(status_code=503, detail="SMS servisi yapılandırılmamış (SMS_URL / SMS_AUTH eksik).")
    to = (body.to or _SMS_TO_DEFAULT).strip()
    if not to:
        raise HTTPException(status_code=400, detail="Alıcı numara gerekli (SMS_TO env veya 'to' alanı).")

    # Acil cümlelere önek ekle
    prefix = "[ACİL] " if body.tone == "acil" else ""
    content = prefix + body.text + " — SIGNBRIDGE AI"

    payload = json.dumps({
        "type": 1,
        "sendingType": 0,
        "number": to,
        "sender": _SMS_SENDER,
        "title": "smsapi",
        "content": content,
        "encoding": 1,
    }).encode()

    req = urllib.request.Request(
        _SMS_URL,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": "Basic " + _SMS_AUTH,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            resp_body = resp.read()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"SMS API hatası: {exc}") from exc

    return {"ok": True, "to": to, "response": resp_body.decode(errors="replace")}


@app.post("/feedback")
def feedback(body: Feedback) -> dict:
    """Geri bildirimi dosyaya ekler. Kayıtlar eğitim verisine otomatik olarak girmez."""
    entry = {
        "id": body.id,
        "time": datetime.now(timezone.utc).isoformat(),
        "correct": body.correct,
        "corrected_text": (body.corrected_text or "").strip() or None,
        "prediction": SENTENCES.get(body.id),  # sunucu yeniden başladıysa None olabilir
    }
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    name = "correct_logs.jsonl" if body.correct else "error_logs.jsonl"
    with open(LOG_DIR / name, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return {"ok": True}


def handle_record_control(recognizer: Recognizer, data: dict) -> dict:
    """Kayıt sayfasından gelen record / record_stop / record_undo mesajlarını işler."""
    kind = data["type"]
    if kind == "record_stop":
        recognizer.on_segment = None
        recognizer.reset()
        return {"type": "record_state", "recording": False}

    label = str(data.get("label", ""))
    person = recording.clean_person(str(data.get("person", "")))
    if label not in recording.valid_labels():
        return {"type": "error", "message": f"Bilinmeyen işaret: {label}"}
    if not person:
        return {"type": "error", "message": "Kişi adı gerekli (harf ve rakam)."}

    if kind == "record_undo":
        return {"type": "recorded", "label": label, "person": person, "count": recording.delete_last(label, person), "undone": True}

    def on_segment(segment, size, fps) -> dict:
        hands = float((segment["lh"].any(axis=(1, 2)) | segment["rh"].any(axis=(1, 2))).mean())
        n = recording.save_segment(label, person, segment, size, fps)
        return {"type": "recorded", "label": label, "person": person, "count": n,
                "seconds": round(len(segment["pose"]) / fps, 1), "hands": round(hands, 2)}

    recognizer.reset()
    recognizer.on_segment = on_segment
    return {"type": "record_state", "recording": True, "label": label, "person": person, "count": recording.count(label, person)}


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket) -> None:
    await ws.accept()
    debug = (lambda line: print("[teşhis]", line, flush=True)) if DEBUG else None
    recognizer = Recognizer(make_extractor(), make_classifier(), on_sentence=remember_sentence, debug=debug)
    processed = 0

    # Okuyucu gelen her şeyi kuyruğa koyar; işleyici kuyrukta birden fazla kare
    # birikmişse yalnızca EN SONUNCUSUNU işler. Böylece kare işleme (30-60 ms)
    # kare gelişinden yavaş kalsa bile gecikme birikmez.
    queue: asyncio.Queue = asyncio.Queue()

    async def reader() -> None:
        try:
            while True:
                message = await ws.receive()
                if message["type"] == "websocket.disconnect":
                    break
                if message.get("bytes") is not None:
                    queue.put_nowait(("frame", message["bytes"], now()))
                elif message.get("text") is not None:
                    try:
                        data = json.loads(message["text"])
                    except json.JSONDecodeError:
                        continue
                    if isinstance(data, dict) and data.get("type") == "reset":
                        queue.put_nowait(("reset", None, 0.0))
                    elif isinstance(data, dict) and data.get("type") in ("record", "record_stop", "record_undo"):
                        queue.put_nowait(("control", data, 0.0))
                    # tanınmayan mesaj türleri yok sayılır
        finally:
            queue.put_nowait(("stop", None, 0.0))

    reader_task = asyncio.create_task(reader())
    try:
        running = True
        while running:
            items = [await queue.get()]
            while not queue.empty():
                items.append(queue.get_nowait())
            # Sırayla işle. Arka arkaya birikmiş karelerden yalnızca sonuncusu işlenir;
            # araya giren reset ya da kayıt komutu sırasını korur.
            for index, (kind, payload, t) in enumerate(items):
                if kind == "stop":
                    running = False
                    break
                if kind == "reset":
                    recognizer.reset()
                elif kind == "control":
                    await ws.send_json(handle_record_control(recognizer, payload))
                elif kind == "frame":
                    newer_frame_waiting = index + 1 < len(items) and items[index + 1][0] == "frame"
                    if DROP_STALE_FRAMES and newer_frame_waiting:
                        continue
                    processed += 1
                    if DEBUG and processed % 30 == 1:  # yaklaşık iki saniyede bir
                        LOG_DIR.mkdir(parents=True, exist_ok=True)
                        (LOG_DIR / "son_kare.jpg").write_bytes(payload)
                    for out in await asyncio.to_thread(recognizer.process_frame, payload, t):
                        await ws.send_json(out)
    except (WebSocketDisconnect, RuntimeError):
        pass  # bağlantı koptu
    finally:
        reader_task.cancel()
        recognizer.close()
