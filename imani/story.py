"""Scene-by-scene scripts for the two formats:
  * history  – Islamic history story (maps + cinematic scenes)
  * reflection – one Quran verse (verbatim from the API) + reflection, cinematic scenes

Two AI passes: write, then review (facts, invented quotes, depiction rules, Albanian).
"""
import json
import re

from .places import PLACES, COUNTRIES
from .writer import _call_llm, _check

RULES = """You write scripts for "Imani: Dialogje Islame", an Albanian-language Islamic YouTube channel
(audience: Muslims in Kosovo, Albania, North Macedonia, Montenegro and the diaspora).

STYLE: like top history Shorts: a hook in the first 3 seconds (surprising fact or question), short
punchy sentences, a new visual every 3-5 seconds, a satisfying ending. Warm and respectful.
Narration in correct standard Albanian (gegë words are fine only in names). Write years and numbers
as digits everywhere (e.g. 1461, 313; the system converts them for the voice). Write centuries in
words ("në shekullin e pesëmbëdhjetë"), never Roman numerals.

RELIGIOUS RULES (mandatory):
- Never quote a hadith, never write "Pejgamberi tha ...", never invent quotes or sources.
- Never write or paraphrase Quran verses yourself (the system inserts verses verbatim).
- Refer to the Prophet respectfully: "Pejgamberi Muhamed, alejhi selam" on first mention, later "Pejgamberi".
- Only well-established historical facts. If a number or date is uncertain, leave it out.
- No politics, no sects, no criticism of other groups.

IMAGE RULES for "prompt" (English, for an AI image model):
- Show places, architecture, landscapes, objects (manuscripts, lamps, ships, caravans, markets).
- People ONLY as small distant silhouettes or seen from behind. NEVER faces.
- RECURRING CHARACTER (the channel's signature): in about 1 of every 3 image scenes show "the traveler":
  a faceless figure seen from behind or in silhouette, wearing a simple off-white robe and a dark green
  shawl, often holding a small brass lantern. Describe him with exactly those words every time. Or show
  only his hands (making dua, holding a tasbih, turning manuscript pages). Never his face.
- Do not ask for golden hour, sunset or golden light (the system sets the colours).
- NEVER depict any prophet, companion (sahaba), angel, God, or a "holy light figure". Do not name them.
- Idols only as plain rough blocks of stone, without face, body or decoration. NEVER a statue, god or symbol of any
  real religion (no Hindu, Buddhist, Christian or Jewish figures, temples, crosses, stars or kippahs).
- No text in images. Historically plausible (7th-19th century), no modern objects unless the story is modern.

OUTPUT: valid JSON only."""

SCENE_SCHEMA = """Each scene:
{"narration": "1-2 short sentences in Albanian",
 "highlight": "1-3 consecutive words copied exactly from the narration (the key words)",
 "visual": {"type": "image", "prompt": "...", "setting": "short safe fallback scene", "motion": "in|out|left|right"}
        or {"type": "map", "places": [place keys], "route": [place keys in travel order, optional],
            "highlight": [country names, optional], "zoom": "close|region|wide", "year": "622 (optional)"}
}"""

META = """ "title": "SEO title, 45-60 chars, main search phrase first; normal Albanian sentence case, but every proper name with a capital letter (Bagdad, Uhud, Ibn Sina)",
 "seo_keyword": "main Albanian search phrase",
 "description": "2-4 sentences, first one contains the keyword",
 "tags": ["12-15 Albanian search phrases"],
 "hashtags": ["3 words without #"],
 "thumbnail_text": "3-6 words; mark 1-2 key words with *stars*",
 "slug": "short-ascii-slug\""""


STORY = """VISUAL STYLE: no map scenes: every visual is {"type": "image"} - painted landscapes, places, objects and small
silhouettes seen from behind, bright and rich in colour. Do not use "the traveler". This is a story FROM THE QURAN: tell only what the listed facts say, in your own simple
words, and say which surah it is in. No extra details from other sources, no invented dialogue. Never show a prophet:
show the place, the sea, the fire, the tree, the animal, never the person: when a sentence is about the prophet, the
picture has NO people at all. If others are needed: tiny far silhouettes in long ancient robes. Every prompt says
"ancient times, no modern clothes, no modern objects"."""


def _places_hint():
    return ", ".join(PLACES)


TEASER = """THIS SHORT IS THE TEASER of today's long video about the same story (both go out at the same time).
Open with the most gripping moment of the story, give 2-3 striking facts, build tension, and do NOT tell the ending.
Scene 1 headline must create curiosity. The last scene invites viewers to watch the full story, e.g.
"Historinë e plotë e gjen te videoja e gjatë në kanalin tonë." (no question for comments).
Title: curiosity-driven, different from a plain topic name."""


KEEP = """KEEP THE VIEWER (this decides whether the Short is shown to anyone; most people swipe in the first 2 seconds):
- Scene 1 is given below. Use its narration and headline word for word. Scene 2 must continue straight from it.
- Never open or fill with "Sot do të flasim", "ky është një tregim", "kjo është bukuria e kësaj historie" or a summary.
- Not a flat narration: talk to one person ("ti"). Every scene gives one new concrete thing (an action, a picture, a turn)
  and leaves the next one open: "Por...", "Dhe pastaj...", "Askush nuk e priste këtë.". Mostly 5-11 words per scene.
- Scene 1 picture: the one thing the headline is about, huge and close, filling the middle of the frame (the fire itself,
  the giant fish, the wall of water), never a wide empty place. No scene that only says "the Quran tells this".
- The last scene is one concrete sentence the viewer takes along, never "kjo është shenjë e madhe".
- The rhythm to copy (only the rhythm, not the content): "E hodhën në zjarr. Por zjarri nuk e dogji." / "Pse e bënë
  këtë? Sepse ai ua theu idhujt." / "Vetëm më të madhin e la në këmbë." / "Mblodhën dru. Ndezën një zjarr të tmerrshëm." /
  "Ai ishte vetëm. Askush nuk doli ta mbronte." / "Por një urdhër erdhi nga Allahu." / "Dhe zjarri u bë i ftohtë."
- Keep the strongest moment for the second-last scene. No general praise, no moral that repeats what was shown.
- Grammar: "Surja Merjem" as the subject, "Suren Merjem" only as the object or after "në"."""


def _lines(topic):
    """Story Shorts: every spoken word is written by hand (the AI once called a prophet a saviour); it only makes the pictures."""
    if not topic.get("lines"):
        return ""
    return f"""THE WORDS ARE FINISHED. Exactly {len(topic['lines']) + 1} scenes: scene 1 = the hook, then one scene for each of these
narrations, in this order, copied word for word: {json.dumps(topic['lines'], ensure_ascii=False)}
Your work: for every scene a picture that shows exactly what its sentence says (never a library, office, room with
bookshelves or modern object), and the highlight. This replaces every rule above about the length and the text."""


def fixed_lines(script, topic):
    texts, scenes = topic.get("lines"), script.get("scenes") or []
    if not texts or not scenes:
        return script
    texts = [topic["hook"][0], *texts]
    while len(scenes) < len(texts):
        scenes.append(json.loads(json.dumps(scenes[-1])))
    del scenes[len(texts):]
    for sc, text in zip(scenes, texts):
        if (sc.get("highlight") or "").lower() not in text.lower():
            sc["highlight"] = ""
        sc["narration"] = text
    return script


def message_script(item):
    """"Mesazh për ty": 5 handwritten sentences said to the viewer over one calm scene. No text model is used."""
    lines = item["lines"]
    plain = [ln.replace("*", "") for ln in lines]
    return {"title": item["title"], "slug": item["id"], "thumbnail_text": lines[0], "seo_keyword": "mesazh islam shqip",
            "description": " ".join(plain[:3]) + "\n\nNjë mesazh i shkurtër islam në shqip, për zemrën tënde."
            + (f"\n📚 Burimi: {item['source']}" if item.get("source") else ""),
            "tags": item.get("tags", []) + ["mesazh islam", "mesazh për ty", "fjalë të bukura islame", "motivim islam shqip", "këshilla islame"],
            "hashtags": [],
            "scenes": [{"narration": p, "message": ln, "highlight": "", "visual": {"type": "message", "prompt": item["scene"]}}
                       for p, ln in zip(plain, lines)]}


def _keep(topic):
    h = topic.get("hook")
    return f"""{KEEP}
Scene 1 narration: {json.dumps(h[0], ensure_ascii=False)} headline: {json.dumps(h[1], ensure_ascii=False)}
{_lines(topic)}""" if h else ""


def fixed_hook(script, topic):
    """The first words of a Short are ours, never the AI's: the spoken sentence and the big text on the first frame."""
    h, scenes = topic.get("hook"), script.get("scenes") or []
    if not h or not scenes:
        return script
    first = scenes[0]
    if (first.get("narration") or "").strip().lower().startswith("e para") or (first.get("visual") or {}).get("type") == "verse":
        scenes.insert(0, {"visual": {**(first.get("visual") or {}), "type": "image"}})    # the AI forgot the hook
    for sc in scenes:      # picture models turn "idol" into a real religion's statue
        v = sc.get("visual") or {}
        for k in ("prompt", "setting"):
            if v.get(k):
                v[k] = re.sub(r"\b(idols?|statues?|sculptures?|figurines?)\b", "rough uncarved standing stones", v[k], flags=re.I)
    scenes[0].update(narration=h[0], headline=h[1], highlight="")
    for sc in scenes[1:]:
        sc.pop("headline", None)
    script["thumbnail_text"] = h[1]
    return script


EBABIL = """VISUAL STYLE: flat 2D storybook illustrations only. Do NOT use any map scenes: every visual is
{"type": "image"} - wide illustrated scenes of places, landscapes, buildings, objects, and figures seen from
behind or as small silhouettes. Mention places and years in the narration instead of maps."""


def write_history(model, topic, kind, teaser=False, style="ebabil"):
    n = "8-10 scenes, 32-45 seconds total" if kind == "short" else "45-65 scenes, 6-8 minutes total"
    per = "5-12 words" if kind == "short" else "15-30 words"
    prompt = f"""{RULES}

Write a {'YouTube Short' if kind == 'short' else 'long YouTube video'} about: "{topic['title']}".
Facts it must stay consistent with: {json.dumps(topic['anchors'], ensure_ascii=False)}
Suggested places: {topic['places']}
Length: {n}; each narration {per}. Mix maps (where/when) and images (story moments): about 1 map per 3 scenes.
Scene 1 must be the hook and must include "headline": a 6-10 word Albanian hook with 1-3 *gold* words
(e.g. "Vendi më i madh *musliman* nuk u pushtua kurrë").
{'' if kind == 'short' else 'Long video: structure it in 4-6 chapters; the first scene of each chapter gets "chapter": "chapter title" (max 5 words, shown on screen as a numbered header, with the one key word between *stars*, e.g. "Paqja që u bë *fitore*").'}
{TEASER if teaser else 'Last scene: a short reflection or question for comments.'}
{EBABIL if style == 'ebabil' else STORY if style == 'daily' else ''}
{_keep(topic) if kind == 'short' else ''}

Allowed place keys (use ONLY these): {_places_hint()}
Allowed country names for map highlight: {COUNTRIES}

{SCENE_SCHEMA}

Return JSON:
{{"scenes": [...],
{META}}}"""
    script = _two_pass(model, prompt, kind)
    if kind == "short":
        script = fixed_lines(script, topic)
    if style in ("ebabil", "daily"):   # no maps in this style: turn any map the model still wrote into an illustration
        for sc in script.get("scenes", []):
            v = sc.get("visual", {})
            if v.get("type") == "map":
                where = ", ".join(PLACES[p][0] if p in PLACES else str(p).replace("_", " ")
                                  for p in (v.get("places") or [])) or topic["title"]
                sc["visual"] = {"type": "image", "prompt": f"wide illustrated landscape of {where}, seen from afar"}
        return script
    return _ensure_maps(script, topic, kind)


def _ensure_maps(script, topic, kind):
    """History videos must show where things happened: add maps if the AI left them out."""
    scenes = script.get("scenes", [])
    places = [p for p in topic.get("places", []) if p in PLACES]
    if not places or len(scenes) < 3:
        return script
    want = 1 if kind == "short" else max(3, len(scenes) // 8)
    have = sum(1 for sc in scenes if sc.get("visual", {}).get("type") == "map")
    slots = [i for i in range(1, len(scenes) - 1) if scenes[i].get("visual", {}).get("type") != "map"]
    step = max(1, len(slots) // max(1, want - have)) if want > have else 0
    for n, i in enumerate(slots[::step] if step else []):
        if have >= want:
            break
        chosen = places if len(places) <= 3 else places[n % len(places):][:3] or places[:3]
        scenes[i]["visual"] = {"type": "map", "places": chosen,
                               "route": chosen if len(chosen) >= 2 and n == 0 else [],
                               "zoom": "close" if len(chosen) == 1 else "region"}
        have += 1
    return script


FRESH = """PICTURES FOR THIS SHORT (this replaces the rule about "the traveler": do NOT use him): bright, fresh, feel-good
scenes in soft natural light: green meadows, date palms, clear streams, olive trees, blue sky, white flowers, a sunny
simple home, a garden, a bright mosque courtyard. People only from behind, in simple modest clothes. No dark rooms,
no lanterns, no monks, no robes with hoods. A different place in every scene."""


def write_dua(model, item, verse):
    """The daily dua Short: hook, the verse word for word (read by the system), then what it means for today."""
    prompt = f"""{RULES}

Write a very short YouTube Short about this dua from the Quran: "{item['theme']}".
The verse (Sherif Ahmeti translation, {verse['surah_name']} {verse['ayah']}) is: "{verse['albanian']}"
Exactly 5 scenes:
 1. hook, 7-12 words, a warm question or sentence for someone who needs exactly this dua now, with "headline"
    (4-7 words, 1-2 *gold* words, e.g. "Mësoje këtë *dua*"). No reproach, no doubt about the viewer's life.
 2. {{"visual": {{"type": "verse", "prompt": "bright calm nature behind the text", "setting": "..."}}, "narration": ""}} - the system reads the verse
 3. 8-13 words: what this dua asks for, in simple words, true to the verse above
 4. 8-13 words: when or how to say it today (for example after a prayer, before sleep, in your own words too)
 5. 6-11 words: ask to save it or to share it with someone who needs it
Never promise a result, never say it heals or is guaranteed, no hadith, no numbers of repetitions.
{_keep(item)}
{FRESH}
{SCENE_SCHEMA}

Return JSON:
{{"scenes": [...],
{META}}}"""
    return _two_pass(model, prompt, "short")


def write_advice(model, item):
    """The daily advice Short: only the points in topics_shorts.json, one or two scenes each."""
    prompt = f"""{RULES}

Write a YouTube Short (30-42 seconds) with practical advice: "{item['title']}".
Use EXACTLY these points, in this order, each in its own scene, counted on screen ("E para", "E dyta" ...):
{json.dumps(item['points'], ensure_ascii=False)}
Do not add other religious claims, rewards, numbers or promises (never "Allahu do t'ju japë..." or that something is
guaranteed or healed). One scene for the hook, one per point, one at the end; each narration 6-12 words, spoken warmly to one person ("ti").
Scene 1 is the hook and must include "headline": a 5-9 word Albanian hook with 1-3 *gold* words.
Last scene: one warm sentence that asks to share it with someone who needs it.
Every visual is {{"type": "image"}} (no maps).
{_keep(item)}
{FRESH}
{SCENE_SCHEMA}

Return JSON:
{{"scenes": [...],
{META}}}"""
    script = _two_pass(model, prompt, "short")
    for sc in script.get("scenes", []):
        if sc.get("visual", {}).get("type") == "map":
            sc["visual"] = {"type": "image", "prompt": "quiet mosque courtyard with trees, wide view"}
    return script


def write_reflection(model, theme, verse, kind="short"):
    prompt = f"""{RULES}

Write a {'YouTube Short (40-55 seconds)' if kind == 'short' else 'long video (5-7 minutes)'} reflection on the theme "{theme}".
The Quran verse (Sherif Ahmeti translation, {verse['surah_name']} {verse['ayah']}) is:
"{verse['albanian']}"
Structure:
 1. hook scene with "headline" (6-10 words, 1-3 *gold* words) – a real-life situation or question
 2. exactly one scene {{"visual": {{"type": "verse"}}, "narration": ""}} – the system reads the verse here
 3. {'3-5' if kind == 'short' else '25-40'} reflection scenes (images), applying the verse to daily life
 4. closing scene: gentle call to share/comment
{SCENE_SCHEMA}
(For the verse scene use {{"type": "verse", "prompt": "calm image prompt behind the verse text", "setting": "..."}}.)

Return JSON:
{{"scenes": [...],
{META}}}"""
    return _two_pass(model, prompt, kind)


def _repair(o, kind):
    """Fix small gaps instead of failing (free models often skip a field)."""
    if not isinstance(o, dict):
        return o
    title = (o.get("title") or "").strip()
    scenes = []
    for sc in o.get("scenes") or []:
        if not isinstance(sc, dict):
            continue
        v = sc.get("visual") if isinstance(sc.get("visual"), dict) else {}
        if v.get("type") == "map":
            v["places"] = [p for p in v.get("places", []) if p in PLACES]
            v["route"] = [p for p in v.get("route", []) if p in PLACES]
            if not v["places"] and not v["route"]:   # map without known places → a scene image
                v = {"type": "image", "prompt": "historic Islamic city skyline, wide view",
                     "setting": "old stone city at dawn"}
        if v.get("type") not in ("map", "image", "verse"):
            v = {"type": "image", "prompt": v.get("prompt") or "calm landscape, wide view",
                 "setting": v.get("setting", "")}
        sc["visual"] = v
        if v["type"] != "verse" and not (sc.get("narration") or "").strip():
            continue
        if sc.get("highlight") and sc["highlight"].lower() not in (sc.get("narration") or "").lower():
            sc["highlight"] = ""
        scenes.append(sc)
    o["scenes"] = scenes
    if scenes and not scenes[0].get("headline"):
        scenes[0]["headline"] = title or scenes[0].get("narration", "")[:60]
    o["title"] = title or (scenes[0].get("narration", "")[:60] if scenes else "Imani")
    o.setdefault("description", o["title"])
    o["description"] = o["description"] or o["title"]
    o["thumbnail_text"] = o.get("thumbnail_text") or o["title"]
    o["tags"] = o.get("tags") or []
    o["hashtags"] = o.get("hashtags") or []
    return o


def _validate(o, kind):
    errs = []
    sc = o.get("scenes", [])
    lo, hi = (5, 18) if kind == "short" else (20, 90)
    if not lo <= len(sc) <= hi:
        errs.append(f"need {lo}-{hi} scenes, got {len(sc)}")
    return errs + _check({k: o.get(k) for k in ("scenes", "title", "description")})


def _two_pass(model, prompt, kind):
    last = None
    for _ in range(4):
        try:
            draft = _repair(_call_llm(model, prompt), kind)
        except (ValueError, json.JSONDecodeError) as e:   # broken JSON from the model → ask again
            last = f"invalid JSON: {e}"
            print(f"[story] draft unusable ({last}), retrying")
            continue
        problems = _validate(draft, kind)
        if problems:
            last = problems
            prompt += f"\n\nYour previous answer was rejected: {problems}. Fix these."
            continue
        try:
            review = _call_llm(model, f"""{RULES}

You are the fact-checker and editor. Review this script JSON:
{json.dumps(draft, ensure_ascii=False)}

Fix, in place: (1) any historical claim that is wrong or disputed (remove it or make it accurate),
(2) any hadith, quote or invented source (remove), (3) any image prompt that could show a prophet,
companion, angel, God, or a visible face (rewrite as place/object/distant silhouette),
(4) Albanian grammar and spelling, (5) highlight words must appear exactly in their narration.
Keep the same structure and length. Return the corrected JSON only.""")
            review = _repair(review, kind)
        except Exception as e:   # review failed → keep the approved draft
            print(f"[story] review pass skipped ({e}); using the checked draft")
            return draft
        if not _validate(review, kind):
            return review
        return draft
    raise RuntimeError(f"Script failed validation: {last}")
