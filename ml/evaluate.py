"""Kaydedilmiş tekrarlarla işaretlerin birbirinden ne kadar ayrıldığını ölçer.

Yöntem: en yakın komşu. Bir tekrar, özellik uzayında kendisine en çok
benzeyen diğer tekrarın etiketini alır. Eğitim gerektirmez, az veriyle
çalışır ve hangi işaretlerin karıştığını doğrudan gösterir.

İki ölçüm yapar:
- Tekrar dışarıda: her işaretin bir tekrarı test için ayrılır, kalanlarla
  karşılaştırılır. Aynı kişinin verisiyle yapılır; iyimser bir sayıdır.
- Kişi dışarıda: bir kişinin BÜTÜN kayıtları test için ayrılır. "Hiç
  görmediği kişide çalışıyor mu" sorusunun yanıtı budur. En az iki kişinin
  kaydı varsa çalışır.

Çalıştırma (proje kök klasöründen):
    python ml/evaluate.py
"""

from __future__ import annotations

import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ml.features import segment_features  # noqa: E402

LANDMARK_DIR = ROOT / "data" / "landmarks"


def load_dataset() -> tuple[np.ndarray, list[str], list[str], list[str]]:
    """(X, etiketler, kişiler, dosya adları). X: (örnek, N_FRAMES * FEATURE_DIM)."""
    X, labels, persons, names = [], [], [], []
    for path in sorted(LANDMARK_DIR.glob("*/*.npz")):
        d = np.load(path)
        X.append(segment_features({k: d[k] for k in ("pose", "lh", "rh")}, d["size"]).ravel())
        labels.append(path.parent.name)
        persons.append(path.stem.rsplit("_", 1)[0])
        names.append(f"{path.parent.name}/{path.stem}")
    return np.stack(X), labels, persons, names


def nearest_label(x: np.ndarray, X_train: np.ndarray, y_train: list[str]) -> tuple[str, float]:
    dist = np.linalg.norm(X_train - x, axis=1)
    return y_train[int(dist.argmin())], float(dist.min())


def run(X, labels, test_mask_groups, title: str) -> None:
    correct, total, confusions = 0, 0, Counter()
    per_label = defaultdict(lambda: [0, 0])
    for test_idx in test_mask_groups:
        train_idx = [i for i in range(len(labels)) if i not in test_idx]
        X_train, y_train = X[train_idx], [labels[i] for i in train_idx]
        for i in test_idx:
            pred, _ = nearest_label(X[i], X_train, y_train)
            per_label[labels[i]][1] += 1
            total += 1
            if pred == labels[i]:
                correct += 1
                per_label[labels[i]][0] += 1
            else:
                confusions[(labels[i], pred)] += 1
    print(f"\n{title}: {correct}/{total} doğru (%{100 * correct / max(total, 1):.0f})")
    weak = [(lab, c, n) for lab, (c, n) in sorted(per_label.items()) if c < n]
    for lab, c, n in weak:
        print(f"  {lab}: {c}/{n}")
    for (true, pred), n in confusions.most_common(15):
        print(f"  karışan: {true} -> {pred} ({n} kez)")


def main() -> int:
    if not LANDMARK_DIR.exists() or not any(LANDMARK_DIR.glob("*/*.npz")):
        print("Landmark dosyası yok. Önce: python ml/extract_landmarks.py")
        return 1
    X, labels, persons, names = load_dataset()
    counts = Counter(labels)
    print(f"{len(labels)} tekrar, {len(counts)} işaret, {len(set(persons))} kişi ({', '.join(sorted(set(persons)))})")
    print("işaret başına tekrar:", ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))

    # Tekrar dışarıda: aynı (işaret, kişi) içindeki k. tekrarlar birlikte test edilir.
    by_rep = defaultdict(set)
    seen = Counter()
    for i, (lab, per) in enumerate(zip(labels, persons)):
        by_rep[seen[(lab, per)]].add(i)
        seen[(lab, per)] += 1
    run(X, labels, list(by_rep.values()), "Tekrar dışarıda (aynı kişi, iyimser)")

    people = sorted(set(persons))
    if len(people) >= 2:
        groups = [{i for i, p in enumerate(persons) if p == person} for person in people]
        run(X, labels, groups, "Kişi dışarıda (hiç görülmemiş kişi)")
    else:
        print("\nKişi dışarıda ölçümü yapılamadı: yalnızca bir kişinin kaydı var.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
