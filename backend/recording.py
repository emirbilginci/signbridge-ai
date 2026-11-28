"""Kayıt modu: canlı kameradan gelen tekrarları eğitim verisine ekler.

Kişi web kamerasının önünde bir işareti art arda yapar; sunucu her tekrarı
(ellerin kalkıp inmesinden) ayırır ve data/landmarks/<ISARET>/<kisi>_<no>.npz
olarak kaydeder. Dosya biçimi ml/extract_landmarks.py ile aynıdır, bu yüzden
telefonla çekilen videolardan gelen tekrarlarla birlikte kullanılabilir.

Görüntü kaydedilmez; yalnızca iskelet noktaları saklanır.
"""

from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

import numpy as np

from backend.sentence import load_vocabulary

ROOT = Path(__file__).resolve().parent.parent
LANDMARK_DIR = ROOT / "data" / "landmarks"
IDLE_LABEL = "BOS"  # "işaret yok": rastgele hareketler bu adla kaydedilir


def valid_labels() -> set[str]:
    return {v["id"] for v in load_vocabulary()} | {IDLE_LABEL}


def clean_person(name: str) -> str:
    """Kişi adını dosya adında güvenle kullanılacak hâle getirir: 'Ayşe K.' -> 'aysek'."""
    table = str.maketrans("çğıöşüÇĞİÖŞÜI", "cgiosuCGIOSUI")
    cleaned = re.sub(r"[^a-z0-9]", "", name.translate(table).lower())
    return cleaned[:20]


def _files(label: str, person: str) -> list[Path]:
    return sorted((LANDMARK_DIR / label).glob(f"{person}_*.npz"))


def count(label: str, person: str) -> int:
    return len(_files(label, person))


def save_segment(label: str, person: str, segment: dict[str, np.ndarray], size, fps: float) -> int:
    """Tekrarı kaydeder; o kişi ve işaret için toplam tekrar sayısını döndürür."""
    if label not in valid_labels():
        raise ValueError(f"Bilinmeyen işaret: {label}")
    if not person or person != clean_person(person):
        raise ValueError("Geçersiz kişi adı")
    folder = LANDMARK_DIR / label
    folder.mkdir(parents=True, exist_ok=True)
    existing = _files(label, person)
    last = max((int(p.stem.rsplit("_", 1)[1]) for p in existing), default=0)
    np.savez_compressed(
        folder / f"{person}_{last + 1:02d}.npz",
        fps=np.float32(fps),
        size=np.array(size, dtype=np.int32),
        **{k: segment[k] for k in ("pose", "lh", "rh", "face")},
    )
    return len(existing) + 1


def delete_last(label: str, person: str) -> int:
    """O kişi ve işaret için en son kaydedilen tekrarı siler; kalan sayıyı döndürür."""
    if label not in valid_labels() or person != clean_person(person):
        raise ValueError("Geçersiz işaret ya da kişi")
    existing = _files(label, person)
    if existing:
        existing[-1].unlink()
    return max(len(existing) - 1, 0)


def dataset_counts() -> dict[str, dict[str, int]]:
    """{işaret: {kişi: tekrar sayısı}}"""
    counts: dict[str, dict[str, int]] = defaultdict(dict)
    for path in sorted(LANDMARK_DIR.glob("*/*.npz")):
        person = path.stem.rsplit("_", 1)[0]
        counts[path.parent.name][person] = counts[path.parent.name].get(person, 0) + 1
    return dict(counts)
