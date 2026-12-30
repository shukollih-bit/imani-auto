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


# ---------- thumbnail pictures: one person (or family) that fits the topic, never a face
PERSON = ("seen from behind, back to the camera, face not visible, the whole person from head to knees in the frame with air "
          "above the head, on the right side of the picture, modest simple clothes, the left side open and calm")
THUMB_STYLE = ("real photograph, wide shot, warm soft backlight, rich fresh greens, creamy golden highlights, gentle glow, "
               "date palms and a small stream far behind, feel-good mood, no text, no watermark")
THUMB = {
    "maryam_pregnancy": "close-up of two hands resting gently on a pregnant belly, modest long cream dress with long sleeves to the wrists, the end of a cream headscarf falling over the chest, no hair, only the middle of the body in the picture, cropped below the neck",
    "maryam_mothers": "a mother in a long cream dress and long headscarf carrying her baby on her shoulder",
    "luqman_mothers": "a mother in a long dress and headscarf holding the hand of her small child",
    "anbiya_children": "a husband and wife in modest clothes, she wears a long headscarf, looking at an empty wooden cradle",
    "isra_parents": "a grown son walking arm in arm with his elderly mother in a long headscarf",
    "furkan_marriage": "a husband and wife in modest clothes walking side by side, she wears a long headscarf",
    "rum_family": "a father, a mother in a long headscarf and two small children walking hand in hand",
    "huxhurat_family": "a father, a mother in a long headscarf and one child sitting together on the grass",
    "nur_home": "a warm small stone house with glowing windows in a green garden, a woman in a long headscarf at the door",
    "yasin_morning_home": "a small stone house in a green morning garden, a man in a long simple robe opening the gate",
    "fatiha_home": "a small stone house in a green morning garden, a family walking to the door",
    "taha_anxiety": "a man in a simple long shirt sitting on a stone by the stream, shoulders relaxed",
    "rad_heart": "a woman in a long headscarf sitting on the grass by the stream",
    "rahman_calm": "a woman in a long headscarf standing in a meadow of white flowers",
    "junus_shifa": "a man in a long simple robe with both hands raised in prayer by a calm lake",
    "feth_success": "a young student with a backpack walking up a green hill path toward the light",
    "ibrahim_bereqet": "a farmer in simple clothes in a field of tall ripe wheat",
    "talak_rizq": "a man in a simple long shirt walking on a path through green fields toward the light",
    "nuh_istigfar": "a man in a simple long robe with both hands raised in prayer in soft rain light",
    "kahf_friday": "a man with thick short dark hair, bareheaded, in a long simple white robe walking toward a small village mosque among palms",
    "rukje_femije": "a mother in a long cream dress and long headscarf sitting beside a simple wooden cradle, one hand resting on the cradle",
    "rukje_msysh": "a father in simple long clothes and a mother in a long headscarf holding the hands of their small child between them",
    "rukje_qetsim": "a woman in a long headscarf sitting on the grass by a still lake",
    "rukje_sherim": "a grown son in simple clothes standing beside his elderly mother in a long headscarf, his arm around her shoulders",
    "bekare_home": "a warm small stone house with glowing windows in a green garden, a family in modest clothes walking to the door, the mother in a long headscarf",
    "yasin": "a man in a long simple robe sitting on the grass reading an open book",
}
NIGHT_THUMB = "a man with short hair in a long simple robe sitting by a still pool, calm moonlit night, deep blue sky full of stars, creamy moonlight"


def thumb_picture(theme):
    """A new Cloudflare picture for the thumbnail, or None (then a still of the video is used)."""
    what = THUMB.get(theme["id"])
    style = THUMB_STYLE
    if what is None:
        what = NIGHT_THUMB if theme.get("palette") == "night" else THUMB["rahman_calm"]
    if what == NIGHT_THUMB:
        style = THUMB_STYLE.replace("warm soft backlight, ", "").replace("creamy golden highlights, ", "")
    try:
        person = "no head, no face, on the right side of the picture" if "below the neck" in what else PERSON
        return imagegen.generate_exact(f"{what}. {person}. {style}.")
    except Exception as e:
        print(f"::warning::thumbnail picture: {e} - using a still of the video")
        return None
