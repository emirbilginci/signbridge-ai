"""Kaydedilmiş tekrarlardan tanıyıcının şablon dosyasını üretir.

Çalıştırma (proje kök klasöründen):
    python ml/train.py

Yaptıkları:
1. data/landmarks/ altındaki bütün tekrarları okur, özelliğe çevirir.
2. Her tekrarın ayna görüntüsünü de şablon olarak ekler (ml/features.py).
3. "Tekrar dışarıda" ölçümü yapar: her tekrar, kendisi (ve aynası) şablonlardan
   çıkarılmışken sınıflandırılır. Aynı kişinin verisi olduğu için iyimserdir.
4. Tanınmama eşiğini aynı ölçümden hesaplar.
5. models/sign_templates.npz dosyasını yazar. Sunucu bu dosyayı bulursa gerçek
   tanıyıcıyı, bulamazsa sahte tahmin modunu kullanır.

"BOS" etiketli kayıtlar ("işaret yok") şablonlara girer; tanıyıcı bir hareketi
BOS'a benzetirse sunucu onu işaret olarak göndermez.
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.classifier import TEMPLATES_PATH, KNNClassifier  # noqa: E402
from ml.features import mirror_segment, segment_features  # noqa: E402

LANDMARK_DIR = ROOT / "data" / "landmarks"
TEMPERATURE = 1.0
MIN_CONFIDENCE = 0.5  # backend/recognizer.py ile aynı olmalı


def load_templates(skip=None):
    """(X, etiketler, kişiler, örnek_no). Her tekrar için düz ve ayna olmak üzere iki satır.

    skip(etiket, kişi, tekrar_no) True dönerse o tekrar alınmaz (ölçüm için ayırmada kullanılır).
    """
    X, labels, persons, sample_ids = [], [], [], []
    for n, path in enumerate(sorted(LANDMARK_DIR.glob("*/*.npz"))):
        person, rep = path.stem.rsplit("_", 1)
        if skip and skip(path.parent.name, person, int(rep)):
            continue
        d = np.load(path)
        seg = {k: d[k] for k in ("pose", "lh", "rh")}
        for variant in (seg, mirror_segment(seg)):
            X.append(segment_features(variant, d["size"]).ravel())
            labels.append(path.parent.name)
            persons.append(person)
            sample_ids.append(n)
    return np.stack(X), labels, persons, np.array(sample_ids)


def leave_one_out(X, labels, sample_ids):
    """Her düz örneği, kendisi ve aynası çıkarılmış şablonlarla sınıflandırır."""
    results = []
    labels_arr = np.array(labels)
    for i in range(0, len(labels), 2):  # çift sıralar düz örnekler
        keep = sample_ids != sample_ids[i]
        clf = KNNClassifier(X[keep], list(labels_arr[keep]), reject_distance=np.inf, temperature=TEMPERATURE)
        per_class = clf.class_distances(X[i])
        pred, conf = clf.predict(X[i])
        results.append((labels[i], pred, conf, per_class.get(labels[i], np.inf)))
    return results


def leave_person_out(X, labels, persons):
    """Her kişinin düz örneklerini, o kişi hiç görülmemişken sınıflandırır. En az iki kişi gerekir."""
    labels_arr, persons_arr = np.array(labels), np.array(persons)
    correct = total = shown = shown_wrong = 0
    per_person = {}
    for person in sorted(set(persons)):
        train = persons_arr != person
        if not train.any():
            continue
        clf = KNNClassifier(X[train], list(labels_arr[train]), reject_distance=np.inf, temperature=TEMPERATURE)
        known = set(labels_arr[train])
        ok = n = 0
        for i in range(0, len(labels), 2):
            if persons[i] != person or labels[i] not in known:
                continue  # diğer kişilerin hiç kaydetmediği işaret ölçülemez
            pred, conf = clf.predict(X[i])
            n += 1
            ok += pred == labels[i]
            if conf >= MIN_CONFIDENCE:
                shown += 1
                shown_wrong += pred != labels[i]
        per_person[person] = (ok, n)
        correct += ok
        total += n
    return {"correct": correct, "total": total, "shown": shown, "shown_wrong": shown_wrong, "per_person": per_person}


def train() -> dict:
    """Şablon dosyasını yazar ve ölçüm özetini döndürür."""
    X, labels, persons, sample_ids = load_templates()
    counts = Counter(labels[::2])
    people = sorted(set(persons))

    results = leave_one_out(X, labels, sample_ids)
    same_dist = np.array([d for *_, d in results])
    finite = same_dist[np.isfinite(same_dist)]
    reject_distance = float(1.5 * np.percentile(finite, 95)) if len(finite) else 15.0
    accepted = [(t, p, c) for t, p, c, _ in results if c >= MIN_CONFIDENCE]

    TEMPLATES_PATH.parent.mkdir(parents=True, exist_ok=True)
    name = f"knn-{len(counts)}isaret-{len(people)}kisi"
    np.savez_compressed(TEMPLATES_PATH, X=X, labels=np.array(labels), reject_distance=reject_distance, temperature=TEMPERATURE, name=name)
    return {
        "name": name,
        "samples": len(results),
        "signs": len(counts),
        "persons": people,
        "per_sign": dict(sorted(counts.items())),
        "rep_out": {
            "correct": sum(t == p for t, p, _, _ in results),
            "total": len(results),
            "shown": len(accepted),
            "shown_wrong": sum(t != p for t, p, _ in accepted),
            "wrong_shown_list": [(t, p, round(c, 2)) for t, p, c in accepted if t != p],
            "low_confidence": dict(Counter(t for t, p, c, _ in results if c < MIN_CONFIDENCE).most_common()),
        },
        "person_out": leave_person_out(X, labels, persons) if len(people) >= 2 else None,
        "reject_distance": reject_distance,
    }


def main() -> int:
    if not any(LANDMARK_DIR.glob("*/*.npz")):
        print("Landmark dosyası yok. Önce: python ml/extract_landmarks.py")
        return 1
    r = train()
    ro = r["rep_out"]
    print(f"{r['samples']} tekrar (+ aynaları), {r['signs']} işaret, {len(r['persons'])} kişi: {', '.join(r['persons'])}")
    print(f"\nTekrar dışarıda (aynı kişi, iyimser): {ro['correct']}/{ro['total']} doğru (%{100 * ro['correct'] / ro['total']:.0f})")
    print(f"Güven eşiği {MIN_CONFIDENCE} ile: {ro['shown']} tekrar gösterilir, bunların {ro['shown_wrong']} tanesi yanlış;"
          f" {ro['total'] - ro['shown']} tekrar 'emin değilim' diye gösterilmez")
    for t, p, c in ro["wrong_shown_list"]:
        print(f"  yanlış gösterilen: {t} -> {p} (güven {c})")
    if ro["low_confidence"]:
        print("  düşük güvenle kalanlar:", ", ".join(f"{k}×{v}" for k, v in ro["low_confidence"].items()))
    po = r["person_out"]
    if po and po["total"]:
        print(f"\nKişi dışarıda (hiç görülmemiş kişi): {po['correct']}/{po['total']} doğru (%{100 * po['correct'] / po['total']:.0f});"
              f" gösterilen {po['shown']}, bunların {po['shown_wrong']} tanesi yanlış")
        for person, (ok, n) in po["per_person"].items():
            print(f"  {person}: {ok}/{n}")
    else:
        print("\nUYARI: kişi dışarıda ölçümü yapılamadı; en az iki kişinin aynı işaretleri kaydetmesi gerekir.")
    print(f"Tanınmama eşiği (uzaklık): {r['reject_distance']:.1f}")
    print(f"\nYazıldı: {TEMPLATES_PATH.relative_to(ROOT)} ({r['name']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
