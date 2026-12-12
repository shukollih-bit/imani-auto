"""Fetch Quran verses verbatim (Arabic + Albanian) from api.alquran.cloud.

The AI never writes Quran text: every verse shown or spoken comes from here.
"""
import json
import time
from pathlib import Path

import requests

API = "https://api.alquran.cloud/v1/ayah/{ref}/editions/{ar},{sq}"
CACHE = Path(__file__).resolve().parent.parent / "state" / "quran_cache.json"

BISMILLAH_PREFIX = "بِسْمِ ٱللَّهِ ٱلرَّحْمَٰنِ ٱلرَّحِيمِ"


def _load_cache():
    try:
        return json.loads(CACHE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def get_verse(ref: str, ar_edition="quran-uthmani", sq_edition="sq.ahmeti") -> dict:
    """ref like '2:153'. Returns dict with arabic, albanian, surah_name, surah, ayah."""
    cache = _load_cache()
    key = f"{ref}|{ar_edition}|{sq_edition}"
    if key in cache:
        return cache[key]

    url = API.format(ref=ref, ar=ar_edition, sq=sq_edition)
    last_err = None
    for attempt in range(4):
        try:
            r = requests.get(url, timeout=30)
            r.raise_for_status()
            data = r.json()["data"]
            break
        except Exception as e:  # network hiccup → retry
            last_err = e
            time.sleep(2 * (attempt + 1))
    else:
        raise RuntimeError(f"Could not fetch verse {ref}: {last_err}")

    by_ed = {d["edition"]["identifier"]: d for d in data}
    ar = by_ed[ar_edition]
    sq = by_ed[sq_edition]
    arabic = ar["text"].strip()
    if ar["numberInSurah"] == 1 and ar["surah"]["number"] not in (1, 9) and arabic.startswith(BISMILLAH_PREFIX):
        arabic = arabic[len(BISMILLAH_PREFIX):].strip()

    verse = {
        "ref": ref,
        "surah": ar["surah"]["number"],
        "ayah": ar["numberInSurah"],
        "surah_name": ar["surah"]["englishName"],        # e.g. "Al-Baqara"
        "arabic": arabic,
        "albanian": sq["text"].strip(),
    }
    cache[key] = verse
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    return verse


def citation(v: dict) -> str:
    """Spoken/written citation in Albanian."""
    return f"Sure {v['surah_name']}, ajeti {v['ayah']}"
