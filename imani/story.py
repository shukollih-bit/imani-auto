"""Scene-by-scene scripts for the two formats:
  * history  – Islamic history story (maps + cinematic scenes)
  * reflection – one Quran verse (verbatim from the API) + reflection, cinematic scenes

Two AI passes: write, then review (facts, invented quotes, depiction rules, Albanian).
"""
import json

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
- NEVER depict any prophet, companion (sahaba), angel, God, or a "holy light figure". Do not name them.
- No text in images. Historically plausible (7th-19th century), no modern objects unless the story is modern.

OUTPUT: valid JSON only."""

SCENE_SCHEMA = """Each scene:
{"narration": "1-2 short sentences in Albanian",
 "highlight": "1-3 consecutive words copied exactly from the narration (the key words)",
 "visual": {"type": "image", "prompt": "...", "setting": "short safe fallback scene", "motion": "in|out|left|right"}
        or {"type": "map", "places": [place keys], "route": [place keys in travel order, optional],
            "highlight": [country names, optional], "zoom": "close|region|wide", "year": "622 (optional)"}
}"""

META = """ "title": "SEO title, 45-60 chars, main search phrase first",
 "seo_keyword": "main Albanian search phrase",
 "description": "2-4 sentences, first one contains the keyword",
 "tags": ["12-15 Albanian search phrases"],
 "hashtags": ["3 words without #"],
 "thumbnail_text": "3-6 words; mark 1-2 key words with *stars*",
 "slug": "short-ascii-slug\""""


def _places_hint():
    return ", ".join(PLACES)


def write_history(model, topic, kind):
    n = "9-12 scenes, 45-58 seconds total" if kind == "short" else "45-65 scenes, 6-8 minutes total"
    per = "8-16 words" if kind == "short" else "15-30 words"
    prompt = f"""{RULES}

Write a {'YouTube Short' if kind == 'short' else 'long YouTube video'} about: "{topic['title']}".
Facts it must stay consistent with: {json.dumps(topic['anchors'], ensure_ascii=False)}
Suggested places: {topic['places']}
Length: {n}; each narration {per}. Mix maps (where/when) and images (story moments): about 1 map per 3 scenes.
Scene 1 must be the hook and must include "headline": a 6-10 word Albanian hook with 1-3 *gold* words
(e.g. "Vendi më i madh *musliman* nuk u pushtua kurrë").
{'' if kind == 'short' else 'Long video: structure it in 4-6 chapters; the first scene of each chapter gets "chapter": "chapter title".'}
Last scene: a short reflection or question for comments.

Allowed place keys (use ONLY these): {_places_hint()}
Allowed country names for map highlight: {COUNTRIES}

{SCENE_SCHEMA}

Return JSON:
{{"scenes": [...],
{META}}}"""
    return _two_pass(model, prompt, kind)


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


def _validate(o, kind):
    errs = []
    sc = o.get("scenes", [])
    lo, hi = (6, 16) if kind == "short" else (25, 90)
    if not lo <= len(sc) <= hi:
        errs.append(f"need {lo}-{hi} scenes, got {len(sc)}")
    for k in ("title", "description", "tags", "thumbnail_text"):
        if not o.get(k):
            errs.append(f"missing {k}")
    if sc and not sc[0].get("headline"):
        errs.append("scene 1 needs a headline")
    for i, s in enumerate(sc):
        v = s.get("visual", {})
        if v.get("type") == "map":
            bad = [p for p in v.get("places", []) + v.get("route", []) if p not in PLACES]
            if bad:
                errs.append(f"scene {i+1}: unknown place keys {bad}")
        if v.get("type") != "verse" and not s.get("narration"):
            errs.append(f"scene {i+1}: empty narration")
    return errs + _check({k: o.get(k) for k in ("scenes", "title", "description")})


def _two_pass(model, prompt, kind):
    last = None
    for _ in range(3):
        draft = _call_llm(model, prompt)
        problems = _validate(draft, kind)
        if problems:
            last = problems
            prompt += f"\n\nYour previous answer was rejected: {problems}. Fix these."
            continue
        review = _call_llm(model, f"""{RULES}

You are the fact-checker and editor. Review this script JSON:
{json.dumps(draft, ensure_ascii=False)}

Fix, in place: (1) any historical claim that is wrong or disputed (remove it or make it accurate),
(2) any hadith, quote or invented source (remove), (3) any image prompt that could show a prophet,
companion, angel, God, or a visible face (rewrite as place/object/distant silhouette),
(4) Albanian grammar and spelling, (5) highlight words must appear exactly in their narration.
Keep the same structure and length. Return the corrected JSON only.""")
        if not _validate(review, kind):
            return review
        return draft
    raise RuntimeError(f"Script failed validation: {last}")
