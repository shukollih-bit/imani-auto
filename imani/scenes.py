"""The pictures of the surah videos: one new scene per surah, made with Cloudflare, always in the colour style of the
channel's palm video (fresh deep greens, creamy light, soft glow, a feel-good calm). The time of day changes from
video to video; it is the colours that stay the same. Nature only: no people, no buildings, no text."""
import json
import random
from pathlib import Path

from . import imagegen, living

ROOT = Path(__file__).resolve().parent.parent
HISTORY = ROOT / "state" / "history.json"

STYLE = ("real landscape photograph, wide shot at standing eye height, horizon in the lower third, wide open calm sky, "
         "something close, something in the middle and something far away, sharp natural detail in leaves, grass and water, "
         "rich fresh deep greens, creamy soft highlights, gentle warm glow in the light, soft low contrast sky, "
         "smooth harmonious colours, peaceful feel-good mood, no people, no animals, no buildings, no text, no watermark")
LIGHT = {
    "morning": "clear early morning light, pale cream and light blue sky, dew on the grass",
    "day": "bright soft daylight, gentle blue sky with a few white clouds, fresh air",
    "rain": "just after the rain, soft light through parting clouds, everything wet, fresh and shining",
    "mist": "quiet misty morning, soft pearl-white and pale green light, thin mist between the trees",
    "golden": "low soft sun, honey and cream sky",
    "dusk": "calm blue dusk, soft lavender and cream near the horizon, first stars",
    "night": "clear moonlit night, deep blue and teal sky full of soft stars, creamy moonlight on the water and leaves",
}
DAY = [
    ("palms_stream", "tall date palms beside a small winding stream in a wide green meadow", "golden"),
    ("palms_day", "a grove of date palms around a clear turquoise spring, long green grass", "day"),
    ("olive_hill", "old olive trees on a soft green hillside with small white wild flowers, wide valley behind", "morning"),
    ("waterfall_valley", "a slender waterfall falling into a clear pool in a lush green valley, ferns and mossy stones in front", "day"),
    ("forest_brook", "a clear brook over mossy stones in an open bright green forest", "mist"),
    ("flower_meadow", "a meadow of white and pale pink wild flowers beside a still lake, green hills far away", "morning"),
    ("mountain_lake", "a still mountain lake reflecting green slopes and white clouds, grass and stones on the shore", "day"),
    ("river_plain", "a wide calm river winding through green fields with scattered trees", "rain"),
    ("fig_garden", "a quiet garden with fig and pomegranate trees and a narrow water channel through the grass", "morning"),
    ("clouds_valley", "a green valley seen from a grassy ridge, soft white clouds drifting below", "mist"),
    ("almond_bloom", "almond trees in white blossom along a small stream, petals on the grass", "day"),
    ("reeds_lake", "tall reeds and water lilies at the edge of a calm lake, a line of far trees", "golden"),
    ("wheat_wind", "a field of tall young green wheat with one large tree, gentle hills far away", "rain"),
    ("lagoon", "a clear shallow turquoise lagoon with pale sand and leaning palm trees", "day"),
    ("cypress_path", "tall cypress trees above a green meadow with lavender, soft hills far away", "morning"),
    ("dunes_oasis", "a green oasis with palms and a pool between smooth pale sand dunes", "morning"),
]
NIGHT = [
    ("night_palms", "tall date palms beside a still pool in a green meadow", "night"),
    ("night_lake", "a still lake between dark green hills, the full moon reflected in the water", "night"),
    ("night_oasis", "an oasis with palms and a quiet pool between smooth sand dunes", "night"),
    ("night_sea", "gentle small waves on a sandy shore with grass on the dunes, the moon over the sea", "night"),
    ("night_meadow", "a meadow of white flowers and a small stream, dark trees far away", "night"),
    ("dusk_river", "a calm river through green fields, a few palms on the bank", "dusk"),
    ("dusk_hills", "soft layered green hills with one large tree near and a small lake", "dusk"),
    ("dusk_reeds", "tall reeds at a calm lake with the crescent moon above", "dusk"),
]


def pick(theme):
    """A scene that was not used lately; evening and sleep surahs get dusk or night."""
    pool = NIGHT if theme.get("palette") == "night" else DAY
    try:
        used = [u.get("scene") for u in json.loads(HISTORY.read_text(encoding="utf-8"))["used"] if u.get("scene")]
    except Exception:
        used = []
    fresh = [s for s in pool if s[0] not in used[-(len(pool) - 2):]]
    return random.choice(fresh or pool)


def loop(theme, work, W, H):
    """-> (moving loop, scene id). Any problem with the pictures: the channel's palm loop, never a bad picture."""
    backup = ROOT / "loops" / "golden_palms.mp4"
    try:
        sid, what, light = pick(theme)
        before = imagegen.BACKUPS
        pic = imagegen.generate_exact(f"{what}, {LIGHT[light]}. {STYLE}.")
        if pic is None or imagegen.BACKUPS != before:
            raise RuntimeError("no good picture this time")
        out = living.make(pic, Path(work) / f"loop_{sid}.mp4", W, H, seed=random.randrange(10 ** 6))
        print(f"[scenes] {sid} ({light})")
        return out, sid
    except Exception as e:
        imagegen.BACKUPS = 0
        print(f"::warning::surah picture: {e} - using the palm loop")
        return backup, "golden_palms"
