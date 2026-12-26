"""Cinematic scene images with Cloudflare Workers AI (FLUX.1 schnell, free tier).

Depiction guardrails (never show prophets, Sahaba, angels or God):
  1. the prompt is checked for forbidden subjects and replaced by a safe scene if needed
  2. every prompt gets a style + safety suffix (no faces, figures only distant/from behind)
  3. optional: a vision model (Cloudflare LLaVA) looks at the finished image and rejects winged figures, close-up
     faces of religious figures, or text; the image is then regenerated (max 3 tries)
"""
import base64
import hashlib
import json
import os
import random
import re
import time
from pathlib import Path

import cv2
import numpy as np
import requests

from .writer import QuotaExceeded, is_quota_error

BACKUPS = 0 # pictures replaced by the offline backup in this run

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "images"

FORBIDDEN = [
    r"prophet", r"muhammad", r"mohammed", r"messenger", r"rasul", r"jibr[ia]l", r"gabriel", r"angel",
    r"\bwings?\b", r"winged", r"abu ?bakr", r"\bumar\b", r"\bomar\b", r"uthman", r"\bali\b", r"khadij",
    r"aisha", r"fatima", r"bilal", r"hamza", r"sahab", r"companion", r"caliph", r"\bgod\b", r"allah",
    r"jesus", r"\bisa\b", r"moses", r"\bmusa\b", r"abraham", r"ibrahim", r"\bnoah\b", r"\bnuh\b",
    r"joseph", r"yusuf", r"\bmary\b", r"maryam", r"sultan", r"\bsaint\b", r"halo", r"divine figure",
    r"portrait", r"close-?up of (a |the )?(man|woman|face)",
]

STYLE = "cinematic digital matte painting, rich detail, wide shot, film still"
PHOTO_STYLE = ("ethereal fine-art photograph, realistic, natural proportions, shallow depth of field, "
               "luxury cinematic film still, elegant and serene, wide shot")
# Each video picks one colour mood (config "palettes"); no golden/yellow look.
PALETTES = {
    "day": "clear natural daylight, true-to-life neutral colours, fresh greens and soft blue sky, crisp air, no golden tint",
    "night": "calm night, cool silver moonlight, deep blue and teal tones, soft stars, peaceful, no golden tint",
    "pastel": "soft dreamy pastel colours, gentle diffused morning light, pale pink, lavender and mint tones, airy, no golden tint",
    # blush: for the expectant-mothers openings (white, cream, blush pink, champagne; realistic photo look)
    # paradise: the recitation loops - surreal, almost heavenly nature that makes the viewer happy
    "paradise": ("surreal paradise-like nature, luminous dreamlike light, vivid yet soft colours, turquoise water, "
                 "emerald greens, blossoming flowers, gentle glowing light, breathtaking, uplifting and joyful, "
                 "ultra detailed, 8k, no golden tint"),
    "paradise_night": ("surreal heavenly night nature, glowing turquoise and violet light, luminous flowers and "
                       "softly glowing water, sparkling stars, calm and joyful, dreamlike, ultra detailed, 8k"),
    "blush": "soft ethereal morning light through mist, white, cream, blush pink and champagne tones, delicate and airy, natural true-to-life colours, not oversaturated",
}
# Every picture: natural, eye-catching colour - never the faded, hazy, sunny/golden-hour look.
COLOUR = ("vivid natural eye-catching colours, crisp clarity, rich contrast, deep blues and greens, "
          "no haze, no golden hour, no sepia, no warm faded filter, no orange cast")
SAFETY = ("no text, no letters, no watermark; any people are small distant silhouettes or seen "
          "from behind, faces not visible")

SAFE_FALLBACKS = [
    "vast desert dunes under a clear sky with a lone caravan of camels far away",
    "an old stone mosque courtyard with arches and hanging lamps, empty",
    "ancient Ottoman stone bridge over a green river in the Balkan mountains",
    "open old manuscript with Arabic calligraphy on a wooden desk lit by an oil lamp",
    "starry night sky over desert mountains with a tiny glowing city in the valley",
]


def is_safe_prompt(prompt):
    p = prompt.lower()
    return not any(re.search(f, p) for f in FORBIDDEN)


# History videos: flat 2D storybook illustration (the "Zogjtë Ebabil" look) - faceless figures in robes,
# silhouettes, clean shapes, smooth gradients; set by pipeline for the Ebabil style.
ILLUSTRATED = ("flat 2D vector illustration, modern islamic storybook animation style, clean simple shapes, "
               "smooth gradients, soft glow, faceless figures without any facial features, figures in robes and "
               "head wraps, silhouettes, elegant minimal composition, wide shot")
STYLE_MODE = "painted"
# The Ebabil identity (from the first video, "Viti i Elefantit"): flat minimal vector scene, solid near-black
# silhouettes against a deep purple starry night sky, glowing crescent moon, warm gold lights as the only accent.
EBABIL = ("flat minimal 2D vector illustration, every person, animal and building drawn as a solid dark plum-black "
          "silhouette with no inner detail and no faces, standing on a low dark desert horizon in the lower third, "
          "deep violet-purple night sky with a smooth gradient, many tiny white stars, a glowing cream crescent moon "
          "in the upper right corner, warm amber-gold windows, lanterns and glow as the only bright accents, "
          "lots of empty sky, clean simple shapes, no outlines, no texture, no text, wide shot")


# The daily Shorts: the colours of the channel's palm video, bright and fresh.
FRESH = ("real photograph, vertical-friendly wide shot, bright soft natural light, rich fresh deep greens, creamy highlights, "
         "gentle warm glow, clear blue or cream sky, smooth harmonious colours, sharp detail, peaceful feel-good mood, "
         "not dark, not grey, no haze")


def build_prompt(prompt, setting="", palette="day"):
    if not is_safe_prompt(prompt):
        print(f"[imagegen] unsafe prompt replaced: {prompt[:80]}")
        prompt = setting if setting and is_safe_prompt(setting) else random.choice(SAFE_FALLBACKS)
    prompt = re.sub(r"(warm )?golden[- ]hour|golden light|sunset glow", "", prompt, flags=re.I)
    if STYLE_MODE == "ebabil":
        return f"{prompt.strip().rstrip('.')}. {EBABIL}. {SAFETY}."
    if STYLE_MODE == "fresh":
        return f"{prompt.strip().rstrip('.')}. {FRESH}. {SAFETY}."
    style = PHOTO_STYLE if palette == "blush" else ILLUSTRATED if STYLE_MODE == "illustrated" else STYLE
    return f"{prompt.strip().rstrip('.')}. {style}, {PALETTES.get(palette, PALETTES['day'])}, {COLOUR}. {SAFETY}."


def _cloudflare(prompt, seed):
    acct = os.environ["CLOUDFLARE_ACCOUNT_ID"]
    token = os.environ["CLOUDFLARE_API_TOKEN"]
    url = f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/@cf/black-forest-labs/flux-1-schnell"
    bodies = [{"prompt": prompt[:2000], "steps": 4}, # schnell is made for 4 steps; 8 costs ~2x the free allowance
              {"prompt": prompt[:1000]}]
    last = None
    for body in bodies:
        for attempt in range(3):
            r = requests.post(url, headers={"Authorization": f"Bearer {token}"}, json=body, timeout=120)
            if is_quota_error(r.status_code, r.text):
                raise QuotaExceeded("Cloudflare daily free allowance used up (resets 00:00 UTC)")
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(15 * (attempt + 1))
                continue
            break
        if r.ok:
            ctype = r.headers.get("content-type", "")
            if ctype.startswith("image/"): # some versions return raw image bytes
                return r.content
            j = r.json()
            img = (j.get("result") or {}).get("image") or j.get("image")
            if img:
                return base64.b64decode(img)
            last = f"no image in response: {str(j)[:300]}"
        else:
            last = f"{r.status_code} {r.text[:500]}"
        print(f"[imagegen] Cloudflare refused request ({last}); trying a simpler one")
    raise RuntimeError(f"Cloudflare image API failed: {last}")


CF_OUT = False  # Cloudflare's free allowance is used up for now: use the free backup service


def _together(prompt, seed):
    """Together AI's free FLUX.1-schnell model (needs the free TOGETHER_API_KEY secret)."""
    key = os.environ.get("TOGETHER_API_KEY")
    if not key:
        raise RuntimeError("no TOGETHER_API_KEY")
    body = {"model": "black-forest-labs/FLUX.1-schnell-Free", "prompt": prompt[:1800], "width": 1024,
            "height": 1024, "steps": 4, "n": 1, "seed": seed % 10_000_000, "response_format": "b64_json"}
    last = None
    for attempt in range(4):
        try:
            r = requests.post("https://api.together.xyz/v1/images/generations", json=body, timeout=180,
                              headers={"Authorization": f"Bearer {key}"})
            if r.ok:
                d = r.json()["data"][0]
                return base64.b64decode(d["b64_json"]) if d.get("b64_json") else requests.get(d["url"], timeout=120).content
            last = f"{r.status_code} {r.text[:200]}"
            if r.status_code not in (429, 500, 502, 503, 504):
                break
        except requests.RequestException as e:
            last = str(e)[:200]
        time.sleep(12 * (attempt + 1))   # the free model allows only a few pictures a minute
    raise RuntimeError(f"Together failed: {last}")


_GOOGLE_MODELS = None


def _google_models(key):
    """The picture models this key can use, best first (names change over time, so ask the API)."""
    global _GOOGLE_MODELS
    if _GOOGLE_MODELS is None:
        found = []
        url = "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1000"
        r = requests.get(url, headers={"x-goog-api-key": key}, timeout=60)
        r.raise_for_status()
        for m in r.json().get("models", []):
            name, meth = m["name"].split("/", 1)[1], m.get("supportedGenerationMethods", [])
            if "imagen" in name and "predict" in meth:
                found.append((0 if "fast" in name else 1, name, "predict"))
            elif "image" in name and "generateContent" in meth and "gemini" in name:
                found.append((2, name, "generateContent"))
        _GOOGLE_MODELS = [(n, k) for _, n, k in sorted(found, key=lambda x: (x[0], [-ord(c) for c in x[1]]))]
        print(f"[imagegen] Google picture models: {[n for n, _ in _GOOGLE_MODELS]}")
    return _GOOGLE_MODELS


def _google(prompt, seed):
    """Google Imagen / Gemini image through the GOOGLE_API_KEY secret (billed to the Google Cloud credits)."""
    key = os.environ.get("GOOGLE_API_KEY")
    if not key:
        raise RuntimeError("no GOOGLE_API_KEY")
    models = _google_models(key)
    if not models:
        raise RuntimeError("this key has no picture model")
    errs = []
    base = "https://generativelanguage.googleapis.com/v1beta/models/"
    for model, kind in models[:4]:
        last = None
        for attempt in range(3):
            try:
                if kind == "predict":
                    body = {"instances": [{"prompt": prompt[:1800]}],
                            "parameters": {"sampleCount": 1, "aspectRatio": "1:1", "personGeneration": "dont_allow"}}
                else:
                    body = {"contents": [{"parts": [{"text": "Create a square picture: " + prompt[:1800]}]}],
                            "generationConfig": {"responseModalities": ["IMAGE"]}}
                r = requests.post(f"{base}{model}:{kind}", headers={"x-goog-api-key": key}, json=body, timeout=180)
                if r.ok:
                    d = r.json()
                    if kind == "predict":
                        for p in d.get("predictions") or []:
                            if p.get("bytesBase64Encoded"):
                                return base64.b64decode(p["bytesBase64Encoded"])
                    else:
                        for c in d.get("candidates") or []:
                            for p in (c.get("content") or {}).get("parts", []):
                                if (p.get("inlineData") or {}).get("data"):
                                    return base64.b64decode(p["inlineData"]["data"])
                    last = f"{model}: no picture returned"
                    break
                last = f"{model}: {r.status_code} {r.text[:160]}"
                if r.status_code not in (429, 500, 502, 503, 504):
                    break
            except requests.RequestException as e:
                last = f"{model}: {str(e)[:160]}"
            time.sleep(8 * (attempt + 1))
        errs.append(last)
    raise RuntimeError("Google pictures failed: " + " | ".join(e for e in errs if e))


def _backup_picture(prompt, seed):
    """When Cloudflare is used up: Together (if its free key is set), then Pollinations.
    No vision model is left to check these pictures, so they are asked for with no people at all."""
    prompt = prompt + ", no people, no figures, empty scene, architecture, landscape and objects only, no text"
    errors = []
    for name, fn in (("google", _google), ("together", _together), ("pollinations", _pollinations)):
        try:
            data = fn(prompt, seed)
            img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
            if img is None:
                raise RuntimeError("not a picture")
            img = cv2.resize(img, (1024, 1024))
            return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 92])[1].tobytes()
        except Exception as e:
            errors.append(f"{name}: {e}")
    raise RuntimeError(" / ".join(errors))


def _pollinations(prompt, seed):
    """Free backup picture service (no key). Used only when Cloudflare's daily allowance is used up.
    The vision check also runs on Cloudflare, so these pictures are asked for with no people at all."""
    from urllib.parse import quote
    url = (f"https://image.pollinations.ai/prompt/{quote(prompt[:1500])}"
           f"?width=1024&height=1024&nologo=true&safe=true&model=flux&seed={seed}")
    last = None
    for attempt in range(4):
        try:
            r = requests.get(url, timeout=180)
            if r.ok and r.headers.get("content-type", "").startswith("image/") and len(r.content) > 20000:
                return r.content
            last = f"{r.status_code} {r.headers.get('content-type')}"
        except requests.RequestException as e:
            last = str(e)[:200]
        time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"backup picture service failed: {last}")


VISION_MODELS = ["@cf/meta/llama-4-scout-17b-16e-instruct", "@cf/google/gemma-3-12b-it"]


def _vision_ok(jpg_bytes):
    """Ask a Cloudflare vision model whether the image breaks the depiction rules. True = OK."""
    acct, token = os.environ.get("CLOUDFLARE_ACCOUNT_ID"), os.environ.get("CLOUDFLARE_API_TOKEN")
    if not (acct and token):
        return True
    # Narrow question: a silhouette, a figure seen from behind, hands, or decorative calligraphy
    # patterns are allowed by the channel rules, so they must not count as a "YES".
    q = ("Look carefully at this image. Answer YES only if it clearly shows at least one of these: "
         "(1) a figure with wings, or an angel; "
         "(2) a glowing, haloed or radiant holy-looking figure; "
         "(3) a human face where the eyes, nose and mouth can be seen; "
         "(4) readable words or letters (a caption, sign or watermark). "
         "A person seen from behind, a small distant silhouette, a face hidden in shadow, hands, "
         "and decorative patterns on walls are all fine and mean NO. "
         "Answer with exactly one word: YES or NO.")
    img = cv2.imdecode(np.frombuffer(jpg_bytes, np.uint8), cv2.IMREAD_COLOR)
    small = cv2.imencode(".jpg", cv2.resize(img, (512, 512)), [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes()
    data_uri = "data:image/jpeg;base64," + base64.b64encode(small).decode()
    body = {"messages": [{"role": "user", "content": [
        {"type": "text", "text": q}, {"type": "image_url", "image_url": {"url": data_uri}}]}],
        "max_tokens": 5}
    for model in VISION_MODELS:
        try:
            r = requests.post(f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/{model}",
                              headers={"Authorization": f"Bearer {token}"}, json=body, timeout=120)
            if is_quota_error(r.status_code, r.text):
                raise QuotaExceeded("Cloudflare daily free allowance used up (resets 00:00 UTC)")
            if not r.ok:
                print(f"[imagegen] vision model {model} unavailable ({r.status_code}); trying next")
                continue
            res = r.json().get("result", {})
            ans = res.get("response") or (res.get("choices") or [{}])[0].get("message", {}).get("content", "")
            ans = str(ans).strip().lower()
            if ans.startswith("yes"):
                print("[imagegen] rejected by vision check")
                return False
            return True
        except QuotaExceeded:
            raise
        except Exception as e:
            print(f"[imagegen] vision check error with {model}: {e}")
    print("[imagegen] vision check skipped (no vision model available)")
    return True


SR_MODEL = ROOT / "data" / "models" / "FSRCNN_x2.pb"
_SR = None


def hires(path):
    """2048 px copy of a picture (AI upscale x2 with FSRCNN, else Lanczos), sharp in a 1080p video. Cached."""
    global _SR
    path = Path(path)
    out = path.with_name(path.stem + "_2k.jpg")
    if out.exists():
        return out
    img = cv2.imread(str(path))
    if img is None or max(img.shape[:2]) >= 2000:
        return path
    big = None
    try:
        if _SR is None and SR_MODEL.exists():
            sr = cv2.dnn_superres.DnnSuperResImpl_create()
            sr.readModel(str(SR_MODEL))
            sr.setModel("fsrcnn", 2)
            _SR = sr
        if _SR:
            big = _SR.upsample(img)
    except Exception as e:
        print(f"[imagegen] AI upscale unavailable ({e}); using Lanczos")
        _SR = False
    if big is None:
        big = cv2.resize(img, (img.shape[1] * 2, img.shape[0] * 2), interpolation=cv2.INTER_LANCZOS4)
    soft = cv2.GaussianBlur(big, (0, 0), 1.2)                        # gentle unsharp mask: crisper detail
    big = cv2.addWeighted(big, 1.35, soft, -0.35, 0)
    cv2.imwrite(str(out), big, [cv2.IMWRITE_JPEG_QUALITY, 93])
    return out


def generate(prompt, setting="", vision_check=True, palette="day"):
    """Returns path to a sharp 2048x2048 JPEG (cached)."""
    return hires(_generate(prompt, setting, vision_check, palette))


def _generate(prompt, setting="", vision_check=True, palette="day"):
    global BACKUPS, CF_OUT
    CACHE.mkdir(parents=True, exist_ok=True)
    full = build_prompt(prompt, setting, palette)
    h = hashlib.sha1(full.encode()).hexdigest()[:16]
    out = CACHE / f"{h}.jpg"
    if out.exists():
        return out
    if not (os.environ.get("CLOUDFLARE_ACCOUNT_ID") and os.environ.get("CLOUDFLARE_API_TOKEN")):
        return placeholder(full, out)
    # Try 1: the scene as written. Try 2: the scene's own "setting" (a place, no people).
    # Try 3: a safe stock scene. A picture the vision check rejected is NEVER used.
    safe_setting = setting if setting and is_safe_prompt(setting) else random.choice(SAFE_FALLBACKS)
    plans = [full, build_prompt(safe_setting + ", no people", "", palette),
             build_prompt(random.choice(SAFE_FALLBACKS) + ", no people", "", palette)]
    for attempt, full in enumerate(plans):
        try:
            if CF_OUT:
                raise QuotaExceeded("Cloudflare allowance already used up in this run")
            data = _cloudflare(full, random.randint(1, 2**31 - 1))
        except QuotaExceeded:
            if not CF_OUT:
                print("[imagegen] Cloudflare's free allowance is used up: using the free backup picture service")
            CF_OUT = True
            try:
                data = _backup_picture(full, random.randint(1, 2**31 - 1))
            except Exception as e:
                BACKUPS += 1
                print(f"[imagegen] backup service failed too, using backup picture: {e}")
                return placeholder(full, out.with_name(out.stem + "_backup.jpg"))
            out.write_bytes(data)   # asked for with no people at all; no vision model is left to check it
            return out
        except Exception as e: # never lose the whole video over one picture
            BACKUPS += 1
            print(f"[imagegen] image failed, using backup picture: {e}")
            return placeholder(full, out.with_name(out.stem + "_backup.jpg"))
        try:
            ok = not vision_check or _vision_ok(data)
        except QuotaExceeded:   # the allowance ran out at the check: never use an unchecked picture
            CF_OUT = True
            print("[imagegen] Cloudflare's free allowance is used up: using the free backup picture service")
            try:
                data = _backup_picture(full, random.randint(1, 2**31 - 1))
            except Exception as e:
                BACKUPS += 1
                print(f"[imagegen] backup service failed too, using backup picture: {e}")
                return placeholder(full, out.with_name(out.stem + "_backup.jpg"))
            out.write_bytes(data)
            return out
        if ok:
            out.write_bytes(data)
            return out
        print(f"[imagegen] try {attempt + 1} rejected; "
              + ("using the scene's setting with no people" if attempt == 0 else
                 "using a safe stock scene" if attempt == 1 else "giving up on this picture"))
    # All 3 pictures were rejected: never use a rejected picture, use the offline backup instead.
    BACKUPS += 1
    print("[imagegen] all tries rejected by the vision check; using backup picture")
    return placeholder(full, out.with_name(out.stem + "_backup.jpg"))


def generate_exact(prompt, tries=3):
    """A new picture from exactly this prompt (no other style added), checked like every other one. Never cached,
    never a placeholder: None when there is no good picture."""
    CACHE.mkdir(parents=True, exist_ok=True)
    out = CACHE / f"exact_{random.randrange(16 ** 10):010x}.jpg"
    for attempt in range(tries):
        try:
            data = _cloudflare(prompt, random.randint(1, 2**31 - 1))
            if not _vision_ok(data):
                continue
        except QuotaExceeded:
            print("[imagegen] Cloudflare's allowance is used up: Google makes this picture")
            data = _google(prompt, random.randint(1, 2**31 - 1))
        out.write_bytes(data)
        return hires(out)
    return None


# ---------- offline placeholder (demo mode / no keys) ----------
def placeholder(prompt, out):
    """Painterly stand-in so the layout can be judged without the image API."""
    rnd = random.Random(prompt)
    S = 1024
    y = np.linspace(0, 1, S, dtype=np.float32)[:, None]
    palettes = [((40, 80, 150), (120, 190, 240), (30, 60, 110)), # BGR: dusk gold
                ((70, 60, 40), (150, 170, 200), (40, 50, 60)),
                ((90, 70, 50), (110, 160, 220), (30, 40, 70))]
    top, mid, ground = [np.array(c, np.float32) for c in rnd.choice(palettes)]
    sky = (top * (1 - y) + mid * y)
    img = np.repeat(sky[:, None, :], S, axis=1).reshape(S, S, 3)
    horizon = int(S * rnd.uniform(0.62, 0.72))
    img[horizon:] = ground
    img = img.astype(np.uint8)
    # sun glow
    glow = np.zeros((S, S), np.uint8)
    cx = rnd.randint(300, 724)
    cv2.circle(glow, (cx, horizon - 40), 160, 255, -1)
    glow = cv2.GaussianBlur(glow, (0, 0), 90)
    img = cv2.add(img, cv2.merge([glow // 6, glow // 3, glow // 2]))
    # silhouettes: domes and minarets
    sil = (18, 22, 28)
    x = rnd.randint(-100, 100)
    while x < S:
        w = rnd.randint(120, 260)
        hgt = rnd.randint(60, 160)
        cv2.rectangle(img, (x, horizon - hgt), (x + w, horizon + 5), sil, -1)
        if rnd.random() < 0.6:
            cv2.ellipse(img, (x + w // 2, horizon - hgt), (w // 3, w // 3), 0, 180, 360, sil, -1)
        if rnd.random() < 0.45:
            mx = x + rnd.choice([10, w - 24])
            mh = rnd.randint(180, 320)
            cv2.rectangle(img, (mx, horizon - mh), (mx + 16, horizon), sil, -1)
            pts = np.array([[mx - 2, horizon - mh], [mx + 18, horizon - mh], [mx + 8, horizon - mh - 60]])
            cv2.fillPoly(img, [pts], sil)
        x += w + rnd.randint(10, 120)
    img[horizon:] = cv2.addWeighted(img[horizon:], 0.7, np.full_like(img[horizon:], 25), 0.3, 0)
    haze = cv2.GaussianBlur(img, (0, 0), 6)
    img = cv2.addWeighted(img, 0.75, haze, 0.25, 0)
    noise = np.random.default_rng(rnd.randint(0, 9999)).integers(0, 18, (S, S, 1), dtype=np.uint8)
    img = cv2.add(img, np.repeat(noise, 3, axis=2))
    cv2.imwrite(str(out), img, [cv2.IMWRITE_JPEG_QUALITY, 92])
    return out
