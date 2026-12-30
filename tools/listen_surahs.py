"""Finds the exact ayah times of the surahs in recitations.json (saved in state/ayah_times.json).
usage: listen_surahs.py SHARD SHARDS"""
import json
import sys
import tempfile
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from imani import library, listen, recitation  # noqa: E402

k, n = int(sys.argv[1]), int(sys.argv[2])
cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
conf = json.loads((ROOT / "recitations.json").read_text(encoding="utf-8"))
todo = sorted({n for t in conf["themes"] if t.get("reciter", "aaqib") in library.SOURCES
               for n in ([p["surah"] for p in t["parts"]] if t.get("parts") else [t["surah"]])})
known = json.loads(listen.CACHE.read_text(encoding="utf-8")) if listen.CACHE.exists() else {}
todo = [s for s in todo if library.key(library.pick(s, "aaqib", None)["url"]) not in known]
bad = 0
for s in todo[k::n]:
    print(f"\n=== surah {s}", flush=True)
    try:
        ayahs, _ = recitation.surah_text(s, cfg["quran_edition_arabic"], cfg["quran_edition_albanian"])
        e = library.pick(s, "aaqib", None)
        f = Path(tempfile.gettempdir()) / f"s{s}.mp3"
        f.write_bytes(recitation._get_file(e["url"]))
        listen.times_for(library.key(e["url"]), f, [a["arabic"] for a in ayahs], s)
        f.unlink()
    except Exception:
        traceback.print_exc(); bad += 1
print("failed:", bad)
