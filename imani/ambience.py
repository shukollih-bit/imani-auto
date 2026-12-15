"""Background sound with zero copyright: generated from noise by ffmpeg.

No musical instruments (many viewers of Islamic content prefer that). Your own
licensed sound files in sounds/ take priority if you add any.
"""
import random
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOUNDS_DIR = ROOT / "sounds"

# every recipe is levelled to about -20 dB mean; ambience_volume in config sets the final level
RECIPES = {
    # soft rain: pink noise, high and low cut, gentle movement
    "rain": "anoisesrc=color=pink:amplitude=0.6:d={d},highpass=f=500,lowpass=f=7000,"
            "tremolo=f=0.3:d=0.15,equalizer=f=3000:t=q:w=1:g=3,volume=7dB",
    # ocean waves: deep noise that swells in and out every ~8 seconds
    "ocean": "anoisesrc=color=brown:amplitude=0.9:d={d},lowpass=f=1100,highpass=f=60,"
             "tremolo=f=0.12:d=0.75,volume=3.7dB",
    # wind: narrow band of noise that slowly breathes
    "wind": "anoisesrc=color=brown:amplitude=0.9:d={d},bandpass=f=420:width_type=h:w=380,"
            "tremolo=f=0.1:d=0.55,lowpass=f=1500,volume=7dB",
    # mountain stream: bright noise with fast, light flutter
    "stream": "anoisesrc=color=white:amplitude=0.4:d={d},highpass=f=1200,lowpass=f=6500,"
              "tremolo=f=6:d=0.25,tremolo=f=0.2:d=0.2,volume=4.6dB",
}


def make_ambience(kind, seconds, out_path):
    """Returns a path to an audio file at least `seconds` long, or None for silence."""
    if kind == "none":
        return None
    own = [p for p in SOUNDS_DIR.glob("*") if p.suffix.lower() in (".mp3", ".wav", ".ogg", ".m4a", ".flac")]
    if own and kind in ("random", "own"):
        return random.choice(own)
    # No generated noise any more (rain/ocean/wind/stream are switched off).
    # Only your own sound files in sounds/ (e.g. the nasheed) are used; otherwise silence.
    print(f"[ambience] none (no generated noise; asked for: {kind})")
    return None
    d = int(seconds) + 3
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", RECIPES[kind].format(d=d),
         "-ac", "2", "-ar", "48000", "-c:a", "libmp3lame", "-b:a", "128k", str(out_path)],
        check=True,
    )
    print(f"[ambience] {kind}")
    return Path(out_path)
