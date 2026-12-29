"""Turn the script into YouTube-ready, search-optimised metadata.

What it does:
  * title: main keyword first, max 100 chars (YouTube limit), no < >
  * description: keyword-rich first lines (shown in search), verse references,
    chapters with timestamps (long videos), subscribe link, credits, 3-5 hashtags
  * tags: AI tags + channel tags + versions WITHOUT ë/ç (many people type
    "durimi ne islam" instead of "durimi në islam"), trimmed to YouTube's 500-char limit
"""
import re

CHANNEL_URL = "https://www.youtube.com/@imanishqip"


def fold(s):
    return s.replace("ë", "e").replace("Ë", "E").replace("ç", "c").replace("Ç", "C")


def clean(s):
    return re.sub(r"[<>]", "", s or "").strip()


def ts(sec):
    sec = int(sec)
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def hashtag(word):
    w = re.sub(r"[^\wëçËÇ]", "", fold(word.replace(" ", "")), flags=re.U)
    return f"#{w.lower()}" if w else ""


def build_tags(ai_tags, base_tags, limit=480):
    out, seen = [], set()
    for t in [*ai_tags, *base_tags]:
        t = clean(t).lower().lstrip("#")
        for v in (t, fold(t)):
            if v and v not in seen and len(v) <= 60:
                seen.add(v); out.append(v)
    kept, total = [], 0
    for t in out:
        cost = len(t) + (2 if " " in t else 0) + 1
        if total + cost > limit:
            break
        kept.append(t); total += cost
    return kept


def build(kind, script, verses, cfg, chapters=None, extra_credit=""):
    title = clean(script["title"])
    title = title[:1].upper() + title[1:]  # always a capital first letter
    if len(title) > 100:
        title = title[:97].rsplit(" ", 1)[0] + "…"

    tags_ai = script.get("hashtags", [])[:3]
    if kind == "short":
        hashtags = ["#shorts", "#islamshqip", "#shqip", "#kuran"] + [hashtag(t) for t in tags_ai]
    else:
        hashtags = ["#islam", "#historiaislame" if not verses else "#kuranishqip", "#imani"] + [hashtag(t) for t in tags_ai]
    hashtags = list(dict.fromkeys(h for h in hashtags if h))[:5]

    lines = [clean(script["description"])]
    if verses:
        lines += ["", "📖 Ajetet në këtë video:"]
        for v in verses:
            lines.append(f"• Sure {v['surah_name']}, ajeti {v['ayah']} ({v['surah']}:{v['ayah']})")
    if chapters:
        lines += ["", "⏱️ Përmbajtja:"]
        lines += [f"{ts(t)} {clean(name)}" for t, name in chapters]
    lines += [
        "",
        f"🔔 Abonohu për këshilla islame çdo ditë: {CHANNEL_URL}?sub_confirmation=1",
        "💬 Shkruaj në komente: çfarë të preku më shumë?",
        "",
    ]
    if verses:
        lines += [cfg["translation_credit"], cfg.get("arabic_credit", "")]
    if extra_credit:
        lines.append(extra_credit)
    lines += ["", " ".join(hashtags)]
    description = re.sub(r"\n{3,}", "\n\n", clean("\n".join(lines)))[:4900]

    return {
        "title": title,
        "description": description,
        "tags": build_tags(script.get("tags", []) + [script.get("seo_keyword", "")], cfg["base_tags"]),
        "hashtags": hashtags,
    }
