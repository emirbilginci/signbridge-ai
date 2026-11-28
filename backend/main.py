"""SIGNBRIDGE AI sunucusu.

Çalıştırma (proje kök klasöründen):
    uvicorn backend.main:app --port 8000

Uç noktalar (ayrıntı: CLAUDE.md, "Arayüz–backend sözleşmesi"):
    WS   /ws           tarayıcı JPEG kare yollar, sunucu tahmin ve cümle yollar
    POST /feedback     Doğru/Yanlış geri bildirimi
    GET  /vocabulary   kelime listesi (id, Türkçe yazım, ton)
    GET  /health       sunucu ayakta mı, hangi sınıflandırıcı çalışıyor
"""

from __future__ import annotations

import asyncio
import json
import time
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from backend.recognizer import Classifier, Recognizer, StubClassifier
from backend.sentence import load_vocabulary
from ml.landmarks import HolisticExtractor

ROOT = Path(__file__).resolve().parent.parent
LOG_DIR = ROOT / "data" / "logs"  # data/ depoya girmez; kayıtlar yalnızca bu bilgisayarda kalır
MAX_SENTENCES = 500  # geri bildirim için bellekte tutulan son cümle sayısı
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


def make_classifier() -> Classifier:
    """Eğitilmiş model hazır olunca burada yüklenecek. Şimdilik sahte sınıflandırıcı."""
    return StubClassifier()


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


class Feedback(BaseModel):
    id: str
    correct: bool
    corrected_text: str | None = None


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


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket) -> None:
    await ws.accept()
    recognizer = Recognizer(make_extractor(), make_classifier(), on_sentence=remember_sentence)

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
            frames: list[tuple[bytes, float]] = []
            for kind, payload, t in items:
                if kind == "frame":
                    if DROP_STALE_FRAMES:
                        frames = [(payload, t)]  # eskisinin üzerine yazar
                    else:
                        frames.append((payload, t))
                elif kind == "reset":
                    recognizer.reset()
                    frames = []
                elif kind == "stop":
                    running = False
            for payload, t in frames if running else []:
                for out in await asyncio.to_thread(recognizer.process_frame, payload, t):
                    await ws.send_json(out)
    except (WebSocketDisconnect, RuntimeError):
        pass  # bağlantı koptu
    finally:
        reader_task.cancel()
        recognizer.close()
