"""Videolardan iskelet noktalarını (landmark) çıkarır ve tekrarlara böler.

Ne yapar
--------
1. data/raw/takim/ ve data/raw/sozluk/ altındaki videoları okur.
2. Her karede MediaPipe Holistic ile poz, iki el ve yüz noktalarını bulur.
3. Videoyu, ellerin aşağıda durduğu anlara göre tekrarlara ayırır.
4. Her tekrarı data/landmarks/<ISARET>/<kisi>_<no>.npz olarak kaydeder.

Dosya adı kuralı
----------------
  data/raw/takim/YARDIM_ayse.mp4   -> işaret: YARDIM, kişi: ayse
  data/raw/sozluk/YARDIM.mp4       -> işaret: YARDIM, kişi: sozluk
  data/raw/takim/BOS_ayse.mp4      -> "işaret yok" sınıfı; 2 saniyelik parçalara bölünür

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
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import vision
from mediapipe.tasks.python.core.base_options import BaseOptions

ROOT = Path(__file__).resolve().parent.parent
RAW_DIRS = {"takim": ROOT / "data" / "raw" / "takim", "sozluk": ROOT / "data" / "raw" / "sozluk"}
OUT_DIR = ROOT / "data" / "landmarks"
MODEL_PATH = ROOT / "models" / "holistic_landmarker.task"
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".avi", ".webm", ".mkv"}

N_POSE, N_HAND, N_FACE = 33, 21, 478
BOS_LABEL = "BOS"  # "işaret yok" sınıfının etiketi

# Poz noktalarının MediaPipe'taki sıra numaraları
L_SHOULDER, R_SHOULDER, L_WRIST, R_WRIST, L_HIP, R_HIP = 11, 12, 15, 16, 23, 24


def to_array(landmarks, n: int, dims: int) -> np.ndarray:
    """MediaPipe nokta listesini (n, dims) boyutlu diziye çevirir; liste boşsa sıfır döner."""
    out = np.zeros((n, dims), dtype=np.float32)
    for i, lm in enumerate(landmarks[:n]):
        out[i, 0], out[i, 1], out[i, 2] = lm.x, lm.y, lm.z
        if dims == 4:
            out[i, 3] = lm.visibility if lm.visibility is not None else 0.0
    return out


def extract_video(path: Path) -> tuple[dict[str, np.ndarray], float, tuple[int, int]]:
    """Videonun her karesi için noktaları çıkarır. (diziler, fps, (genişlik, yükseklik)) döndürür."""
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise RuntimeError(f"Video açılamadı: {path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0

    options = vision.HolisticLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(MODEL_PATH)),
        running_mode=vision.RunningMode.VIDEO,
    )
    pose, lh, rh, face = [], [], [], []
    size = (0, 0)
    with vision.HolisticLandmarker.create_from_options(options) as holistic:
        i = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            size = (frame.shape[1], frame.shape[0])
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            res = holistic.detect_for_video(image, int(i * 1000 / fps))
            pose.append(to_array(res.pose_landmarks, N_POSE, 4))
            lh.append(to_array(res.left_hand_landmarks, N_HAND, 3))
            rh.append(to_array(res.right_hand_landmarks, N_HAND, 3))
            face.append(to_array(res.face_landmarks, N_FACE, 3))
            i += 1
    cap.release()
    if not pose:
        raise RuntimeError(f"Videodan kare okunamadı: {path}")
    return {"pose": np.stack(pose), "lh": np.stack(lh), "rh": np.stack(rh), "face": np.stack(face)}, fps, size


def active_mask(pose: np.ndarray, rest_level: float) -> np.ndarray:
    """Her kare için: ellerden en az biri yukarıda mı (işaret yapılıyor mu)?

    Omuz-kalça arası "gövde boyu" kabul edilir. Bilek, omuzdan aşağı doğru
    gövde boyunun rest_level katından daha aşağıdaysa el "dinlenmede" sayılır.
    Kalça kadrajda değilse gövde boyu omuz genişliğinden tahmin edilir.
    """
    shoulder_y = (pose[:, L_SHOULDER, 1] + pose[:, R_SHOULDER, 1]) / 2
    shoulder_w = np.abs(pose[:, L_SHOULDER, 0] - pose[:, R_SHOULDER, 0])
    hip_y = (pose[:, L_HIP, 1] + pose[:, R_HIP, 1]) / 2
    hip_vis = np.minimum(pose[:, L_HIP, 3], pose[:, R_HIP, 3])
    torso = np.where(hip_vis > 0.5, hip_y - shoulder_y, 1.5 * shoulder_w)
    threshold_y = shoulder_y + rest_level * torso  # y aşağı doğru büyür
    has_pose = pose[:, L_SHOULDER, 3] > 0
    up = (pose[:, L_WRIST, 1] < threshold_y) | (pose[:, R_WRIST, 1] < threshold_y)
    return up & has_pose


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
    out_dir = OUT_DIR / label
    if not args.force and list(out_dir.glob(f"{person}_*.npz")):
        print(f"  atlandı (zaten işlenmiş): {path.name}")
        return

    data, fps, size = extract_video(path)
    n = len(data["pose"])
    if label == BOS_LABEL:
        segments = fixed_windows(n, fps, 2.0)
    else:
        active = active_mask(data["pose"], args.rest_level)
        segments = find_segments(active, fps, args.min_gap, args.min_len, args.pad)

    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob(f"{person}_*.npz"):
        old.unlink()
    for k, (s, e) in enumerate(segments, 1):
        np.savez_compressed(out_dir / f"{person}_{k:02d}.npz", fps=np.float32(fps), size=np.array(size, dtype=np.int32), **{name: arr[s:e] for name, arr in data.items()})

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
    ap.add_argument("--rest-level", type=float, default=0.75, help="El bu seviyenin altındaysa dinlenmede sayılır (0=omuz, 1=kalça)")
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
