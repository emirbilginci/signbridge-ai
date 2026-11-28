"""Canlı karelerden işaretleri ayırır ve sınıflandırır.

Üç parça var:
- SignSegmenter : "eller yukarıda mı" bilgisinden işaretin ve cümlenin nerede
                  bittiğini bulur. Yalnızca zaman ve doğru/yanlış alır, bu
                  yüzden kamerasız test edilebilir.
- StubClassifier: model eğitilene kadar kullanılan SAHTE sınıflandırıcı.
- Recognizer    : JPEG kareyi alır, noktaları çıkarır, yukarıdaki ikisini
                  kullanarak arayüze gidecek mesajları üretir.

Çalışma varsayımı: kullanıcı her işaretten sonra ellerini kısa süre indirir.
Kesintisiz (sürekli) işaretleme bu sürümde ayrıştırılamaz.
"""

from __future__ import annotations

import uuid
from typing import Callable, Protocol

import cv2
import numpy as np

from backend.sentence import build_sentence
from ml.landmarks import hands_active

SIGN_END, SIGN_DISCARD, SENTENCE_END = "sign_end", "sign_discard", "sentence_end"


class SignSegmenter:
    """İşaret ve cümle sınırlarını bulan durum makinesi.

    min_len      : bundan kısa hareketler işaret sayılmaz (sn)
    min_gap      : eller bu kadar süre aşağıda kalırsa işaret bitmiş sayılır (sn)
    sentence_gap : son işaretten sonra bu kadar beklenirse cümle bitmiş sayılır (sn)
    """

    def __init__(self, min_len: float = 0.3, min_gap: float = 0.3, sentence_gap: float = 2.0) -> None:
        self.min_len, self.min_gap, self.sentence_gap = min_len, min_gap, sentence_gap
        self.reset()

    def reset(self) -> None:
        self.in_sign = False
        self._sign_start = 0.0
        self._last_active = 0.0
        self._last_sign_end: float | None = None  # cümlede bekleyen işaret varsa dolu

    def update(self, active: bool, t: float) -> list[str]:
        """Bir karenin bilgisini işler; oluşan olayların listesini döndürür."""
        events: list[str] = []
        if active:
            if not self.in_sign:
                self.in_sign = True
                self._sign_start = t
            self._last_active = t
            return events

        if self.in_sign and t - self._last_active >= self.min_gap:
            self.in_sign = False
            if self._last_active - self._sign_start >= self.min_len:
                events.append(SIGN_END)
                self._last_sign_end = self._last_active
            else:
                events.append(SIGN_DISCARD)
        if not self.in_sign and self._last_sign_end is not None and t - self._last_sign_end >= self.sentence_gap:
            events.append(SENTENCE_END)
            self._last_sign_end = None
        return events


class Classifier(Protocol):
    name: str
    is_stub: bool

    def classify(self, frames: dict[str, np.ndarray], size: tuple[int, int]) -> tuple[str, float]: ...
    def sentence_done(self) -> None: ...


class StubClassifier:
    """SAHTE sınıflandırıcı: videoya bakmaz, örnek cümlelerin işaretlerini sırayla verir.

    Amaç, model eğitilmeden önce arayüz ile sunucunun uçtan uca denenebilmesidir.
    Ürettiği mesajlarda "stub": true bulunur. Gerçek tanıma DEĞİLDİR.
    """

    name = "stub"
    is_stub = True
    SEQUENCES = [
        ["ACIL", "YARDIM", "ISTEMEK"],
        ["AILE", "NEREDE"],
        ["SU", "ISTEMEK"],
        ["DEPREM", "BEN", "YARALI"],
        ["HASTANE", "NEREDE"],
    ]

    def __init__(self) -> None:
        self._seq = 0
        self._pos = 0

    def classify(self, frames, size) -> tuple[str, float]:
        seq = self.SEQUENCES[self._seq % len(self.SEQUENCES)]
        gloss = seq[self._pos % len(seq)]
        self._pos += 1
        return gloss, 1.0

    def sentence_done(self) -> None:
        self._seq += 1
        self._pos = 0


class Recognizer:
    """Bir WebSocket bağlantısının bütün tanıma durumu."""

    def __init__(
        self,
        extractor,
        classifier: Classifier,
        on_sentence: Callable[[dict], None] | None = None,
        min_confidence: float = 0.6,
    ) -> None:
        self.extractor = extractor
        self.classifier = classifier
        self.on_sentence = on_sentence
        self.min_confidence = min_confidence
        self.segmenter = SignSegmenter()
        self._buffer: list[dict[str, np.ndarray]] = []
        self._glosses: list[str] = []
        self._confidences: list[float] = []
        self._last_ts_ms = -1

    def reset(self) -> None:
        self.segmenter.reset()
        self._buffer, self._glosses, self._confidences = [], [], []
        self.classifier.sentence_done()

    def close(self) -> None:
        self.extractor.close()

    def process_frame(self, jpeg: bytes, t: float) -> list[dict]:
        """Bir JPEG kareyi işler; arayüze gönderilecek mesajları döndürür. t saniye cinsindendir."""
        bgr = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_COLOR)
        if bgr is None:  # bozuk kare
            return []
        size = (bgr.shape[1], bgr.shape[0])
        ts_ms = max(int(t * 1000), self._last_ts_ms + 1)  # MediaPipe artan zaman ister
        self._last_ts_ms = ts_ms
        frame = self.extractor.process(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB), ts_ms)

        active = bool(hands_active(frame["pose"][None])[0])
        events = self.segmenter.update(active, t)
        if self.segmenter.in_sign:
            self._buffer.append(frame)

        messages: list[dict] = []
        for event in events:
            if event == SIGN_DISCARD:
                self._buffer = []
            elif event == SIGN_END:
                segment = {k: np.stack([f[k] for f in self._buffer]) for k in ("pose", "lh", "rh", "face")}
                self._buffer = []
                gloss, confidence = self.classifier.classify(segment, size)
                if confidence >= self.min_confidence:
                    self._glosses.append(gloss)
                    self._confidences.append(confidence)
                    messages.append(self._tag({"type": "prediction", "gloss": gloss, "confidence": round(confidence, 3)}))
            elif event == SENTENCE_END and self._glosses:
                text, tone = build_sentence(self._glosses)
                record = {
                    "id": uuid.uuid4().hex[:12],
                    "glosses": self._glosses,
                    "confidences": self._confidences,
                    "text": text,
                    "tone": tone,
                    "model": self.classifier.name,
                }
                if self.on_sentence:
                    self.on_sentence(record)
                messages.append(self._tag({"type": "sentence", "id": record["id"], "glosses": record["glosses"], "text": text, "tone": tone}))
                self._glosses, self._confidences = [], []
                self.classifier.sentence_done()
        return messages

    def _tag(self, message: dict) -> dict:
        if self.classifier.is_stub:
            message["stub"] = True
        return message
