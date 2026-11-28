"""Videolardan iskelet noktalarını (landmark) çıkarır ve tekrarlara böler.

Ne yapar
--------
1. data/raw/takim/ ve data/raw/sozluk/ altındaki videoları okur.
2. Her karede MediaPipe Holistic ile poz, iki el ve yüz noktalarını bulur
   (ortak kod: ml/landmarks.py).
3. Videoyu, ellerin aşağıda durduğu anlara göre tekrarlara ayırır.
4. Her tekrarı data/landmarks/<ISARET>/<kisi>_<no>.npz olarak kaydeder.

Dosya adı kuralı
----------------
  data/raw/takim/YARDIM_ayse.mp4   -> işaret: YARDIM, kişi: ayse
  data/raw/sozluk/YARDIM.mp4       -> işaret: YARDIM, K2 referansı; data/k2_landmarks/ altına
                                      yazılır ve tanıyıcının eğitimine girmez
  data/raw/takim/CUMLE_01_ayse.mp4 -> bütün olarak tanınacak cümle (ml/vocabulary.csv, grup = cumle)
  data/raw/takim/BOS_ayse.mp4      -> "işaret yok" sınıfı; 2 saniyelik parçalara bölünür
İşaret adı ml/vocabulary.csv içindeki id sütunuyla aynı olmalıdır.

Çalıştırma (proje kök klasöründen)
----------------------------------
  python ml/extract_landmarks.py                 # yeni videoların hepsini işle
  python ml/extract_landmarks.py --only YARDIM   # yalnızca adı YARDIM ile başlayanlar
  python ml/extract_landmarks.py --force         # daha önce işlenenleri de yeniden işle

Kaydedilen .npz dosyasının içeriği (T = kare sayısı)
---------------------------------------------------
  pose  (T, 33, 4)   x, y, z, görünürlük
  lh    (T, 21, 3)   sol el    (bulunamadıysa sıfır)
  rh    (T, 21, 3)   sağ el    (bulunamadıysa sıfır)
  face  (T, 478, 3)  yüz       (bulunamadıysa sıfır)
  fps   videonun saniyedeki kare sayısı
  size  (genişlik, yükseklik) piksel; x ve y 0-1 arası olduğu için en-boy
        oranını düzeltmekte kullanılır (16:9 video ile 4:3 kamera karışmasın)
Koordinatlar ham hâlde (0-1 arası, görüntüye göre) saklanır; normalizasyon
eğitim aşamasında yapılır, böylece sonradan fikir değiştirmek mümkün olur.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # "python ml/extract_landmarks.py" ile de çalışsın

from ml.landmarks import MODEL_PATH, HolisticExtractor, hands_active  # noqa: E402

RAW_DIRS = {"takim": ROOT / "data" / "raw" / "takim", "sozluk": ROOT / "data" / "raw" / "sozluk"}
OUT_DIR = ROOT / "data" / "landmarks"          # K1 ve takım: tanıyıcının şablonları buradan kurulur
K2_OUT_DIR = ROOT / "data" / "k2_landmarks"    # K2 referans: yalnızca karşılaştırma içindir, eğitime GİRMEZ
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".avi", ".webm", ".mkv"}
BOS_LABEL = "BOS"  # "işaret yok" sınıfının etiketi
# Videodaki döndürme bilgisi (derece) -> uygulanacak OpenCV döndürmesi
ROTATIONS = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}


def extract_video(path: Path) -> tuple[dict[str, np.ndarray], float, tuple[int, int]]:
    """Videonun her karesi için noktaları çıkarır. (diziler, fps, (genişlik, yükseklik)) döndürür."""
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise RuntimeError(f"Video açılamadı: {path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    # Telefonla dik çekilen videolar yan yatık saklanır ve "şu kadar döndür"
    # bilgisi taşır. Otomatik döndürme her sistemde çalışmadığı için kapatıp
    # döndürmeyi kendimiz yapıyoruz; yoksa kişi yan yatmış görünür.
    cap.set(cv2.CAP_PROP_ORIENTATION_AUTO, 0)
    rotate = ROTATIONS.get(int(cap.get(cv2.CAP_PROP_ORIENTATION_META)) % 360)

    frames: list[dict[str, np.ndarray]] = []
    size = (0, 0)
    with HolisticExtractor() as extractor:
        i = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if rotate is not None:
                frame = cv2.rotate(frame, rotate)
            size = (frame.shape[1], frame.shape[0])
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            frames.append(extractor.process(rgb, int(i * 1000 / fps)))
            i += 1
    cap.release()
    if not frames:
        raise RuntimeError(f"Videodan kare okunamadı: {path}")
    data = {name: np.stack([f[name] for f in frames]) for name in ("pose", "lh", "rh", "face")}
    return data, fps, size


def find_segments(active: np.ndarray, fps: float, min_gap: float, min_len: float, pad: float) -> list[tuple[int, int]]:
    """Aktif kare dizisinden (başlangıç, bitiş) tekrar aralıklarını bulur."""
    runs, start = [], None
    for i, a in enumerate(active):
        if a and start is None:
            start = i
        elif not a and start is not None:
            runs.append([start, i])
            start = None
    if start is not None:
        runs.append([start, len(active)])

    merged: list[list[int]] = []
    for r in runs:  # çok kısa duraklamalar aynı tekrarın parçasıdır
        if merged and r[0] - merged[-1][1] < min_gap * fps:
            merged[-1][1] = r[1]
        else:
            merged.append(r)

    p = int(pad * fps)
    return [(max(0, s - p), min(len(active), e + p)) for s, e in merged if e - s >= min_len * fps]


def drop_scale_outliers(segments: list[tuple[int, int]], pose: np.ndarray, tolerance: float = 1.25) -> list[tuple[int, int]]:
    """Kişinin kameraya belirgin biçimde yaklaştığı ya da uzaklaştığı parçaları atar.

    Kayıt sonunda kişi telefonu durdurmak için kameraya yürür; bu sırada kolu
    kalktığı için hareket yanlışlıkla "tekrar" sayılır. Böyle parçalarda omuz
    genişliği diğer tekrarlara göre çok büyür; ölçüt budur.
    """
    if len(segments) < 3:
        return segments
    width = np.abs(pose[:, 11, 0] - pose[:, 12, 0])
    medians = np.array([np.median(width[s:e]) for s, e in segments])
    ref = np.median(medians)
    return [seg for seg, m in zip(segments, medians) if ref / tolerance <= m <= ref * tolerance]


def fixed_windows(n_frames: int, fps: float, seconds: float) -> list[tuple[int, int]]:
    w = max(1, int(seconds * fps))
    return [(s, s + w) for s in range(0, n_frames - w + 1, w)]


def parse_name(path: Path, source: str) -> tuple[str, str]:
    """Dosya adından (işaret, kişi) çıkarır. Son alt çizgiden sonrası kişidir."""
    stem = path.stem
    if source == "sozluk":
        return stem.upper(), "sozluk"
    if "_" not in stem:
        raise ValueError(f"Dosya adı ISARET_kisi biçiminde olmalı: {path.name}")
    label, person = stem.rsplit("_", 1)
    return label.upper(), person.lower()


def process(path: Path, source: str, args) -> None:
    label, person = parse_name(path, source)
    out_dir = (K2_OUT_DIR if source == "sozluk" else OUT_DIR) / label
    if not args.force and list(out_dir.glob(f"{person}_*.npz")):
        print(f"  atlandı (zaten işlenmiş): {path.name}")
        return

    data, fps, size = extract_video(path)
    n = len(data["pose"])
    if label == BOS_LABEL:
        segments = fixed_windows(n, fps, 2.0)
    else:
        active = hands_active(data["pose"], size[0] / size[1], args.rest_level)
        segments = find_segments(active, fps, args.min_gap, args.min_len, args.pad)
        if source != "sozluk":
            segments = drop_scale_outliers(segments, data["pose"])

    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob(f"{person}_*.npz"):
        old.unlink()
    for k, (s, e) in enumerate(segments, 1):
        np.savez_compressed(
            out_dir / f"{person}_{k:02d}.npz",
            fps=np.float32(fps),
            size=np.array(size, dtype=np.int32),
            **{name: arr[s:e] for name, arr in data.items()},
        )

    hand_seen = ((data["lh"].any(axis=(1, 2))) | (data["rh"].any(axis=(1, 2)))).mean()
    lengths = ", ".join(f"{(e - s) / fps:.1f}" for s, e in segments[:8])
    print(
        f"  {path.name}: {n} kare, {size[0]}x{size[1]}, {fps:.0f} fps, {n / fps:.0f} sn -> {len(segments)} tekrar"
        f" | el görülen kare oranı %{hand_seen * 100:.0f} | süreler (sn): {lengths}{' ...' if len(segments) > 8 else ''}"
    )
    if not segments:
        print("    UYARI: hiç tekrar bulunamadı. Eller kadrajda mı? --rest-level değerini büyütmeyi deneyin.")


def main() -> int:
    ap = argparse.ArgumentParser(description="Videolardan landmark çıkar ve tekrarlara böl.")
    ap.add_argument("--only", help="Yalnızca adı bu metinle başlayan videolar")
    ap.add_argument("--force", action="store_true", help="Daha önce işlenenleri yeniden işle")
    ap.add_argument("--rest-level", type=float, default=1.0, help="Bilek omuzdan bu kadar omuz genişliği aşağıdaysa dinlenmede sayılır")
    ap.add_argument("--min-gap", type=float, default=0.3, help="Bundan kısa duraklamalar tekrarı bölmez (sn)")
    ap.add_argument("--min-len", type=float, default=0.3, help="Bundan kısa hareketler tekrar sayılmaz (sn)")
    ap.add_argument("--pad", type=float, default=0.15, help="Tekrarın başına ve sonuna eklenen pay (sn)")
    args = ap.parse_args()

    if not MODEL_PATH.exists():
        print(f"Model dosyası yok: {MODEL_PATH}\nÖnce şunu çalıştırın: bash scripts/download_models.sh")
        return 1

    total = 0
    for source, folder in RAW_DIRS.items():
        videos = sorted(p for p in folder.glob("*") if p.suffix.lower() in VIDEO_EXTS)
        if args.only:
            videos = [p for p in videos if p.stem.upper().startswith(args.only.upper())]
        if videos:
            print(f"{source}/ ({len(videos)} video)")
        for path in videos:
            try:
                process(path, source, args)
                total += 1
            except Exception as exc:  # bir video bozuksa diğerlerine devam et
                print(f"  HATA {path.name}: {exc}")
    if total == 0:
        print("İşlenecek video bulunamadı. Videoları data/raw/takim/ veya data/raw/sozluk/ altına koyun.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
