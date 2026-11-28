"""Gerçek sınıflandırıcı: en yakın şablon.

Kaydedilmiş her tekrar bir "şablon"dur. Yeni gelen işaret, özellik uzayında
kendisine en çok benzeyen şablonun etiketini alır. Sinir ağı eğitimi yoktur;
işaret başına 5-10 tekrar gibi az veriyle çalışması ve neden o kararı
verdiğinin açıklanabilmesi için bu yöntem seçildi.

Güven değeri kalibre edilmiş bir olasılık DEĞİLDİR. İki şeye bakar:
- En yakın şablon çok uzaksa (reject_distance) işaret tanınmamış sayılır.
- En yakın işaret ile ikinci en yakın işaret birbirine ne kadar yakınsa
  güven o kadar düşer.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from ml.features import segment_features

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES_PATH = ROOT / "models" / "sign_templates.npz"


class KNNClassifier:
    is_stub = False

    def __init__(self, X: np.ndarray, labels: list[str], reject_distance: float, temperature: float = 1.0, name: str = "knn") -> None:
        self.X = X.astype(np.float32)
        self.labels = np.array(labels)
        self.classes = sorted(set(labels))
        self.reject_distance = float(reject_distance)
        self.temperature = float(temperature)
        self.name = name

    @classmethod
    def load(cls, path: Path = TEMPLATES_PATH) -> "KNNClassifier":
        d = np.load(path, allow_pickle=False)
        return cls(d["X"], [str(s) for s in d["labels"]], float(d["reject_distance"]), float(d["temperature"]), str(d["name"]))

    def class_distances(self, x: np.ndarray) -> dict[str, float]:
        """Her işaret için, o işaretin en yakın şablonuna uzaklık."""
        dist = np.linalg.norm(self.X - x, axis=1)
        return {c: float(dist[self.labels == c].min()) for c in self.classes}

    def predict(self, x: np.ndarray) -> tuple[str, float]:
        per_class = self.class_distances(x)
        best = min(per_class, key=per_class.get)
        d_best = per_class[best]
        if d_best > self.reject_distance:
            return best, 0.0
        scores = np.array([-(d - d_best) / self.temperature for d in per_class.values()])
        confidence = float(1.0 / np.exp(scores).sum())  # softmax'ta en iyinin payı
        return best, confidence

    def classify(self, frames: dict[str, np.ndarray], size) -> tuple[str, float]:
        return self.predict(segment_features(frames, size).ravel())

    def sentence_done(self) -> None:  # durum tutmaz
        pass
