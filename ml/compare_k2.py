"""K1 (takım) kayıtlarını K2 (referans) videolarıyla sayısal olarak karşılaştırır.

Çalıştırma (proje kök klasöründen):
    python ml/extract_landmarks.py     # K2 videoları data/raw/sozluk/ altındaysa noktalarını çıkarır
    python ml/compare_k2.py

Her K2 videosu için şunlara bakar:
- Aynı kelimenin K1 tekrarlarına ne kadar benziyor (uzaklık; küçük = benzer)?
- K1'in bütün kelimeleri arasında en çok hangisine benziyor? Kendi kelimesi
  ilk sırada çıkıyorsa iki kayıt büyük olasılıkla aynı hareketi gösteriyor.
- Ayna görüntüsü daha mı iyi uyuyor (işaret diğer elle mi yapılmış)?

Sonuç annotations/k2_sayisal.csv dosyasına yazılır.

Sınırlar: Bu yalnızca kol duruşu ve el şeklinin benzerliğidir. İki kişinin aynı
işareti farklı hızda ya da biraz farklı yerde yapması puanı düşürür; yüz
ifadesi hiç ölçülmez. Yüksek benzerlik işaretin DOĞRU olduğunu kanıtlamaz,
yalnızca K1 ile K2'nin benzer hareket ettiğini gösterir. K2 kayıtları
tanıyıcının eğitimine girmez.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ml.features import mirror_segment, segment_features  # noqa: E402

K1_DIR = ROOT / "data" / "landmarks"
K2_DIR = ROOT / "data" / "k2_landmarks"
OUT_PATH = ROOT / "annotations" / "k2_sayisal.csv"

# Yorum eşikleri: aynı kişinin aynı işareti tekrarlarında uzaklık çoğunlukla 3-6,
# farklı işaretler arasında 5 ve üstü ölçüldü (28 Kasım 2026, tek kişi). Farklı
# kişi ve farklı çekim koşulu uzaklığı büyütür; eşikler bu yüzden geniş tutuldu.
CLOSE, FAR = 8.0, 12.0


def load(path: Path) -> tuple[dict, np.ndarray]:
    d = np.load(path)
    return {k: d[k] for k in ("pose", "lh", "rh")}, d["size"]


def main() -> int:
    k2_files = sorted(K2_DIR.glob("*/*.npz"))
    if not k2_files:
        print("K2 kaydı yok. K2 videolarını data/raw/sozluk/ISARET.mp4 olarak koyup\n  python ml/extract_landmarks.py\nçalıştırın.")
        return 1
    k1: dict[str, list[np.ndarray]] = {}
    for path in sorted(K1_DIR.glob("*/*.npz")):
        seg, size = load(path)
        k1.setdefault(path.parent.name, []).append(segment_features(seg, size).ravel())
    if not k1:
        print("K1 kaydı yok.")
        return 1

    rows = []
    for path in k2_files:
        label = path.parent.name
        seg, size = load(path)
        variants = {"duz": segment_features(seg, size).ravel(), "ayna": segment_features(mirror_segment(seg), size).ravel()}
        # her K1 kelimesine en yakın uzaklık (düz ve aynadan küçük olanı)
        best = {}
        for name, x in variants.items():
            for k1_label, feats in k1.items():
                d = float(np.linalg.norm(np.stack(feats) - x, axis=1).min())
                if k1_label not in best or d < best[k1_label][0]:
                    best[k1_label] = (d, name)
        ranking = sorted(best.items(), key=lambda kv: kv[1][0])
        if label in best:
            own_d, own_variant = best[label]
            rank = [l for l, _ in ranking].index(label) + 1
            if rank == 1 and own_d <= CLOSE:
                verdict = "uyumlu"
            elif rank <= 3 and own_d <= FAR:
                verdict = "belirsiz"
            else:
                verdict = "farkli_gorunuyor"
        else:
            own_d, own_variant, rank, verdict = float("nan"), "", 0, "k1_kaydi_yok"
        rows.append({
            "kelime": label, "k2_dosya": path.name, "k1_tekrar_sayisi": len(k1.get(label, [])),
            "uzaklik": f"{own_d:.1f}", "sira": rank, "en_yakin_k1_kelimesi": ranking[0][0],
            "en_yakin_uzaklik": f"{ranking[0][1][0]:.1f}", "uyan_yon": own_variant, "degerlendirme": verdict,
        })

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    print(f"{'kelime':18s} {'uzaklık':>8s} {'sıra':>5s}  en yakın K1 kelimesi      değerlendirme")
    for r in rows:
        print(f"{r['kelime']:18s} {r['uzaklik']:>8s} {r['sira']:>5}  {r['en_yakin_k1_kelimesi']:24s} {r['degerlendirme']}" + ("  (ayna)" if r["uyan_yon"] == "ayna" else ""))
    print(f"\nYazıldı: {OUT_PATH.relative_to(ROOT)}")
    print("'farkli_gorunuyor' ve 'belirsiz' çıkanlar görsel karşılaştırmada öncelikli incelenmeli.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
