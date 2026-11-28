"""Ortak landmark kodu: hem video dosyaları hem canlı kamera bunu kullanır.

Eğitim verisi ile canlı veri aynı koddan geçtiği için aralarında biçim farkı
oluşmaz. Bu dosyayı değiştiren, ml/extract_landmarks.py ve backend/ tarafını
da etkiler.
"""

from __future__ import annotations

from pathlib import Path

import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import vision
from mediapipe.tasks.python.core.base_options import BaseOptions

ROOT = Path(__file__).resolve().parent.parent
MODEL_PATH = ROOT / "models" / "holistic_landmarker.task"

N_POSE, N_HAND, N_FACE = 33, 21, 478

# Poz noktalarının MediaPipe'taki sıra numaraları
L_SHOULDER, R_SHOULDER, L_WRIST, R_WRIST = 11, 12, 15, 16


def to_array(landmarks, n: int, dims: int) -> np.ndarray:
    """MediaPipe nokta listesini (n, dims) boyutlu diziye çevirir; liste boşsa sıfır döner."""
    out = np.zeros((n, dims), dtype=np.float32)
    for i, lm in enumerate(landmarks[:n]):
        out[i, 0], out[i, 1], out[i, 2] = lm.x, lm.y, lm.z
        if dims == 4:
            out[i, 3] = lm.visibility if lm.visibility is not None else 0.0
    return out


class HolisticExtractor:
    """Art arda gelen karelerden poz, el ve yüz noktalarını çıkarır.

    Kullanım:
        with HolisticExtractor() as ex:
            kare = ex.process(rgb_goruntu, zaman_ms)
            kare["pose"]  # (33, 4)
    zaman_ms her çağrıda bir öncekinden büyük olmalıdır.
    """

    def __init__(self) -> None:
        if not MODEL_PATH.exists():
            raise FileNotFoundError(
                f"Model dosyası yok: {MODEL_PATH}. Önce scripts/download_models.sh "
                "(Windows: scripts/download_models.ps1) çalıştırın."
            )
        options = vision.HolisticLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(MODEL_PATH)),
            running_mode=vision.RunningMode.VIDEO,
        )
        self._landmarker = vision.HolisticLandmarker.create_from_options(options)

    def process(self, rgb: np.ndarray, timestamp_ms: int) -> dict[str, np.ndarray]:
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))
        res = self._landmarker.detect_for_video(image, timestamp_ms)
        return {
            "pose": to_array(res.pose_landmarks, N_POSE, 4),
            "lh": to_array(res.left_hand_landmarks, N_HAND, 3),
            "rh": to_array(res.right_hand_landmarks, N_HAND, 3),
            "face": to_array(res.face_landmarks, N_FACE, 3),
        }

    def close(self) -> None:
        self._landmarker.close()

    def __enter__(self) -> "HolisticExtractor":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def hands_active(pose: np.ndarray, aspect: float, rest_level: float = 1.0) -> np.ndarray:
    """Her kare için: ellerden en az biri yukarıda mı (işaret yapılıyor mu)?

    pose   : (T, 33, 4)
    aspect : görüntünün genişlik / yükseklik oranı (dik video için 1'den küçük)

    Ölçü birimi omuz genişliğidir, çünkü omuzlar her kadrajda görünür; kalçalar
    çoğu zaman kadraj dışında kalır. Bilek omuz hizasından rest_level omuz
    genişliğinden daha aşağıdaysa el "dinlenmede" sayılır.
    Takım videolarında ölçülen değerler: eller yanda aşağıdayken yaklaşık
    1,2-1,5; işaret yapılırken 0,8 ve altı.

    x ve y 0-1 arasında ama farklı uzunlukları ölçer (x genişliğe, y yüksekliğe
    göre), bu yüzden omuz genişliği aspect ile y birimine çevrilir.
    """
    shoulder_y = (pose[:, L_SHOULDER, 1] + pose[:, R_SHOULDER, 1]) / 2
    shoulder_w = np.abs(pose[:, L_SHOULDER, 0] - pose[:, R_SHOULDER, 0]) * aspect
    threshold_y = shoulder_y + rest_level * shoulder_w  # y aşağı doğru büyür
    has_pose = (pose[:, L_SHOULDER, 3] > 0) & (shoulder_w > 0)
    up = (pose[:, L_WRIST, 1] < threshold_y) | (pose[:, R_WRIST, 1] < threshold_y)
    return up & has_pose


def wrist_level(pose: np.ndarray, aspect: float) -> np.ndarray:
    """Teşhis için: en yukarıdaki bileğin omuzdan kaç omuz genişliği aşağıda olduğu.

    hands_active bu değeri rest_level ile karşılaştırır. Poz bulunamadıysa nan.
    """
    shoulder_y = (pose[:, L_SHOULDER, 1] + pose[:, R_SHOULDER, 1]) / 2
    shoulder_w = np.abs(pose[:, L_SHOULDER, 0] - pose[:, R_SHOULDER, 0]) * aspect
    wrist_y = np.minimum(pose[:, L_WRIST, 1], pose[:, R_WRIST, 1])
    with np.errstate(divide="ignore", invalid="ignore"):
        level = (wrist_y - shoulder_y) / shoulder_w
    return np.where(shoulder_w > 0, level, np.nan)


def framing_state(pose: np.ndarray, aspect: float, min_room: float = 1.0) -> str:
    """Tek karenin (33, 4) pozuna göre kadraj durumu: "ok", "too_close" ya da "no_person".

    İşaretlerin yapıldığı alan omuzların altındadır. Omuz çizgisinin altında,
    görüntünün içinde en az min_room omuz genişliği kadar yer yoksa eller
    kadraja girmez ve "el aşağıda / yukarıda" ayrımı yapılamaz. Kişi kameraya
    fazla yakın oturduğunda ya da kamera yukarı baktığında olan budur.
    """
    if pose[L_SHOULDER, 3] <= 0 or pose[R_SHOULDER, 3] <= 0:
        return "no_person"
    shoulder_y = (pose[L_SHOULDER, 1] + pose[R_SHOULDER, 1]) / 2
    shoulder_w = abs(pose[L_SHOULDER, 0] - pose[R_SHOULDER, 0]) * aspect
    if shoulder_w <= 0:
        return "no_person"
    return "ok" if (1.0 - shoulder_y) / shoulder_w >= min_room else "too_close"
