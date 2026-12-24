"""Makes the channel's spoken welcome and goodbye for the surah videos ONCE (Speko, Driton, Gheg).
If the files already exist nothing is made and no credit is spent."""
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from imani import tts  # noqa: E402

LINES = {
    "voice/kanali_hyrje.mp3": "Mirsevini në kanalin tonë, Imani. Zoti ju shpërbleftë!",
    "voice/kanali_mbyllje.mp3": "Zoti ju plotësoftë duatë. Faleminderit që na ndoqët.",
}
tts.SPEKO_VOICES["driton_geg"] = (tts.SPEKO_VOICES["driton"][0],
    "Native Albanian speaker from Kosovo (Prishtina) with a natural Gheg accent: Gheg vowels and melody, the final "
    "unstressed ë is silent. A warm, respectful 40-year-old man greeting his community before the Quran. Soft, calm "
    "and sincere, slow pace, every word fully and clearly pronounced (especially plotësoftë duatë), a short pause between the sentences. Not theatrical.")
MUST = {"voice/kanali_hyrje.mp3": ["kanalin"], "voice/kanali_mbyllje.mp3": ["plot", "du", "ndoq"]}


def check(f):
    """Free check of the finished voice: a strong model must understand the words."""
    from faster_whisper import WhisperModel
    a = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", str(f), "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                                     capture_output=True, check=True).stdout, "<i2").astype(np.float32) / 32768
    segs, _ = WhisperModel("large-v3", device="cpu", compute_type="int8").transcribe(a, language="sq", beam_size=5)
    return " ".join(x.text.strip() for x in segs)


for name, text in LINES.items():
    f = ROOT / name
    if f.exists() and f.stat().st_size > 5000:
        print("already made, nothing spent:", name); continue
    for attempt in range(3):
        tts.speak(text, "driton_geg", "+0%", f)
        heard = check(f)
        print("heard:", heard)
        if all(k in heard.lower() for k in MUST[name]):
            break
    print("made", name, round(tts.duration(f), 2), "s")
