"""Makes the channel's spoken welcome and goodbye for the surah videos ONCE (Speko, Driton, Gheg).
If the files already exist nothing is made and no credit is spent."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from imani import tts  # noqa: E402

LINES = {
    "voice/kanali_hyrje.mp3": "Mirsevini në kanalin tonë, Imani. Zoti ju shpërbleftë!",
    "voice/kanali_mbyllje.mp3": "Zoti jua plotësoftë duatë. Faleminderit që na ndoqët.",
}
tts.SPEKO_VOICES["driton_geg"] = (tts.SPEKO_VOICES["driton"][0],
    "Native Albanian speaker from Kosovo (Prishtina) with a natural Gheg accent: Gheg vowels and melody, the final "
    "unstressed ë is silent. A warm, respectful 40-year-old man greeting his community before the Quran. Soft, calm "
    "and sincere, slow pace, clear pronunciation, a short pause between the sentences. Not theatrical.")
for name, text in LINES.items():
    f = ROOT / name
    if f.exists() and f.stat().st_size > 5000:
        print("already made, nothing spent:", name); continue
    tts.speak(text, "driton_geg", "+0%", f)
    print("made", name, round(tts.duration(f), 2), "s")
