"""Full-surah recitation videos (16:9), e.g. "Sureja Mulk para gjumit".

* Audio: ONLY from the no-claim library (quran_library.json, Approved CC0 recordings: Aaqib Azeez,
  Copyright Free Sadaqah), one file per surah. Each ayah's start time is heard in the recording
  (listen.py, saved in state/ayah_times.json), so every ayah's Arabic text + Albanian translation
  (Sherif Ahmeti) is on screen exactly while it is recited.
* Every surah opens with the same short welcome and ends with the same goodbye (voice/kanali_hyrje.mp3 and
  voice/kanali_mbyllje.mp3, made once with Speko, never made again). No synthetic voice over the Quran itself.
* The picture is ONE calm moving scene for the whole surah: a new Cloudflare picture in the channel's colour style
  (scenes.py), brought to life with depth and a slow glide (living.py). Backup: loops/golden_palms.mp4.
* Themes with a "cinematic_intro" block get a longer opening instead (see intro.py): flower garden,
  mist, petals, swans and veils, a soft slow narration, the title, then the recitation.
* 3-5 calm background scenes for the theme, each held for minutes with a very slow camera move and
  long soft crossfades; the video ends on its first scene so it loops smoothly.
"""
import datetime as dt
import json
import re
import subprocess
import time
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

from . import ambience, captions, imagegen, intro as cinematic, library, listen, scenes as scenery, stockloops, thumbs
from .tts import duration
from .video import ImageScene, LoopScene, Timeline, encode

ROOT = Path(__file__).resolve().parent.parent
CONF = ROOT / "recitations.json"
HISTORY = ROOT / "state" / "history.json"
SURAH_API = "https://api.alquran.cloud/v1/surah/{n}/editions/{ar},{sq}"
FPS = 24 # calm, slow motion: 24 fps is plenty and renders faster
RUKJE_NOTE = ("🤍 Rukja është lutje me fjalët e Allahut. Mbrojtja dhe shërimi janë vetëm nga Allahu. "
              "Për sëmundje, vizitoni edhe mjekun.")
XFADE = 4.0 # long soft crossfade between scenes
BISMILLAH = "بِسْمِ ٱللَّهِ ٱلرَّحْمَٰنِ ٱلرَّحِيمِ"


def _get(url, binary=False):
    last = None
    for i in range(4):
        try:
            r = requests.get(url, timeout=60)
            r.raise_for_status()
            return r.content if binary else r.json()
        except Exception as e:
            last = e
            time.sleep(3 * (i + 1))
    raise RuntimeError(f"download failed {url}: {last}")


def _get_file(url):
    """Download a whole-surah audio file (Wikimedia asks for a descriptive User-Agent)."""
    last = None
    for i in range(4):
        try:
            r = requests.get(url, timeout=120, headers={"User-Agent": "imani-auto/1.0 (https://www.youtube.com/@imanishqip) python-requests"})
            r.raise_for_status()
            return r.content
        except Exception as e:
            last = e
            time.sleep(3 * (i + 1))
    raise RuntimeError(f"download failed {url}: {last}")


def surah_arabic_name(n, cfg):
    return _get(SURAH_API.format(n=n, ar=cfg["quran_edition_arabic"], sq=cfg["quran_edition_albanian"]))["data"][0]["name"]


def pages(a, s, e):
    """A very long ayah (up to a whole page, like 2:282) as several screens that follow the recitation: cut at a
    pause mark in the Arabic and at a comma or full stop in the translation. -> [(start, end, verse)]"""
    ar, sq = a["arabic"].split(), a["albanian"].split()
    n = max(-(-len(ar) // 36), -(-len(a["albanian"]) // 400))
    if n < 2 or len(ar) < 3 * n or len(sq) < 3 * n:
        return [(s, e, a)]
    letters = [sum(1 for c in w if "\u0621" <= c <= "\u064a" or c == "\u0671") or 1 for w in ar]
    cs, cl = [0], [0]
    for w in sq:
        cs.append(cs[-1] + len(w) + 1)
    for x in letters:
        cl.append(cl[-1] + x)
    qi, ai = [0], [0]
    for k in range(1, n):
        def cost(i, f, ok, cum, slack):     # distance from the ideal place, a natural pause is worth `slack` of the text
            return abs(cum[i] / cum[-1] - f) + (0 if ok else slack)
        q = min(range(qi[-1] + 2, len(sq) - 1), key=lambda i: cost(i, k / n, sq[i - 1][-1] in ".;:!?,)", cs, 0.25 / n)
                + (0.12 / n if sq[i - 1][-1] in ":,)" else 0))      # the end of a sentence is better than a comma
        f = cs[q] / cs[-1]
        w = min(range(ai[-1] + 2, len(ar) - 1), key=lambda i: cost(i, f, any("\u06d6" <= c <= "\u06dc" for c in ar[i - 1]), cl, 0.2 / n))
        qi.append(q); ai.append(w)
    qi.append(len(sq)); ai.append(len(ar))
    t = [s + (e - s) * cl[i] / cl[-1] for i in ai]
    return [(t[k], t[k + 1] - (0.3 if k + 1 < n else 0),
             {**a, "arabic": " ".join(ar[ai[k]:ai[k + 1]]), "albanian": " ".join(sq[qi[k]:qi[k + 1]])}) for k in range(n)]


def surah_text(n, ar_ed, sq_ed):
    data = _get(SURAH_API.format(n=n, ar=ar_ed, sq=sq_ed))["data"]
    ar, sq = data[0], data[1]
    out = []
    for a, t in zip(ar["ayahs"], sq["ayahs"]):
        txt = a["text"].strip()
        if a["numberInSurah"] == 1 and n not in (1, 9):
            if txt.startswith(BISMILLAH):
                txt = txt[len(BISMILLAH):].strip()
            else: # the text source writes the Bismillah with slightly different marks: drop its 4 words
                w = txt.split()
                if len(w) > 4 and w[0].startswith("ب") and "س" in w[0]:
                    txt = " ".join(w[4:])
        out.append({"ayah": a["numberInSurah"], "arabic": txt, "albanian": t["text"].strip(),
                    "surah": n, "surah_name": ar["englishName"]})
    return out, ar["englishName"]


# The recitation loops: surreal, almost heavenly nature (no people, no faces), chosen in turn per video.
PARADISE = [
    "a lush green oasis between pale sand dunes, crystal turquoise pool, tall palm trees, blossoming flowers",
    "a giant waterfall pouring from emerald cliffs into a turquoise lagoon, mist and a soft rainbow",
    "a deep tropical jungle with ancient trees, hanging vines, ferns and beams of soft light, a clear stream",
    "a calm green forest of tall trees with a carpet of moss and white flowers, morning mist between the trunks",
    "an ocean shore at night with glowing bioluminescent turquoise waves under a sky full of stars",
    "the milky way over a still lake in the mountains, stars reflected perfectly in the water",
    "a hidden desert oasis at night, palm trees and a glowing pool under countless stars",
    "a valley of many thin waterfalls falling into turquoise pools surrounded by flowering trees",
    "floating islands with waterfalls and blossoming trees above a sea of soft clouds, surreal and heavenly",
    "a crystal clear river winding through a meadow of wild flowers between green mountains",
    "a tropical lagoon of impossibly clear turquoise water with white sand and leaning palm trees",
    "a mossy rainforest waterfall pool with orchids and ferns, sparkling droplets in the light",
]
NIGHT_PARADISE = [
    "an ocean at night with glowing bioluminescent turquoise water and a sky full of stars",
    "the milky way above a quiet desert oasis with palm trees reflected in still water",
    "a valley of softly glowing flowers and a luminous river under a starry sky",
    "moonlit waterfalls into a still lake with floating glowing petals",
    "a calm green forest at night with fireflies and a starry sky between the trees",
]
# Themes about mothers, babies, family or marriage also show people - never a face:
# seen from behind, or only their hands.
FAMILY_SCENES = {
    "mother": ["a mother in a long dress and headscarf seen from behind, holding her baby, walking in a flowering meadow",
               "close-up of a mother's hands gently holding a newborn baby's tiny hand, soft light, no faces",
               "a pregnant woman in a long flowing dress and headscarf seen from behind, standing by a calm turquoise lake"],
    "family": ["a family of four seen from behind walking hand in hand along a green path toward a waterfall",
               "close-up of a father's and a child's hands holding together over a blanket of flowers, no faces"],
    "marriage": ["a husband and wife in modest clothes seen from behind, sitting by a lake under the stars",
                 "close-up of two hands, a man's and a woman's, holding each other over a table with tea, no faces"],
}


def loop_scenes(th, n=8):
    """The pictures of a recitation: heavenly nature (oases, waterfalls, jungles, forests, stars, glowing sea),
    a different set for each theme; themes about mothers, family or marriage add people with no faces."""
    pool = NIGHT_PARADISE + PARADISE if th.get("palette") == "night" else PARADISE
    start = sum(map(ord, th["id"])) % len(pool)
    nature = [pool[(start + i) % len(pool)] + ", no people" for i in range(len(pool))]
    words = (th["id"] + " " + th.get("title", "")).lower()
    people = []
    if any(k in words for k in ("pregnan", "mother", "nën", "shtatz", "baby", "foshnj", "fëmij", "istigfar")):
        people = FAMILY_SCENES["mother"]
    elif any(k in words for k in ("family", "familj", "shtëpi", "home")):
        people = FAMILY_SCENES["family"]
    elif any(k in words for k in ("marriage", "martes", "bashkëshort")):
        people = FAMILY_SCENES["marriage"]
    people = [p + ", faces not visible" for p in people]
    out = []
    for i in range(n):   # nature first, people woven in every other picture
        if people and i % 2 == 1:
            out.append(people.pop(0))
        else:
            out.append(nature.pop(0))
    return out


WELCOME, GOODBYE = ROOT / "voice" / "kanali_hyrje.mp3", ROOT / "voice" / "kanali_mbyllje.mp3"
WELCOME_TEXT, GOODBYE_TEXT = "Mirsevini në kanalin tonë *Imani*", "Zoti ju plotësoftë *duatë* / Faleminderit që na ndoqët"


def _loudness(path):
    err = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", err)[-1])


def _same_level(voice, target, out):
    """The welcome/goodbye exactly as loud as the recitation (never above a safe peak)."""
    gain = max(-20.0, min(20.0, target - _loudness(voice)))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(voice), "-af",
                    f"volume={gain:.1f}dB,alimiter=limit=0.89:level=false", "-c:a", "aac", "-b:a", "192k", str(out)], check=True)
    return out


def pick_theme(conf, theme_id=None, day=None):
    themes = conf["themes"]
    if theme_id:
        return next(t for t in themes if t["id"] == theme_id)
    try:
        used = [u.get("recitation") for u in json.loads(HISTORY.read_text())["used"]
                if u.get("posted", True)]     # "posted": false = made, but never put on the channel
    except Exception:
        used = []
    themes = [t for t in themes if not t.get("short")] or themes  # the daily 19:00 slot is long-form only
    themes = [t for t in themes if t.get("reciter", "aaqib") in library.SOURCES]  # only the allowed human reciter
    by_id = {t["id"]: t for t in themes}
    plan = conf.get("plan", {})
    if (day or dt.datetime.now(ZoneInfo("Europe/Belgrade")).date()).weekday() == 4 and plan.get("friday") in by_id:
        return by_id[plan["friday"]]     # every Xhuma
    order = [i for i in plan.get("order", []) if i in by_id]
    order += [i for i in by_id if i not in order and i != plan.get("friday")]
    last = {i: max((k for k, u in enumerate(used) if u == i), default=-1) for i in order}
    return by_id[min(order, key=lambda i: last[i])]     # not made yet first (in plan order), then the oldest


def make(cfg, speak_fn, out_root, theme_id=None, reciter=None):
    conf = json.loads(CONF.read_text(encoding="utf-8"))
    th = pick_theme(conf, theme_id)
    reciter_key = reciter or th.get("reciter") or conf["default_reciter"]
    if reciter_key not in library.SOURCES:  # only the no-claim library reciters are allowed
        raise RuntimeError(f"reciter '{reciter_key}' is not in the no-claim library (allowed: {list(library.SOURCES)})")
    rc = conf["reciters"][reciter_key]
    cin = th.get("cinematic_intro") # optional cinematic opening (intro.py)
    welcome = th.get("welcome") # optional silent welcome card, no voice at all: {"text": ..., "seconds": 5, "fade": 3}
    # Owner's rule (24 Dec): the one fixed welcome before the surah and the one fixed goodbye after it; nothing
    # else is spoken, and the Quran itself is only ever the human recitation.
    no_ai_voice = True   # never switchable: no narration may be made for a recitation video
    if no_ai_voice:
        cin = None
        welcome = welcome or {"text": th.get("thumbnail_text", ""), "seconds": 5, "fade": 3}
    W, H = cfg["long"]["width"], cfg["long"]["height"]
    short = th.get("short") # vertical Short (max ~1 min): {"max_seconds": 58, "hook_seconds": 4.5}
    if short:
        W, H = cfg.get("short", {}).get("width", 1080), cfg.get("short", {}).get("height", 1920)
    date, scene_id = dt.date.today(), ""
    # config "recitation_no_text": {"count": N}: the next N recitations are only the picture loop, no text
    try:
        made_nt = sum(1 for u in json.loads(HISTORY.read_text()).get("used", []) if u.get("no_text"))
    except Exception:
        made_nt = 0
    channel_voice = not short
    if channel_voice:
        if not (WELCOME.exists() and GOODBYE.exists()):
            raise RuntimeError("voice/kanali_hyrje.mp3 / kanali_mbyllje.mp3 are missing (workflow 'Surah setup')")
        welcome = None
    no_text = (not short) and made_nt < int(cfg.get("recitation_no_text", {}).get("count", 0))
    if no_text:
        print(f"[recitation] picture loop only, no text on screen ({made_nt + 1} of {cfg['recitation_no_text']['count']})")
    out_dir = Path(out_root) / f"{date.isoformat()}_recitation_{th['id']}"
    work = out_dir / "_work"
    work.mkdir(parents=True, exist_ok=True)
    print(f"[recitation] {th['id']} – surah {th['surah']} – {rc['name']}"
          + (" – cinematic intro" if cin else ""))

    ayahs, sname = surah_text(th["surah"], cfg["quran_edition_arabic"], cfg["quran_edition_albanian"])

    # 1. audio parts: intro voice, Bismillah, every ayah
    parts, segs = [], [] # segs: (start, end, ayah dict or None)
    intro = work / "intro.mp3"
    if cin:
        cinematic.narrate(cin["narration"], cin.get("voice", cfg["voice"]), cin.get("voice_rate", "-18%"),
                          cin.get("voice_pitch", "-6Hz"), intro, work)
    elif channel_voice:
        intro = WELCOME   # brought to the recitation's level below
    elif th.get("intro_file"): # ready-made intro voice in the repo (e.g. Lira, made with Speko)
        intro = ROOT / th["intro_file"]
    elif not welcome:
        raise RuntimeError("an AI voice in a recitation video is forbidden")
    if not welcome:
        parts.append(intro)
    outro = GOODBYE if channel_voice else None
    # The surah audio comes ONLY from the no-claim library (quran_library.json): one CC0 file per surah.
    full = dict(th.get("audio") or {})
    if full.get("url"):
        entry = library.find(full["url"])
    else:
        entry = library.pick(th["surah"], reciter_key, full.get("style"))
        full["url"] = entry["url"]
    if entry is None:
        raise RuntimeError(f"{full['url']} is not in the no-claim library (quran_library.json) - refusing to use it")
    print(f"[recitation] audio: {entry['reciter']} - {entry['style']} - {entry['licence']} ({entry['source']})")
    fa = work / ("surah." + full["url"].split("?")[0].rsplit(".", 1)[-1])
    fa.write_bytes(_get_file(full["url"]))
    texts = [a["arabic"] for a in ayahs]
    heard = listen.times_for(library.key(full["url"]), fa, texts, th["surah"])
    starts, bismillah = heard["starts"], heard.get("bismillah")
    if channel_voice:
        level = _loudness(fa)
        parts[0] = _same_level(WELCOME, level, work / "welcome.m4a")
        outro = _same_level(GOODBYE, level, work / "goodbye.m4a")
    fm = work / "surah.m4a"
    cut = []
    if short:  # a Short keeps only the ayahs that fit in about a minute
        other = (duration(intro) + 0.6 if not welcome else 0) + (duration(outro) + 0.6 if outro else 0)
        lead = float(welcome.get("seconds", 5)) if welcome else 1.5
        budget = float(short.get("max_seconds", 58)) - 2 - other - lead
        keep = max(1, sum(1 for i in range(1, len(starts)) if starts[i] - 0.1 <= budget))
        if keep < len(starts):
            cut = ["-t", f"{starts[keep] - 0.1:.2f}"]
            starts = starts[:keep]
        print(f"[recitation] Short: ayahs 1-{len(starts)}")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(fa), *cut, "-c:a", "aac", "-b:a", "192k", str(fm)],
                   check=True)
    full["starts"] = starts
    parts.append(fm)
    if outro:
        parts.append(outro)
    GAP = 1.0 if channel_voice else 0.6
    t = float(cin.get("lead", 12)) if cin else (float(welcome.get("seconds", 5)) if welcome else 1.5) # pictures first
    times = []
    for i, p in enumerate(parts):
        d = duration(p)
        times.append((t, t + d))
        t += d + GAP
        if i == 0 and cin:
            t += float(cin.get("title_seconds", 5)) # the title, alone, before the Bismillah
    total = t + (1.0 if short else 4.0) # calm ending on the first scene
    audio = work / "recitation.m4a"
    _concat(parts, times, total, audio)
    if welcome: # after the silent welcome card the surah fades in softly
        faded = work / "recitation_fade.m4a"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(audio), "-af",
                        f"afade=t=in:st={times[0][0]:.2f}:d={float(welcome.get('fade', 3)):.1f}"
                        + f",afade=t=out:st={max(0.0, times[-1][1] - float(welcome.get('fade_out', 2.5))):.2f}:d={float(welcome.get('fade_out', 2.5)):.1f}",
                        "-c:a", "aac", "-b:a", "160k", str(faded)], check=True)
        audio = faded
    intro_end = 0.0
    if cin:
        intro_end = times[1][0] - 1.0 # the opening is over (and silent) 1 s before the Quran starts
        # (no nature sound under the opening any more)

    # 2. background scenes (one colour mood per theme), held for minutes, slow camera
    palette = th.get("palette", "night")
    vision = cfg.get("image_vision_check", True)
    loop_palette = "paradise_night" if palette == "night" else "paradise"
    # owner's rule: LOOP VIDEOS only, never still pictures (stills only for the optional Short format)
    if short:
        imgs = [imagegen.generate(p, "", vision, loop_palette) for p in th["scenes"]]
    elif not cfg.get("recitation_stock_loops"):   # one new scene per surah, moving from the first second to the last
        loop_file, scene_id = scenery.loop(th, work, W, H)
        imgs = [loop_file]
    else:
        n_loops = max(3, min(8, int((total - intro_end) // 90) + 1))
        imgs = stockloops.make_loops(n_loops, work / "loops", W, H, night=(palette == "night"),
                                     seed=sum(map(ord, th["id"])) + dt.date.today().toordinal())
    if cin and cin.get("shots"): # new pictures for the opening
        intro_imgs = [imagegen.generate(p, "", vision, cin.get("palette", "blush")) for p in cin["shots"]]
    else: # no "shots": the opening reuses the theme's own (already made) pictures
        intro_imgs = list(imgs) if cin else []
    if imagegen.BACKUPS > 1:
        raise RuntimeError(f"{imagegen.BACKUPS} background pictures failed – not making this video")
    rest = total - intro_end
    single = len(imgs) == 1 and str(imgs[0]).endswith(".mp4")
    n = len(imgs) if short or single else max(2, min(len(imgs), int(rest // 90) + 1)) # at least ~1.5 min per scene
    imgs = imgs if single else imgs[:n] + [imgs[0]] # end on the first picture → smooth loop
    seg = rest / (len(imgs) - 0.6) # last (loop) scene is shorter
    motions = ["in", "right", "out", "left"]
    dim = 0.0 if no_text else float(th.get("dim", 0.32)) # darker background = easier to read the ayah text
    items = cinematic.build_items(intro_imgs, W, H, intro_end, XFADE) if cin else []
    first_main = len(items)
    for i, img in enumerate(imgs):
        if cin:
            vstart = intro_end - XFADE + i * seg # crossfade out of the opening
        else:
            vstart = 0.0 if i == 0 else i * seg - XFADE
        items.append({"vstart": vstart, "img": img, "motion": motions[i % 4]})
    for i, it in enumerate(items):
        it["vend"] = items[i + 1]["vstart"] + XFADE if i + 1 < len(items) else total
        if i >= first_main:
            if str(it["img"]).endswith(".mp4"):
                it["make"] = (lambda p: lambda d: LoopScene(p, W, H, d, 0.0 if no_text else 0.08, 0.0 if no_text else 0.40))(it["img"])
            else:
                it["make"] = (lambda p, m: lambda d: ImageScene(p, W, H, d, m, dim, palette, zoom=0.06))(
                    it["img"], it["motion"])

    # 3. on-screen text: title over the intro, then each ayah (Arabic + Albanian) while it is recited
    if cin: # title after the narration, alone on screen
        scenes = [{"start": times[0][1] + 0.6, "end": times[1][0] - 1.2, "headline": th["thumbnail_text"],
                   "words": []}]
    elif welcome: # "Mire se vini" on the first picture, in silence
        hook_end = float(short.get("hook_seconds", 4.5)) if short else times[0][0] - 0.4 # a Short: hook over the opening
        scenes = [{"start": 0.3, "end": hook_end, "headline": welcome["text"], "words": []}]
    else:
        scenes = [{"start": 0.4, "end": times[0][1] + 0.3, "headline": WELCOME_TEXT, "words": []}]
    off = (2 if th["surah"] not in (1, 9) else 1) - (1 if welcome else 0) # no intro part with a welcome card
    shown = min(len(ayahs), len(times) - off) # ayahs actually in the video
    vt = times[off:]
    if full: # each ayah on screen from its start time inside the whole-surah file
        s0, e0 = times[0 if welcome else 1]
        st = [s0 + float(x) for x in full["starts"]]
        # on screen a breath before the reciter's first word; the old text is gone when the new one comes
        vt = [(max(0.0, x - 0.2), (st[i + 1] - 0.55) if i + 1 < len(st) else e0) for i, x in enumerate(st)]
        if bismillah is not None and not no_text:
            b = surah_text(1, cfg["quran_edition_arabic"], cfg["quran_edition_albanian"])[0][0]
            scenes.append({"start": max(0.0, s0 + bismillah - 0.2), "end": st[0] - 0.55, "words": [],
                           "verse": {**b, "ref": "Bismilahi"}})
        shown = min(len(ayahs), len(vt))
    for a, (s, e) in zip(ayahs, vt):
        for s1, e1, part in (pages(a, s, e) if full and not short else [(s, e, a)]):
            scenes.append({"start": s1, "end": e1, "verse": part, "words": []})
    if outro: # thank-you text while the outro voice plays
        scenes.append({"start": times[-1][0], "end": times[-1][1] + 1.5,
                       "headline": GOODBYE_TEXT, "words": []})
    ass = work / "subs.ass"
    if no_text:   # only the picture loop: no title, no ayah text, no channel tag
        scenes = []
    captions.build(ass, W, H, scenes, cfg["fonts"], "" if no_text else cfg["channel_name"], total)

    amb = ambience.make_ambience(th.get("ambience", "none"), total + 2, work / "ambience.mp3")
    video = out_dir / "video.mp4"
    encode(Timeline(W, H, items, total, xfade=XFADE, fps=FPS), audio, ass, video, amb, 0.10, ROOT / "fonts")

    thumb_bg = imgs[0]
    if str(thumb_bg).endswith(".mp4"):   # a still from the first loop video
        thumb_bg = work / "thumb_bg.jpg"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "4", "-i", str(imgs[0]), "-frames:v", "1",
                        str(thumb_bg)], check=True)
    if short:
        thumbs.make_thumbnail(thumb_bg, out_dir / "thumbnail.jpg", th["thumbnail_text"], cfg["fonts"], False)
    else:   # a person that fits the topic, the surah's name in large Arabic, a few big words
        thumbs.make_punchy_thumbnail(scenery.thumb_picture(th) or thumb_bg, out_dir / "thumbnail.jpg",
                                    surah_arabic_name(th["surah"], cfg),
                                     th.get("thumb") or ("DËGJOJENI", th["surah_name_sq"].upper(), "ME PËRKTHIM SHQIP!"), cfg["fonts"])

    # 4. metadata (no AI needed). Never a claim the video does not keep: with no text on screen, nothing
    # about a translation or the Arabic text in the title, the about line or the credits.
    mins = int(total // 60)
    title, about = th["title"], th["about"]
    if th.get("titles"):     # a weekly surah: another title each week
        try:
            before = sum(1 for u in json.loads(HISTORY.read_text())["used"] if u.get("recitation") == th["id"])
        except Exception:
            before = 0
        title = th["titles"][before % len(th["titles"])]
    if no_text:
        title = re.sub(r"\s*(?:me|dhe)\s+(?:tekst(?:in)?\s+arab\s+(?:dhe|e)\s+)?përkthim(?:in)?(?:\s+shqip)?",
                       "", title, flags=re.I)
        title = re.sub(r"\s{2,}", " ", title).strip(" |–-")
        about = re.sub(r"\s*(?:Dëgjoje me qetësi,\s*)?(?:Me|me) tekstin arab dhe përkthimin shqip[^.]*\.", "", about).strip()
        about = re.sub(r",\s*tekstin arab dhe përkthimin shqip[^.]*", "", about).strip().rstrip(",")
        if about and not about.endswith((".", "!", "?")):
            about += "."
        assert "përkthim" not in title.lower() and "përkthim" not in about.lower(), (title, about)
    is_rukje = title.lower().startswith("rukje")
    hashtags = (["#rukje"] if is_rukje else ["#sureja"]) + ["#kuranshqip", "#islamshqip", "#perkthimshqip"][:2 if no_text else 3]
    desc = "\n".join([
        about, "",
        f"📖 Sureja {th.get('surah_name_sq', sname)} ({th['surah']}) – {('ajetet 1–' + str(shown)) if short else (str(len(ayahs)) + ' ajete')}"
        + (", vetëm recitim i qetë me pamje natyre, pa tekst në ekran." if no_text else ", me tekstin arab dhe përkthimin shqip për çdo ajet."),
        ("⏱️ 1 minutë Kuran për bekime gjatë gjithë ditës." if short else f"⏱️ Kohëzgjatja: rreth {mins} minuta."), "",
        f"🔔 Abonohu: https://www.youtube.com/@imanishqip?sub_confirmation=1",
        "🤲 Shkruaj në komente një lutje për veten dhe familjen tënde.", "",
        *([RUKJE_NOTE, ""] if is_rukje else []),
        rc["credit"], *([] if no_text else [cfg["translation_credit"], cfg.get("arabic_credit", "")]), "",
        " ".join(hashtags),
    ])
    tags = list(dict.fromkeys(th["tags"] + ["kuran", "kurani shqip", "recitim kurani", rc["name"].lower()]))
    meta = {"title": title[:100], "description": desc, "tags": tags, "hashtags": hashtags,
            "kind": "short" if short else "long", "format": "recitation", "surah": 0 if short else th["surah"], "theme": th["id"], "palette": palette,
            "duration_sec": round(total, 1), "categoryId": cfg.get("youtube", {}).get("category_id", "27")}
    (out_dir / "metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        h = json.loads(HISTORY.read_text())
    except Exception:
        h = {"used": []}
    h.setdefault("used", []).append({"date": date.isoformat(), "kind": "long", "format": "recitation",
                                     "recitation": th["id"], "no_text": no_text, "scene": scene_id})
    HISTORY.write_text(json.dumps(h, ensure_ascii=False, indent=1), encoding="utf-8")
    import shutil
    shutil.rmtree(work, ignore_errors=True)
    print(f"[recitation] done → {video} ({total / 60:.1f} min)")
    return out_dir


def _concat(parts, times, total, out):
    """Place every part at its start time (adelay) on a silent bed – keeps the recitation's own quality."""
    inputs, filt, labels = [], [], []
    for i, (p, (s, _)) in enumerate(zip(parts, times)):
        inputs += ["-i", str(p)]
        ms = int(s * 1000)
        filt.append(f"[{i}:a]aresample=44100,aformat=channel_layouts=stereo,adelay={ms}|{ms}[a{i}]")
        labels.append(f"[a{i}]")
    filt.append("".join(labels) + f"amix=inputs={len(labels)}:normalize=0:duration=longest,"
                f"apad=whole_dur={total:.2f}[out]")
    script = Path(out).with_suffix(".filter")
    script.write_text(";".join(filt))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex_script", str(script),
                    "-map", "[out]", "-c:a", "aac", "-b:a", "160k", str(out)], check=True)
