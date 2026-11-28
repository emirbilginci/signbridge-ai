"""Cümle katmanı: tanınan işaret dizisini Türkçe cümleye ve okuma tonuna çevirir.

Şu anki sürüm yalnızca tabloya bakar:
1. İşaret dizisi backend/scenarios.json içindeki bir senaryoyla birebir
   eşleşirse o senaryonun cümlesi döner.
2. Eşleşmezse işaretlerin Türkçe yazımları yan yana konur. Bu bir çeviri
   DEĞİLDİR; yalnızca ne tanındığını gösterir.

Claude API ile serbest cümle kurma, TİD bilen ekip üyesi işaret sıralarını
doğruladıktan sonra buraya eklenecek.
"""

from __future__ import annotations

import csv
import json
import os
import urllib.request
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VOCABULARY_PATH = ROOT / "ml" / "vocabulary.csv"
SCENARIOS_PATH = Path(__file__).resolve().parent / "scenarios.json"

TONE_PRIORITY = {"acil": 2, "soru": 1, "normal": 0}


@lru_cache
def load_vocabulary() -> list[dict]:
    """ml/vocabulary.csv -> [{"id": "AGRI", "turkce": "Ağrı", "ton": "normal"}, ...]"""
    with open(VOCABULARY_PATH, encoding="utf-8") as f:
        return [{"id": r["id"], "turkce": r["turkce"], "ton": r["ton"]} for r in csv.DictReader(f)]


@lru_cache
def _by_id() -> dict[str, dict]:
    with open(VOCABULARY_PATH, encoding="utf-8") as f:
        return {r["id"]: r for r in csv.DictReader(f)}


@lru_cache
def _scenarios() -> dict[tuple[str, ...], str]:
    with open(SCENARIOS_PATH, encoding="utf-8") as f:
        return {tuple(s["glosses"]): s["text"] for s in json.load(f)["scenarios"]}


def tone_for(glosses: list[str]) -> str:
    """Dizideki en yüksek öncelikli ton: acil > soru > normal."""
    tones = [_by_id().get(g, {}).get("ton", "normal") for g in glosses]
    return max(tones, key=lambda t: TONE_PRIORITY.get(t, 0), default="normal")


def _claude_sentence(glosses: list[str]) -> str | None:
    """ANTHROPIC_API_KEY varsa Claude ile doğal Türkçe cümle üretir.

    Senaryo tablosunda eşleşme yoksa çağrılır. API yoksa veya hata olursa None döner.
    """
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key:
        return None
    words = [_by_id().get(g, {}).get("turkce", g) for g in glosses]
    prompt = (
        "Aşağıdaki Türk işaret dili sözcükleri afet veya kriz anında bir kişi tarafından işaretlendi. "
        "Bu sözcüklerden kısa, doğal ve anlaşılır bir Türkçe cümle yaz. "
        "Sadece cümleyi yaz, başka şey ekleme.\n\nSözcükler: " + ", ".join(words)
    )
    payload = json.dumps({
        "model": "claude-sonnet-5-5",
        "max_tokens": 128,
        "messages": [{"role": "user", "content": prompt}],
    }).encode()
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=payload,
        headers={
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read())
        return data["content"][0]["text"].strip()
    except Exception:
        return None


def build_sentence(glosses: list[str]) -> tuple[str, str]:
    """(Türkçe cümle, ton) döndürür."""
    tone = tone_for(glosses)
    text = _scenarios().get(tuple(glosses))
    if text is None:
        # Önce Claude ile dene (API key varsa); olmazsa yerel birleştirme.
        text = _claude_sentence(glosses) or fallback_text(glosses)
    return text, tone


def fallback_text(glosses: list[str]) -> str:
    """Senaryo tablosunda olmayan dizi için: işaretlerin Türkçe yazımı yan yana.

    Art arda gelen harfler (parmak alfabesi) tek kelime olarak birleştirilir:
    HARF_A, HARF_B, HARF_C -> "ABC".

    Bütün olarak tanınan cümleler (grup = cumle) kendi metinleriyle, olduğu gibi yazılır.
    """
    words: list[str] = []
    spelling = False
    for g in glosses:
        row = _by_id().get(g, {})
        word = row.get("turkce", g)
        if row.get("grup") == "cumle":
            words.append(word)
            spelling = False
        elif row.get("grup") == "alfabe":
            if spelling:
                words[-1] += word
            else:
                words.append(word)
            spelling = True
        else:
            words.append(word if not words else tr_lower(word))
            spelling = False
    return " ".join(words)


def tr_lower(word: str) -> str:
    """Türkçe küçük harfe çevirir. Python'un lower() işlevi İ ve I harflerinde yanlış sonuç verir."""
    return word.replace("İ", "i").replace("I", "ı").lower()
