"""End-to-end: plan → script (scenes) → voice per scene → images/maps → frames → video,
thumbnail and SEO metadata."""
import datetime as dt
import json
import os
import random
import re
import shutil
from pathlib import Path
from zoneinfo import ZoneInfo

import cv2

from . import quran, render, ambience, seo, thumbs, captions, imagegen
from .numbers_sq import speakable, spoken_len
from .tts import _estimate_words
from .video import Timeline, ImageScene, LoopScene, encode, XFADE
from .maps import Basemap, MapScene

ROOT = Path(__file__).resolve().parent.parent
HISTORY = ROOT / "state" / "history.json"
VERSE_INTRO = "Allahu i Madhëruar thotë në Kuranin Fisnik:"
MESSAGE_STYLE = ("real photograph, vertical feel, calm and quiet mood, soft low light, deep dark tones with one gentle warm glow, "
                 "cinematic, large simple dark area in the middle, no people, no animals close, no text, no watermark")
GAP = 0.25
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def load_json(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def _history():
    try:
        h = load_json(HISTORY)
    except Exception:
        h = {}
    h.setdefault("used", [])
    return h


def _save_history(h):
    HISTORY.write_text(json.dumps(h, ensure_ascii=False, indent=1), encoding="utf-8")


def _slug(s):
    s = s.lower().replace("ë", "e").replace("ç", "c")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:50] or "video"


def choose_format(kind, cfg, date):
    plan = cfg["weekly_plan"][kind]
    return plan[DAYS[date.weekday()]] if isinstance(plan, dict) else plan


# The three daily styles - never mixed:
#   ebabil : long history video + its teaser Short, flat 2D storybook illustrations, numbered chapters, no maps
#   hira   : one history Short with maps and painted scenes (geography), its own topic
#   (sure  : the recitation, made in recitation.py)
STYLES = ("ebabil", "hira")


def pick_history_topic(offset=0):
    """Topics in a fixed order (never used first, then the longest unused). The Ebabil pair takes the
    first, the Hira Short the second, so the two jobs (running side by side) never take the same story."""
    topics = load_json(ROOT / "topics_history.json")["topics"]
    used = [u.get("topic") for u in _history()["used"]]
    last_use = {t["id"]: max((i for i, u in enumerate(used) if u == t["id"]), default=-1) for t in topics}
    order = sorted(topics, key=lambda t: last_use[t["id"]])   # stable: unused ones keep the file order
    return order[offset % len(order)]


def today_history_topic(date, style="ebabil"):
    """Today's topic of this style, if a video of it was already made today (so the teaser and the long
    Ebabil video tell the same story)."""
    topics = {t["id"]: t for t in load_json(ROOT / "topics_history.json")["topics"]}
    for u in reversed(_history()["used"]):
        if u.get("date") == date.isoformat() and u.get("format") == "history" and u.get("topic") in topics \
                and u.get("style", "ebabil") == style:
            return topics[u["topic"]]
    return None


def pick_daily(cfg, wanted=None):
    """The daily Short: (type, item). The weekday gives the type (config "daily_short"), the item is the one
    not used yet, then the one used longest ago. wanted = an item id, or a type, for a run by hand."""
    lists = {k: v for k, v in load_json(ROOT / "topics_shorts.json").items() if isinstance(v, list)}
    for k, items in lists.items():
        for it in items:
            if it["id"] == wanted:
                return k, it
    day = DAYS[dt.datetime.now(ZoneInfo(cfg["youtube"].get("timezone", "Europe/Belgrade"))).weekday()]
    k = wanted if wanted in lists else cfg.get("daily_short", {}).get(day, "story")
    used = [u.get("topic") for u in _history()["used"]]
    last = {it["id"]: max((i for i, u in enumerate(used) if u == it["id"]), default=-1) for it in lists[k]}
    return k, min(lists[k], key=lambda it: last[it["id"]])


SURAH_NAMES = {10: "Junus", 13: "Rad", 17: "Isra", 18: "Kehf", 19: "Merjem", 20: "Taha", 21: "Enbija", 25: "Furkan",
               36: "Jasin", 49: "Huxhurat", 67: "Mulk", 71: "Nuh"}


def _closing(script, link):
    """The Short leads to the long video: a fixed last line, never written by the AI."""
    from upload import LOG, surah_video
    try:
        on_channel = surah_video(json.loads(LOG.read_text(encoding="utf-8")), link) if link else None
    except Exception:
        on_channel = None
    name = SURAH_NAMES.get(link) if on_channel else None     # never point to a surah that is not public
    if name and script.get("scenes"):
        script["scenes"].append({"narration": f"Suren {name} të plotë e gjen në kanalin tonë.", "highlight": f"Suren {name}",
                                 "visual": {"type": "image", "prompt": "open Quran on a wooden stand by a bright window with "
                                            "a green garden outside, no people", "setting": "open book by a window"}})
    return script


def pick_reflection():
    themes = load_json(ROOT / "topics.json")["themes"]
    used = _history()["used"]
    recent = [u.get("theme") for u in used[-len(themes) + 1:]]
    theme = random.choice([t for t in themes if t["id"] not in recent] or themes)
    used_refs = {r for u in used[-200:] for r in u.get("refs", [])}
    pool = [v for v in theme["verses"] if v not in used_refs] or theme["verses"]
    return theme, random.choice(pool)


def _cached(out_root, date, kind, key, write, demo=False):
    """Keep the script of this run: if the video is made again (backup voice), the same script is used
    and no text model is asked twice."""
    f = Path(out_root) / ".scripts" / f"{date.isoformat()}_{kind}_{_slug(str(key))}.json"
    if f.exists() and not demo:
        print(f"[{kind}] using the script already written in this run")
        return load_json(f)
    script = write()
    if not demo:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(script, ensure_ascii=False), encoding="utf-8")
    return script


def make_video(kind, cfg, llm, speak_fn, out_root, demo=False, fmt=None, topic=None, style=None, remake=False):
    date = dt.date.today()
    style = style or "ebabil"   # ebabil (long + teaser) or hira (geography Short)
    fmt = fmt or choose_format(kind, cfg, date)
    W, H = (cfg["short"]["width"], cfg["short"]["height"]) if kind == "short" else (cfg["long"]["width"], cfg["long"]["height"])
    vertical = H > W

    link = None     # surah number of the matching long video
    daily_type = None
    if style == "daily":
        daily_type, item = pick_daily(cfg, topic)
        topic, link = item, item.get("link")
        fmt = "reflection" if daily_type == "dua" else "history"
        print(f"[daily] {daily_type}: {item['id']}")
    verses, record = [], {"date": date.isoformat(), "kind": kind, "format": fmt}
    if style == "daily":
        if daily_type == "dua":
            verses = [quran.get_verse(topic["ref"], cfg["quran_edition_arabic"], cfg["quran_edition_albanian"])]
            write = lambda: llm.dua(topic, verses[0])   # noqa: E731
            record["refs"] = [topic["ref"]]
        elif daily_type == "message":
            from .story import message_script
            write = lambda: message_script(topic)   # noqa: E731
        elif daily_type == "advice":
            write = lambda: llm.advice(topic)   # noqa: E731
        else:
            write = lambda: llm.history(topic, kind, style=style)   # noqa: E731
        script = _cached(out_root, date, "daily", topic["id"], write, demo)
        from .writer import fix_all, has_broken_letters
        script = _closing(fix_all(script), link)
        if any(has_broken_letters(t) for t in json.dumps(script, ensure_ascii=False).split('"')):
            raise RuntimeError("broken letters in the script, not making this video")
        script["title"] = topic["title"]
        record.update(topic=topic["id"], style=style); theme_name = topic["title"]
    elif fmt == "history":
        topic = topic or today_history_topic(date, style) or pick_history_topic(0 if style == "ebabil" else 1)
        teaser = style == "ebabil" and kind == "short"
        print(f"[{kind}/history/{style}{' teaser' if teaser else ''}] {topic['title']}")
        script = _cached(out_root, date, f"{kind}_{style}", topic["id"],
                         lambda: llm.history(topic, kind, teaser=teaser, style=style), demo)
        record["topic"] = topic["id"]; theme_name = topic["title"]
        record["style"] = style
        link = topic.get("link")
        from .writer import fix_all, has_broken_letters
        script = fix_all(script)
        bad = [t for t in json.dumps(script, ensure_ascii=False).split('"') if has_broken_letters(t)]
        if bad:   # never read, caption or title broken letters
            raise RuntimeError(f"broken letters in the script, not making this video: {bad[:3]}")
        if teaser:
            record["teaser"] = True
            script["title"] = topic.get("yt_short") or script["title"]
        elif kind == "long":   # the title people search for, never one the AI made up
            script["title"] = topic.get("yt_title") or topic["title"]
    else:
        theme, ref = pick_reflection()
        v = quran.get_verse(ref, cfg["quran_edition_arabic"], cfg["quran_edition_albanian"])
        verses = [v]
        print(f"[{kind}/reflection] {theme['name']} {ref}")
        script = _cached(out_root, date, kind, ref, lambda: llm.reflection(theme["name"], v, kind), demo)
        record.update(theme=theme["id"], refs=[ref]); theme_name = theme["name"]

    if kind == "short" and isinstance(topic, dict):
        from .story import fixed_hook
        script = fixed_hook(script, topic)

    out_dir = Path(out_root) / f"{date.isoformat()}_{kind}_{_slug(script.get('slug') or script['title'])}"
    work = out_dir / "_work"
    work.mkdir(parents=True, exist_ok=True)

    palette = random.choice(cfg.get("palettes", ["day", "night", "pastel"]))
    eb_new = fmt == "history" and style == "ebabil" and (cfg.get("ebabil_identity") or os.environ.get("EBABIL_IDENTITY") == "1")
    if eb_new:
        palette = "ebabil"     # one fixed look for every Ebabil video (the channel's identity)
    if style == "daily":
        palette = "day"        # the palm video's fresh colours (imagegen.FRESH), no grey or pastel wash
    print(f"[{kind}] colour mood: {palette}")

    # 1. voice, scene by scene (scene length = its narration)
    message = daily_type == "message"
    gap = 0.6 if message else GAP      # a message breathes between its sentences
    scenes, t, mp3s = [], 0.0, []
    for i, sc in enumerate(script["scenes"]):
        vis = sc.get("visual", {}) or {}
        text = sc.get("narration", "").strip()
        if vis.get("type") == "verse" and verses:
            v = verses[0]
            text = f"{VERSE_INTRO} {v['albanian']} {quran.citation(v)}."
        mp3 = work / f"s{i:03d}.mp3"
        _, dur = speak_fn(speakable(text), cfg["voice"], cfg["voice_rate"], mp3)
        words = _estimate_words(text, dur, weigh=spoken_len)  # captions keep digits ("1461")
        scenes.append({**sc, "visual": vis, "start": t, "end": t + dur,
                       "words": [{**w, "start": w["start"] + t, "end": w["end"] + t} for w in words],
                       "verse": verses[0] if vis.get("type") == "verse" and verses else None,
                       "year": vis.get("year") if vis.get("type") == "map" else None})
        mp3s.append(mp3)
        t += dur + gap
    total = t - gap + (1.0 if message else 1.4)
    audio = work / "voice.mp3"
    render.concat_audio(mp3s, gap, audio)
    if kind == "short" and total > cfg["short"]["max_seconds"] + 1.4:
        print(f"[short] warning: {total:.0f}s – longer than a classic Short")

    # 2. images (API) before rendering
    imagegen.STYLE_MODE = "fresh" if style == "daily" else "ebabil" if eb_new else ("illustrated" if (fmt == "history" and style == "ebabil") else "painted")
    captions.LOOK = "ebabil" if eb_new else "default"
    for sc in scenes:
        v = sc["visual"]
        if v.get("type") in ("image", "verse"):
            sc["image"] = imagegen.generate(v.get("prompt") or v.get("setting") or "", v.get("setting", ""),
                                            vision_check=cfg.get("image_vision_check", True), palette=palette)
    msg_loop = None
    if message:      # one calm picture, slowly alive for the whole Short
        pic = None if demo else imagegen.generate_exact(f"{topic['scene']}, {MESSAGE_STYLE}")
        scenes[0]["image"] = pic or imagegen.generate(topic["scene"], vision_check=cfg.get("image_vision_check", True), palette="night")
        try:
            if not demo:
                from . import living
                msg_loop = living.make(scenes[0]["image"], work / "message_loop.mp4", W, H, seed=random.randrange(10 ** 6))
        except Exception as e:
            print(f"::warning::moving picture: {e} - a slow zoom is used")
        for sc in scenes:
            sc["hold"] = gap - 0.08
    n_img = sum(1 for sc in scenes if sc.get("image"))
    if imagegen.BACKUPS > max(1, n_img // 5):   # don't publish a video full of grey backup pictures
        raise RuntimeError(f"{imagegen.BACKUPS} of {n_img} pictures failed – not making this video")
    imagegen.BACKUPS = 0
    base = Basemap() if any(sc["visual"].get("type") == "map" for sc in scenes) else None

    # 3. timeline: each visual starts slightly before its narration and crossfades into the next
    motions = ["in", "left", "out", "right"]
    items = []
    for i, sc in enumerate(scenes[:1] if message else scenes):
        vstart = 0.0 if i == 0 else sc["start"] - 0.15
        items.append({"vstart": vstart, "sc": sc})
    for i, it in enumerate(items):
        it["vend"] = items[i + 1]["vstart"] + XFADE if i + 1 < len(items) else total
        sc = it["sc"]
        v = sc["visual"]
        if message:
            it["make"] = (lambda p: lambda d: LoopScene(msg_loop, W, H, d, 0.30) if msg_loop else ImageScene(p, W, H, d, "in", 0.35, palette))(sc.get("image"))
        elif v.get("type") == "map" and base is not None:
            it["make"] = (lambda spec: lambda d: MapScene(base, spec, W, H, d))(v)
        else:
            mo = v.get("motion") if v.get("motion") in motions else motions[i % 4]
            if vertical and mo in ("in", "out"):
                mo = "left" if i % 2 else "right"   # square image on a tall screen: pan across it
            dim = 0.42 if v.get("type") == "verse" and style == "daily" else 0.38 if v.get("type") == "verse" else \
                (0.24 if i == 0 else 0.10) if style == "daily" else 0.0   # bright pictures: white text stays readable
            it["make"] = (lambda p, m, dm: lambda d: ImageScene(p, W, H, d, m, dm, palette))(sc.get("image"), mo, dim)

    # 4. subtitles, sound, render
    ass = work / "subs.ass"
    cap_scenes = [{**sc, "headline": sc.get("headline") if i == 0 else None} for i, sc in enumerate(scenes)]
    if kind == "long" and style == "ebabil" and cfg.get("chapter_cards", True):   # "02 / 05"-style chapter header with progress bar
        starts = [i for i, sc in enumerate(scenes) if sc.get("chapter")]
        if starts and starts[0] != 0:
            starts = [0] + starts
        if len(starts) >= 3:
            for k, i0 in enumerate(starts):
                t0 = scenes[i0]["start"] if i0 else scenes[0]["end"]     # not over the opening headline
                t1 = scenes[starts[k + 1]]["start"] - 0.2 if k + 1 < len(starts) else total
                title = scenes[i0].get("chapter") or "Hyrje"
                if t1 - t0 > 2:
                    cap_scenes.append({"start": t0, "end": t1, "words": [], "chapter_card": (k, len(starts), title)})
    captions.build(ass, W, H, cap_scenes, cfg["fonts"], cfg["channel_name"], total)
    amb = ambience.make_ambience(cfg.get("ambience", "random"), total + 2, work / "ambience.mp3")
    video = out_dir / "video.mp4"
    encode(Timeline(W, H, items, total), audio, ass, video, amb, cfg.get("ambience_volume", 0.25), ROOT / "fonts")

    # 5. thumbnail: first cinematic image (or the first map)
    first_img = next((sc["image"] for sc in scenes if sc.get("image")), None)
    if first_img is None and base is not None:
        m = MapScene(base, scenes[0]["visual"], 1280 if not vertical else 1080, 720 if not vertical else 1920, 3)
        first_img = work / "map_thumb.jpg"
        cv2.imwrite(str(first_img), m.frame(3))
    if palette == "ebabil" and first_img is not None:   # thumbnail in the same purple-night-gold identity
        from .video import _grade
        g = work / "thumb_ebabil.jpg"
        cv2.imwrite(str(g), _grade(cv2.imread(str(first_img)), "ebabil"))
        first_img = g
    if kind == "long" and isinstance(topic, dict) and topic.get("thumb"):    # says everything without the title
        thumbs.make_punchy_thumbnail(first_img, out_dir / "thumbnail.jpg", "", topic["thumb"], cfg["fonts"])
    else:
        thumbs.make_thumbnail(first_img, out_dir / "thumbnail.jpg", script.get("thumbnail_text") or theme_name,
                              cfg["fonts"], vertical)

    # 6. SEO metadata
    chapters = None
    if kind == "long":
        chapters = [(0, scenes[0].get("chapter") or "Hyrje")]
        chapters += [(sc["start"], sc["chapter"]) for sc in scenes[1:] if sc.get("chapter")]
        if len(chapters) < 3:
            chapters = None
    uses_maps = base is not None and not base.synthetic
    meta = seo.build(kind, script, verses, cfg, chapters,
                     extra_credit="Hartat: NASA Blue Marble, Natural Earth." if uses_maps else "")
    if link:
        meta["link_surah"] = link
    if fmt == "history" or style == "daily":
        meta["topic"] = record["topic"]
        meta["teaser"] = bool(record.get("teaser"))
        meta["style"] = style
        if remake:   # a replacement for a broken video: never counted as today's daily video
            meta["remake"] = True
    meta.update({"kind": kind, "format": fmt, "palette": palette, "theme": theme_name, "duration_sec": round(total, 1),
                 "categoryId": cfg.get("youtube", {}).get("category_id", "27")})
    (out_dir / "metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "script.json").write_text(json.dumps(script, ensure_ascii=False, indent=2), encoding="utf-8")

    if not demo:
        h = _history(); h["used"].append(record); _save_history(h)
    shutil.rmtree(work, ignore_errors=True)
    print(f"[{kind}] done → {video} ({total:.1f}s)")
    return out_dir
