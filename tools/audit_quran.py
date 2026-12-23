"""Listen to every file in quran_library.json and find the ones that contain English speech.
For each file, 30-second windows across the whole recording go through Whisper's language
detection. A file is ARABIC only if every window is Arabic (or silence/music-free recitation).
Writes audit/quran_language.json."""
import json, os, subprocess, sys, tempfile, time
import numpy as np, requests
from faster_whisper import WhisperModel

lib = json.load(open("quran_library.json"))
entries = lib["entries"]
model = WhisperModel("small", device="cpu", compute_type="int8")
SR = 16000
out = []
os.makedirs("audit", exist_ok=True)
UA = {"User-Agent": "ImaniShqipAudit/1.0 (github.com/shukollih-bit/imani-auto)"}

def load(url, path):
    for a in range(4):
        try:
            with requests.get(url, headers=UA, timeout=300, stream=True) as r:
                r.raise_for_status()
                with open(path, "wb") as f:
                    for ch in r.iter_content(1 << 16):
                        f.write(ch)
            return
        except Exception as e:
            err = e; time.sleep(10 * (a + 1))
    raise err

for i, e in enumerate(entries):
    rec = {k: e.get(k) for k in ("surah", "name", "reciter", "source", "url")}
    try:
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a")
            load(e["url"], p)
            raw = subprocess.run(["ffmpeg", "-v", "error", "-i", p, "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"],
                                 capture_output=True, check=True).stdout
        a = np.frombuffer(raw, np.int16).astype(np.float32) / 32768
        dur = len(a) / SR
        n = max(3, min(16, int(dur // 60) + 2))
        starts = np.linspace(0, max(0, dur - 30), n)
        wins = []
        for s in starts:
            seg = a[int(s * SR): int((s + 30) * SR)]
            if len(seg) < SR * 5 or np.abs(seg).mean() < 0.003:
                continue
            lang, prob, allp = model.detect_language(seg)
            top = dict(sorted(allp, key=lambda x: -x[1])[:3])
            wins.append({"at": round(float(s)), "lang": lang, "p": round(float(prob), 2),
                         "en": round(float(dict(allp).get("en", 0)), 2)})
        english = [w for w in wins if w["lang"] == "en" or w["en"] >= 0.30]
        rec.update(minutes=round(dur / 60, 1), windows=wins,
                   verdict="ENGLISH" if english else ("ARABIC" if wins else "UNCLEAR"))
    except Exception as ex:
        rec.update(verdict="ERROR", error=str(ex)[:200])
    out.append(rec)
    print(f"{i+1:3}/{len(entries)} {rec['verdict']:8} {rec['surah']:3} {rec['name']:<22} {rec['source']}", flush=True)
    json.dump(out, open("audit/quran_language.json", "w"), ensure_ascii=False, indent=1)
print({v: sum(r["verdict"] == v for r in out) for v in ("ARABIC", "ENGLISH", "UNCLEAR", "ERROR")})
