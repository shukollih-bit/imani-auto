"""The Imani no-claim Quran audio library: the ONLY allowed source for recitation audio.

quran_library.json holds the Approved (CC0 1.0) recordings from Imani_Quran_audio_library.xlsx.
Recitation videos may only use a file that is in it; anything else (EveryAyah, King Fahd Complex
reciters, mp3quran, Quran.com ...) is refused, because those recordings get Content ID claims.
"""
import json
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
LIB = ROOT / "quran_library.json"
# STRICT (owner's rule): only a named human reciter. Aaqib Azeez on Wikimedia Commons is the only one allowed.
# "Copyright Free Sadaqah" (unnamed reciter, cannot be verified as a human recitation) is blocked.
SOURCES = {"aaqib": "Wikimedia Commons"}  # reciter key -> library source
STYLE_ORDER = ["Murattal", "Murattal v2", "Mujawwad", "Not stated"]  # calm murattal first


def entries():
    data = json.loads(LIB.read_text(encoding="utf-8"))["entries"]
    return [e for e in data if e.get("verdict") == "Approved" and str(e.get("licence", "")).startswith("CC0")
            and e.get("source") == "Wikimedia Commons" and "Aaqib Azeez" in e.get("reciter", "")]


def key(url):
    """Same file, whatever the link form (Special:FilePath/… or upload.wikimedia.org/…/…)."""
    name = unquote(unquote(url.split("?")[0].rstrip("/").rsplit("/", 1)[-1]))
    return name.replace("_", " ").strip().lower()


def find(url):
    k = key(url)
    return next((e for e in entries() if key(e["url"]) == k), None)


def pick(surah, reciter=None, style=None):
    """The library recording to use for a surah (optionally from one reciter / in one style)."""
    cands = [e for e in entries() if e["surah"] == int(surah)]
    if reciter and reciter in SOURCES:
        cands = [e for e in cands if e["source"] == SOURCES[reciter]] or cands
    if style:
        cands = [e for e in cands if e["style"] == style] or cands
    if not cands:
        raise LookupError(f"Surah {surah} has no approved recording in the no-claim library – "
                          "choose another surah or add an approved CC0 file to quran_library.json")
    cands.sort(key=lambda e: STYLE_ORDER.index(e["style"]) if e["style"] in STYLE_ORDER else 9)
    return cands[0]


def reciter_key(entry):
    return next((k for k, v in SOURCES.items() if v == entry["source"]), "aaqib")
