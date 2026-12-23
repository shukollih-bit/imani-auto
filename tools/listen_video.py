"""Listen to a finished video: language of every 10 s, and what is said (Whisper). Prints everything."""
import subprocess, sys, glob
import numpy as np
from faster_whisper import WhisperModel
path = sys.argv[1]
SR = 16000
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"],
                     capture_output=True, check=True).stdout
a = np.frombuffer(raw, np.int16).astype(np.float32) / 32768
print(f"file {path}: {len(a)/SR/60:.1f} min")
m = WhisperModel("small", device="cpu", compute_type="int8")
counts = {}
for s in range(0, int(len(a) / SR), 10):
    seg = a[s * SR:(s + 10) * SR]
    if np.abs(seg).mean() < 0.003:
        print(f"{s//60:02d}:{s%60:02d}  (silence)"); continue
    lang, p, allp = m.detect_language(seg)
    counts[lang] = counts.get(lang, 0) + 1
    print(f"{s//60:02d}:{s%60:02d}  {lang} {p:.2f}  en={dict(allp).get('en',0):.2f}", flush=True)
print("windows per language:", counts)
print("=== what is said (English transcription of windows not detected as Arabic would show here) ===")
segs, info = m.transcribe(a, multilingual=True, vad_filter=True, beam_size=1)
for sg in segs:
    print(f"[{int(sg.start)//60:02d}:{int(sg.start)%60:02d}] {sg.text.strip()}", flush=True)
