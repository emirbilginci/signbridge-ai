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
from collections import deque
from typing import Callable, Protocol

import cv2
import numpy as np

from backend.sentence import build_sentence
from ml.landmarks import framing_state, hands_active, wrist_level

SIGN_END, SIGN_DISCARD, SENTENCE_END = "sign_end", "sign_discard", "sentence_end"
PAD = 0.15  # işaretin başına ve sonuna eklenen pay (sn); ml/extract_landmarks.py --pad ile aynı olmalı
IDLE_GLOSS = "BOS"  # "işaret yok" sınıfı; arayüze gönderilmez


class SignSegmenter:
    """İşaret ve cümle sınırlarını bulan durum makinesi.

    min_len      : bundan kısa hareketler işaret sayılmaz (sn)
    min_gap      : eller bu kadar süre aşağıda kalırsa işaret bitmiş sayılır (sn)
    sentence_gap : son işaretten sonra bu kadar beklenirse cümle bitmiş sayılır (sn)
    max_len      : eller bundan uzun süre yukarıda kalırsa bu bir işaret ya da cümle değildir
                   (kişi elini çenesine dayamış, masaya koymuş olabilir); hareket
                   atılır ve eller inene kadar yeni işaret başlatılmaz (sn)
    """

    def __init__(self, min_len: float = 0.3, min_gap: float = 0.3, sentence_gap: float = 1.2, max_len: float = 12.0) -> None:
        self.min_len, self.min_gap, self.sentence_gap, self.max_len = min_len, min_gap, sentence_gap, max_len
        self.reset()

    def reset(self) -> None:
        self.in_sign = False
        self._blocked = False  # çok uzun süren hareketten sonra, eller inene kadar bekle
        self._sign_start = 0.0
        self.last_active = 0.0
        self._last_sign_end: float | None = None  # cümlede bekleyen işaret varsa dolu

    def update(self, active: bool, t: float) -> list[str]:
        """Bir karenin bilgisini işler; oluşan olayların listesini döndürür."""
        events: list[str] = []
        if active:
            if self._blocked:
                return events
            if not self.in_sign:
                self.in_sign = True
                self._sign_start = t
            self.last_active = t
            if t - self._sign_start > self.max_len:
                self.in_sign = False
                self._blocked = True
                events.append(SIGN_DISCARD)
            return events
        self._blocked = False

        if self.in_sign and t - self.last_active >= self.min_gap:
            self.in_sign = False
            if self.last_active - self._sign_start >= self.min_len:
                events.append(SIGN_END)
                self._last_sign_end = self.last_active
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
        min_confidence: float = 0.5,
        debug: Callable[[str], None] | None = None,
    ) -> None:
        self.extractor = extractor
        self.classifier = classifier
        self.on_sentence = on_sentence
        self.min_confidence = min_confidence
        self.debug = debug  # verilirse teşhis satırları buraya yazılır
        # Kayıt modu: doluysa tamamlanan işaret sınıflandırılmaz, bu işleve verilir.
        # İmza: on_segment(segment, size, fps) -> arayüze gidecek mesaj (ya da None)
        self.on_segment: Callable[[dict, tuple[int, int], float], dict | None] | None = None
        self._frame_no = 0
        self._framing: str | None = None       # arayüze en son bildirilen kadraj durumu
        self._framing_votes: deque[str] = deque(maxlen=10)
        self.segmenter = SignSegmenter()
        # (zaman, kare) çiftleri. _pre: işaret başlamadan hemen önceki kareler.
        self._buffer: list[tuple[float, dict[str, np.ndarray]]] = []
        self._pre: deque[tuple[float, dict[str, np.ndarray]]] = deque()
        self._glosses: list[str] = []
        self._confidences: list[float] = []
        self._last_ts_ms = -1

    def reset(self) -> None:
        self.segmenter.reset()
        self._buffer, self._glosses, self._confidences = [], [], []
        self._pre.clear()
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

        active = bool(hands_active(frame["pose"][None], size[0] / size[1])[0])
        self._frame_no += 1
        messages: list[dict] = []
        # Kadraj durumu: son 10 karenin hepsi aynı şeyi söylüyorsa ve bu, en son
        # bildirilenden farklıysa arayüze haber ver (titreşen uyarı olmasın).
        self._framing_votes.append(framing_state(frame["pose"], size[0] / size[1]))
        if len(self._framing_votes) == self._framing_votes.maxlen and len(set(self._framing_votes)) == 1:
            if self._framing_votes[0] != self._framing:
                self._framing = self._framing_votes[0]
                messages.append({"type": "status", "framing": self._framing})
                if self.debug:
                    self.debug(f"kadraj: {self._framing}")
        if self.debug and self._frame_no % 15 == 1:  # yaklaşık saniyede bir
            level = float(wrist_level(frame["pose"][None], size[0] / size[1])[0])
            hands = int(frame["lh"].any()) + int(frame["rh"].any())
            self.debug(
                f"kare {self._frame_no} {size[0]}x{size[1]} | poz {'var' if frame['pose'].any() else 'YOK'}"
                f" | bilek seviyesi {level:.2f} (1.0 altı = el yukarıda) | görülen el {hands}"
                f" | aktif {active} | işarette {self.segmenter.in_sign}"
            )
        was_in_sign = self.segmenter.in_sign
        events = self.segmenter.update(active, t)
        if self.segmenter.in_sign:
            if not was_in_sign:  # işaret şimdi başladı: önceki PAD saniyeyi de al
                self._buffer = [item for item in self._pre if t - item[0] <= PAD]
            self._buffer.append((t, frame))
        self._pre.append((t, frame))
        while self._pre and t - self._pre[0][0] > PAD:
            self._pre.popleft()

        for event in events:
            if event == SIGN_DISCARD:
                self._buffer = []
                if self.debug:
                    self.debug("çok kısa ya da çok uzun hareket, işaret sayılmadı")
            elif event == SIGN_END:
                # Eğitim verisiyle aynı kesim: son aktif kareden PAD saniye sonrasına kadar.
                end = self.segmenter.last_active + PAD
                times = [ft for ft, _ in self._buffer if ft <= end]
                kept = [f for ft, f in self._buffer if ft <= end]
                self._buffer = []
                if self.on_segment is not None:  # kayıt modu
                    full = {k: np.stack([f[k] for f in kept]) for k in ("pose", "lh", "rh", "face")}
                    fps = (len(times) - 1) / (times[-1] - times[0]) if len(times) > 1 and times[-1] > times[0] else 15.0
                    reply = self.on_segment(full, size, fps)
                    if reply:
                        messages.append(reply)
                    continue
                segment = {k: np.stack([f[k] for f in kept]) for k in ("pose", "lh", "rh")}
                gloss, confidence = self.classifier.classify(segment, size)
                if self.debug:
                    shown = gloss != IDLE_GLOSS and confidence >= self.min_confidence
                    self.debug(f"işaret bitti: {len(kept)} kare -> {gloss} güven {confidence:.2f} -> {'GÖSTERİLDİ' if shown else 'gösterilmedi'}{self._debug_ranking(segment, size)}")
                if gloss != IDLE_GLOSS and confidence >= self.min_confidence:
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

    def _debug_ranking(self, segment, size) -> str:
        """En yakın üç işaret ve uzaklıkları (yalnızca gerçek sınıflandırıcıda)."""
        if not hasattr(self.classifier, "class_distances"):
            return ""
        from ml.features import segment_features

        dist = self.classifier.class_distances(segment_features(segment, size).ravel())
        top = sorted(dist.items(), key=lambda kv: kv[1])[:3]
        return " | en yakınlar: " + ", ".join(f"{g} {d:.1f}" for g, d in top) + f" (ret eşiği {self.classifier.reject_distance:.1f})"

    def _tag(self, message: dict) -> dict:
        if self.classifier.is_stub:
            message["stub"] = True
        return message
