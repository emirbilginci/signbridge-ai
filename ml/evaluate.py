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


def run(X, labels, test_mask_groups, title: str, matrix_name: str | None = None) -> None:
    correct, total, confusions = 0, 0, Counter()
    per_label = defaultdict(lambda: [0, 0])
    pairs: list[tuple[str, str]] = []  # (gerçek, tahmin)
    for test_idx in test_mask_groups:
        train_idx = [i for i in range(len(labels)) if i not in test_idx]
        X_train, y_train = X[train_idx], [labels[i] for i in train_idx]
        for i in test_idx:
            pred, _ = nearest_label(X[i], X_train, y_train)
            pairs.append((labels[i], pred))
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
    report_metrics(pairs, matrix_name)


def report_metrics(pairs: list[tuple[str, str]], matrix_name: str | None) -> None:
    """Precision, recall, F1 (işaret başına ve ortalama) yazar; karışıklık matrisini CSV'ye kaydeder.

    precision: "X dedi" dediklerinin ne kadarı gerçekten X
    recall   : gerçek X'lerin ne kadarını X diye buldu
    """
    classes = sorted({t for t, _ in pairs} | {p for _, p in pairs})
    index = {c: i for i, c in enumerate(classes)}
    matrix = np.zeros((len(classes), len(classes)), dtype=int)  # satır: gerçek, sütun: tahmin
    for true, pred in pairs:
        matrix[index[true], index[pred]] += 1
    tp = np.diag(matrix).astype(float)
    with np.errstate(divide="ignore", invalid="ignore"):
        precision = np.where(matrix.sum(0) > 0, tp / matrix.sum(0), 0.0)
        recall = np.where(matrix.sum(1) > 0, tp / matrix.sum(1), 0.0)
        f1 = np.where(precision + recall > 0, 2 * precision * recall / (precision + recall), 0.0)
    tested = matrix.sum(1) > 0
    print(f"  ortalama (işaretler eşit ağırlıklı): precision {precision[tested].mean():.2f}, recall {recall[tested].mean():.2f}, F1 {f1[tested].mean():.2f}")
    worst = sorted((f1[i], c) for c, i in index.items() if tested[i])[:5]
    print("  en düşük F1: " + ", ".join(f"{c} {v:.2f}" for v, c in worst))
    if matrix_name:
        out = ROOT / "data" / "kontrol" / matrix_name
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", encoding="utf-8") as f:
            f.write("gercek\\tahmin," + ",".join(classes) + ",precision,recall,f1\n")
            for c, i in index.items():
                f.write(c + "," + ",".join(str(v) for v in matrix[i]) + f",{precision[i]:.2f},{recall[i]:.2f},{f1[i]:.2f}\n")
        print(f"  karışıklık matrisi: {out.relative_to(ROOT)}")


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
    run(X, labels, list(by_rep.values()), "Tekrar dışarıda (aynı kişi, iyimser)", "karisiklik_tekrar_disarida.csv")

    people = sorted(set(persons))
    if len(people) >= 2:
        groups = [{i for i, p in enumerate(persons) if p == person} for person in people]
        run(X, labels, groups, "Kişi dışarıda (hiç görülmemiş kişi)", "karisiklik_kisi_disarida.csv")
    else:
        print("\nKişi dışarıda ölçümü yapılamadı: yalnızca bir kişinin kaydı var.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
