"""Ham landmark dizisini modelin göreceği sabit boyutlu özelliğe çevirir.

Hem eğitim (ml/) hem canlı tanıma (backend/) bu dosyayı kullanır; ikisi aynı
özelliği görmezse model canlıda çalışmaz.

Yapılanlar:
1. Normalizasyon: her nokta omuz ortasına göre taşınır ve omuz genişliğine
   bölünür. Böylece kişinin boyu, kameraya uzaklığı, kadrajdaki yeri ve
   görüntünün en-boy oranı (dik telefon videosu / yatay web kamerası) sonucu
   etkilemez.
2. Seçim: omuz, dirsek ve bilekler (kolların duruşu) ile iki elin 21'er
   noktası (el şekli). Yüz şimdilik kullanılmıyor.
3. El şekli bileğe göre ifade edilir; elin nerede olduğu bilgisi poz
   bileklerinden gelir. Böylece "şekil" ve "konum" birbirine karışmaz.
4. Zaman: her tekrar N_FRAMES kareye yeniden örneklenir; hızlı ve yavaş
   yapılan aynı işaret aynı uzunlukta olur.
"""

from __future__ import annotations

import numpy as np

N_FRAMES = 48  # cümleler birkaç saniye sürdüğü için 24 yerine 48; kelimelerde sonuç değişmedi
_REFERENCE_FRAMES = 24  # uzaklık ölçeği bu kare sayısına göre sabit tutulur (eşikler değişmesin)
ARM_POINTS = [11, 12, 13, 14, 15, 16]  # omuzlar, dirsekler, bilekler
L_SHOULDER, R_SHOULDER = 11, 12
FEATURE_DIM = len(ARM_POINTS) * 2 + 21 * 2 + 21 * 2 + 2  # 98


def _fill_missing(hand: np.ndarray, present: np.ndarray) -> np.ndarray:
    """Elin bulunamadığı karelere en yakın bulunan karenin değerini koyar."""
    if present.all() or not present.any():
        return hand
    idx = np.flatnonzero(present)
    nearest = idx[np.abs(np.arange(len(hand))[:, None] - idx[None, :]).argmin(axis=1)]
    return hand[nearest]


def frame_features(pose: np.ndarray, lh: np.ndarray, rh: np.ndarray, size) -> np.ndarray:
    """(T, ...) ham diziler -> (T, FEATURE_DIM) normalize özellik."""
    aspect = float(size[0]) / float(size[1])

    def to_body(xy: np.ndarray) -> np.ndarray:
        """x'i y birimine çevirir: artık iki eksen de aynı uzunluğu ölçer."""
        out = xy.astype(np.float32).copy()
        out[..., 0] *= aspect
        return out

    arms = to_body(pose[:, :, :2])
    center = (arms[:, L_SHOULDER] + arms[:, R_SHOULDER]) / 2            # (T, 2)
    scale = np.linalg.norm(arms[:, L_SHOULDER] - arms[:, R_SHOULDER], axis=1)  # (T,)
    scale = np.where(scale > 1e-6, scale, np.nan)
    scale = np.where(np.isnan(scale), np.nanmedian(scale) if np.isfinite(scale).any() else 1.0, scale)

    parts = [((arms[:, ARM_POINTS] - center[:, None]) / scale[:, None, None]).reshape(len(pose), -1)]
    flags = []
    for hand in (lh, rh):
        present = hand.any(axis=(1, 2))
        pts = _fill_missing(to_body(hand[:, :, :2]), present)
        shape = (pts - pts[:, :1]) / scale[:, None, None]  # bileğe (0. nokta) göre
        if not present.any():
            shape = np.zeros_like(shape)
        parts.append(shape.reshape(len(pose), -1))
        flags.append(present.astype(np.float32))
    parts.append(np.stack(flags, axis=1))
    return np.concatenate(parts, axis=1).astype(np.float32)


def resample(seq: np.ndarray, n: int) -> np.ndarray:
    """(T, D) diziyi doğrusal aradeğerlemeyle (n, D) yapar."""
    t = len(seq)
    if t == 1:
        return np.repeat(seq, n, axis=0)
    pos = np.linspace(0, t - 1, n)
    lo = np.floor(pos).astype(int)
    hi = np.minimum(lo + 1, t - 1)
    w = (pos - lo)[:, None]
    return (seq[lo] * (1 - w) + seq[hi] * w).astype(np.float32)


def segment_features(segment: dict[str, np.ndarray], size) -> np.ndarray:
    """Bir tekrarın ham landmark'ları -> (N_FRAMES, FEATURE_DIM).

    Sonuç, kare sayısı artınca uzaklıklar büyümesin diye ölçeklenir; böylece
    tanınmama eşiği ve güven hesabı N_FRAMES değişse de aynı anlama gelir.
    """
    feats = resample(frame_features(segment["pose"], segment["lh"], segment["rh"], size), N_FRAMES)
    return feats * np.float32(np.sqrt(_REFERENCE_FRAMES / N_FRAMES))


def mirror_segment(segment: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """Bir tekrarın ayna görüntüsünü üretir (sağ ile sol yer değiştirir).

    İki nedenle kullanılır: bazı telefonlar ön kamerayı aynalı kaydeder, ve
    solak bir kişi aynı işareti diğer eliyle yapar. Şablonlara ayna hâlini de
    eklemek tanıyıcıyı her iki duruma dayanıklı yapar.
    """
    pose = segment["pose"].copy()
    pose[:, :, 0] = 1.0 - pose[:, :, 0]
    for left, right in ((11, 12), (13, 14), (15, 16)):
        pose[:, [left, right]] = pose[:, [right, left]]

    def flip(hand: np.ndarray) -> np.ndarray:
        out = hand.copy()
        present = hand.any(axis=(1, 2))
        out[present, :, 0] = 1.0 - out[present, :, 0]
        return out

    return {"pose": pose, "lh": flip(segment["rh"]), "rh": flip(segment["lh"])}
