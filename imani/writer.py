"""Write Albanian scripts + YouTube metadata with Gemini (free tier) or Claude.

Safety design for religious content:
  * Quran text is NEVER written by the model. It receives the verbatim
    Sherif Ahmeti translation and only writes the hook / reflection / outro.
  * The model is told not to quote hadiths or name scholars (no verified
    source is wired in), and the output is checked for that before use.
"""
import json
import os
import re
import time
import uuid

import requests

API_URL = "https://api.anthropic.com/v1/messages"

SYSTEM = """Ti je shkrimtar për kanalin shqip në YouTube "Imani: Dialogje Islame".
Audienca: muslimanë shqiptarë në Kosovë, Shqipëri, Maqedoni të Veriut, Mal të Zi dhe diasporë.
Stili: i ngrohtë, i thjeshtë, frymëzues, me respekt, gjuhë standarde shqipe, fjali të shkurtra që lexohen mirë me zë.

RREGULLA TË DETYRUESHME:
1. MOS shkruaj, mos parafrazo dhe mos citoni ajete të Kuranit. Ajetet futen automatikisht nga sistemi. Ti vetëm reflekton mbi kuptimin e tyre.
2. MOS citoni hadithe, mos thuaj "Pejgamberi a.s. ka thënë", mos përmend libra hadithi apo dijetarë me emër. Mos shpik asnjë burim.
3. Mos jep fetva apo vendime fikhu. Mos fol për politikë, sekte apo grupe të tjera.
4. Shkruaj vetëm në shqip. Numrat shkruaji me fjalë.
5. Përgjigju VETËM me JSON të vlefshëm, pa tekst tjetër.
RREGULLA SEO PËR YOUTUBE:
- "seo_keyword": fraza kryesore që njerëzit kërkojnë në YouTube në shqip (p.sh. "durimi në islam", "ajete për prindërit").
- "title": fillo me fjalën kyçe, pastaj një pjesë emocionale/kurioziteti; 45-60 karaktere; pa SHKRONJA TË MËDHA të tëra; pa premtime të rreme.
- "description": fjalia e parë përmban fjalën kyçe dhe tërheq leximin (shfaqet në kërkim).
- "tags": 10-15 fraza që njerëzit kërkojnë: të gjera (islam, kurani shqip) dhe specifike për temën.
- "hashtags": 3 fjalë pa #, të lidhura me temën (p.sh. "durimi", "sabri", "namazi").
- "thumbnail_text": 2-4 fjalë të forta për thumbnail (p.sh. "MOS U DËSHPËRO", "ALLAHU ËSHTË ME TY")."""

FORBIDDEN = [
    r"\bhadith", r"\bhadis", r"ka thënë", r"thotë pejgamber", r"transmeton", r"buhari",
    r"tirmidhi", r"ebu davud", r"nesai", r"ibn maxhe", r"\bshejh", r"sahih",
]


def _call_claude(model: str, user_prompt: str, max_tokens=4000) -> str:
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set")
    body = {
        "model": model,
        "max_tokens": max_tokens,
        "system": SYSTEM,
        "messages": [{"role": "user", "content": user_prompt}],
    }
    headers = {"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
    for attempt in range(4):
        r = requests.post(API_URL, headers=headers, json=body, timeout=180)
        if r.status_code in (429, 500, 502, 503, 529):
            time.sleep(10 * (attempt + 1))
            continue
        r.raise_for_status()
        return "".join(b.get("text", "") for b in r.json()["content"] if b.get("type") == "text")
    raise RuntimeError("Claude API kept failing")


def _call_gemini(model: str, user_prompt: str) -> str:
    """Google Gemini API, free tier (key from aistudio.google.com)."""
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY is not set")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {
        "system_instruction": {"parts": [{"text": SYSTEM}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.8},
    }
    for attempt in range(5):
        r = requests.post(url, headers={"x-goog-api-key": key}, json=body, timeout=180)
        if r.status_code in (429, 500, 502, 503): # free tier is ~5-15 requests/minute
            print(f"[gemini] {r.status_code}, retrying: {r.text[:300]}")
            time.sleep(30 * (attempt + 1))
            continue
        if not r.ok: # show Google's reason (never the key)
            raise RuntimeError(f"Gemini API error {r.status_code} for model '{model}': {r.text[:1500]}")
        cand = r.json()["candidates"][0]
        return "".join(p.get("text", "") for p in cand["content"]["parts"])
    raise RuntimeError("Gemini API kept failing")


CF_TEXT_FALLBACKS = ["@cf/meta/llama-3.3-70b-instruct-fp8-fast"]


class QuotaExceeded(RuntimeError):
    """Cloudflare's free daily allowance (10,000 neurons) is used up; it resets at 00:00 UTC."""


def is_quota_error(status, text):
    return status == 429 and ("4006" in text or "daily free allocation" in text)


# Free text models, tried in this order after the configured one.
# github: = GitHub Models, free with the workflow's own GITHUB_TOKEN (no key needed).
# speko: = Speko's /v1/complete (paid from the Speko balance, a few cents a script): the last resort,
# so a video is still made when the free models fail or are used up for the day.
# Speko comes before Cloudflare so Cloudflare's free daily allowance is kept for the pictures.
TEXT_CHAIN = ["github:openai/gpt-4.1", "github:openai/gpt-4o-mini", "speko:auto",
              "cloudflare:@cf/meta/llama-3.3-70b-instruct-fp8-fast"]


def _call_speko(model: str, user_prompt: str) -> str:
    key = os.environ.get("SPEKO_API_KEY")
    if not key:
        raise RuntimeError("SPEKO_API_KEY is not set")
    body = {"messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user_prompt}],
            "intent": {"language": "sq", "optimizeFor": "accuracy"}, "maxTokens": 12000, "temperature": 0.7}
    if model and model != "auto":
        body["constraints"] = {"allowedProviders": {"llm": [model]}}
    last = None
    for attempt in range(3):
        try:
            r = requests.post(os.environ.get("SPEKO_COMPLETE_URL", "https://api.speko.dev/v1/complete"), json=body,
                              timeout=300, headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                                                    "Idempotency-Key": str(uuid.uuid4())})
            if r.ok:
                r.encoding = "utf-8"   # the stream has no charset: without this ë/ç arrive broken (Ã«)
                if "event-stream" in r.headers.get("content-type", ""):   # streamed answer: join the deltas
                    data, out = {}, []
                    for block in r.text.split("\n\n"):
                        ev = re.search(r"^event: *(\S+)", block, re.M)
                        dl = re.search(r"^data: *(.*)$", block, re.M)
                        if not dl:
                            continue
                        try:
                            d = json.loads(dl.group(1))
                        except ValueError:
                            continue
                        kind = ev.group(1) if ev else ""
                        if kind == "meta":
                            data.update(d)
                        elif kind == "delta" and isinstance(d, dict):
                            out.append(d.get("text", ""))
                        elif kind == "error":
                            raise RuntimeError(f"Speko LLM stream error: {d}")
                    data["text"] = "".join(out)
                    if not data["text"].strip():
                        raise RuntimeError(f"Speko LLM: empty stream {r.text[:300]!r}")
                else:
                    try:
                        data = r.json()
                    except ValueError:
                        raise RuntimeError(f"Speko LLM: not JSON ({r.headers.get('content-type')}): {r.text[:300]!r}")
                print(f"[speko-llm] answered by {data.get('provider')}:{data.get('model')}")
                return data.get("text") or data["choices"][0]["message"]["content"]
            last = f"{r.status_code} {r.text[:300]}"
            if r.status_code not in (408, 429, 500, 502, 503, 504):
                break
        except requests.RequestException as e:
            last = str(e)
        time.sleep(20 * (attempt + 1))
    raise RuntimeError(f"Speko LLM failed: {last}")


def _call_github(model: str, user_prompt: str) -> str:
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise RuntimeError("GITHUB_TOKEN is not set")
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user_prompt}]
    errors = []
    # GitHub Models sometimes answers 200 with just "OK" and no result. Try the request styles in turn:
    # plain JSON (no API-version header), then the newer API version.
    for url, mname, extra in _github_variants(model):
        try:
            text = _github_request(url, mname, extra, token, msgs)
            print(f"[github-models] {model} answered via {url.split('/')[2]} {extra or ''}".rstrip())
            return text
        except Exception as e:
            errors.append(str(e)[:300])
            if "too long" in str(e) or " 429 " in str(e):
                break  # same limit on every style, no point trying the others
    raise RuntimeError(" / ".join(errors))


def _github_variants(model):
    return [("https://models.github.ai/inference/chat/completions", model, {}),
            ("https://models.github.ai/inference/chat/completions", model, {"X-GitHub-Api-Version": "2026-03-10"})]


def _github_request(url, model, extra_headers, token, msgs):
    body = {"model": model, "temperature": 0.7, "max_tokens": 4000, "messages": msgs}
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json",
               "Content-Type": "application/json", **extra_headers}
    for attempt in range(3):
        r = requests.post(url, json=body, timeout=300, headers=headers)
        if r.status_code in (500, 502, 503, 504) or (r.status_code == 429 and attempt < 2
                                                     and "day" not in r.text.lower()):
            print(f"[github-models] {r.status_code}, retrying: {r.text[:200]}")
            time.sleep(40 * (attempt + 1))
            continue
        if not r.ok:
            raise RuntimeError(f"GitHub Models {model}: {r.status_code} {r.text[:400]}")
        try:
            ch = r.json()["choices"][0]
        except Exception:
            info = {k: r.headers.get(k) for k in ("content-type", "content-length", "x-github-request-id",
                                                  "x-ratelimit-remaining-requests", "server")}
            raise RuntimeError(f"GitHub Models {model}: unexpected answer {r.status_code} "
                               f"{r.text[:120]!r} final-url={r.url} redirects={len(r.history)} {info}")
        if ch.get("finish_reason") == "length":
            raise RuntimeError(f"GitHub Models {model}: answer too long for the free limit")
        return ch["message"]["content"]
    raise RuntimeError(f"GitHub Models {model} kept failing")


def _call_cloudflare(model: str, user_prompt: str) -> str:
    """Cloudflare Workers AI text model (free daily allowance, same account as the images)."""
    acct = os.environ["CLOUDFLARE_ACCOUNT_ID"]
    token = os.environ["CLOUDFLARE_API_TOKEN"]
    last = None
    for name in [model] + [m for m in CF_TEXT_FALLBACKS if m != model]:
        url = f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/{name}"
        body = {"messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user_prompt}],
                "max_tokens": 8192, "temperature": 0.7}
        for attempt in range(4):
            r = requests.post(url, headers={"Authorization": f"Bearer {token}"}, json=body, timeout=300)
            if is_quota_error(r.status_code, r.text):
                raise QuotaExceeded("Cloudflare daily free allowance used up (resets 00:00 UTC)")
            if r.status_code in (429, 500, 502, 503, 504):
                print(f"[cloudflare-text] {r.status_code}, retrying: {r.text[:200]}")
                time.sleep(20 * (attempt + 1))
                continue
            break
        if not r.ok:
            last = f"{name}: {r.status_code} {r.text[:600]}"
            print(f"[cloudflare-text] model failed, trying next: {last}")
            continue
        res = r.json().get("result", {})
        out = res.get("response")
        if isinstance(out, dict): # some models already return parsed JSON
            return json.dumps(out, ensure_ascii=False)
        if not out and res.get("choices"): # OpenAI-style result
            out = res["choices"][0]["message"]["content"]
        if out:
            return re.sub(r"<think>.*?</think>", "", out, flags=re.S)
        last = f"{name}: empty response {str(res)[:300]}"
    raise RuntimeError(f"Cloudflare text models failed: {last}")


_MOJIBAKE = re.compile(r"[ÃÂÅÄ][\x80-\xbf\u0080-\u00ff\u2018-\u203a\u20ac\u0152\u0153\u0160\u0161\u017d\u017e\u0178]")


def fix_text(s):
    """Repair UTF-8 text that was read as Latin-1/CP1252 ("nÃ« medinÃ«" → "në medinë"). Never lets
    broken letters reach a title, a caption or the voice."""
    if not isinstance(s, str) or not _MOJIBAKE.search(s):
        return s
    for enc in ("cp1252", "latin-1"):
        try:
            fixed = s.encode(enc).decode("utf-8")
            if not _MOJIBAKE.search(fixed):
                return fixed
        except (UnicodeEncodeError, UnicodeDecodeError):
            continue
    return s


def fix_all(obj):
    if isinstance(obj, str):
        return fix_text(obj)
    if isinstance(obj, list):
        return [fix_all(x) for x in obj]
    if isinstance(obj, dict):
        return {k: fix_all(v) for k, v in obj.items()}
    return obj


def has_broken_letters(s):
    return bool(isinstance(s, str) and _MOJIBAKE.search(s))


def _call_llm(model: str, user_prompt: str) -> dict:
    """Try the configured model, then the free fallbacks in TEXT_CHAIN, until one returns valid JSON."""
    errors = []
    for m in [model] + [x for x in TEXT_CHAIN if x != model]:
        try:
            return fix_all(_call_one(m, user_prompt))
        except Exception as e:
            print(f"[llm] {m} failed: {str(e)[:900]}")
            errors.append(f"{m}: {str(e)[:200]}")
    raise RuntimeError("All text models failed: " + " | ".join(errors))


def _call_one(model: str, user_prompt: str) -> dict:
    """model: 'github:<name>', 'cloudflare:@cf/...', 'gemini:<name>' or 'claude:<name>'."""
    provider, _, name = model.partition(":")
    if provider == "github":
        text = _call_github(name, user_prompt)
    elif provider == "cloudflare":
        text = _call_cloudflare(name, user_prompt)
    elif provider == "gemini":
        text = _call_gemini(name, user_prompt)
    elif provider == "speko":
        text = _call_speko(name, user_prompt)
    else:
        text = _call_claude(name, user_prompt)
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError(f"Model did not return JSON: {text[:300]}")
    raw = m.group(0)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        fixed = re.sub(r",\s*([}\]])", r"\1", raw) # trailing commas
        fixed = re.sub(r"}\s*{", "},{", fixed) # missing comma between objects
        fixed = re.sub(r"\"\s*\n\s*\"", "\",\n\"", fixed) # missing comma between fields on new lines
        return json.loads(fixed)


def _check(obj) -> list:
    blob = json.dumps(obj, ensure_ascii=False).lower()
    return [p for p in FORBIDDEN if re.search(p, blob, re.I)]


def _generate(model, prompt, validate):
    last = None
    for _ in range(3):
        out = _call_llm(model, prompt)
        problems = _check(out) + validate(out)
        if not problems:
            return out
        last = problems
        prompt += f"\n\nVersioni i mëparshëm u refuzua për këto arsye: {problems}. Shkruaje përsëri duke respektuar rregullat."
    raise RuntimeError(f"Script failed validation 3 times: {last}")


def write_short(model: str, theme: str, verse: dict) -> dict:
    prompt = f"""Tema: {theme}
Ajeti (përkthimi i Sherif Ahmetit, {verse['surah_name']} {verse['ayah']}):
"{verse['albanian']}"

Shkruaj tekstin për një YouTube Short (rreth 45 sekonda me zë). Ajeti do të lexohet nga sistemi pas "hook".
Kthe JSON:
{{
 "hook": "1 fjali tërheqëse, pyetje ose situatë nga jeta e përditshme (max 18 fjalë)",
 "reflection": "reflektim i shkurtër mbi ajetin, si zbatohet në jetën e sotme (45-65 fjalë)",
 "seo_keyword": "fraza kryesore e kërkimit",
 "title": "titull SEO 45-60 karaktere, fillon me fjalën kyçe",
 "description": "2-3 fjali, e para me fjalën kyçe",
 "tags": ["10-15 fraza kërkimi"],
 "hashtags": ["3 fjalë"],
 "thumbnail_text": "2-4 fjalë",
 "slug": "titull-i-shkurter-pa-shkronja-speciale"
}}"""

    def validate(o):
        errs = []
        for k in ("hook", "reflection", "title", "description", "tags", "thumbnail_text"):
            if not o.get(k):
                errs.append(f"mungon {k}")
        if len(o.get("reflection", "").split()) > 80:
            errs.append("reflektimi është shumë i gjatë")
        return errs

    return _generate(model, prompt, validate)


def write_long(model: str, theme: str, verses: list) -> dict:
    vtxt = "\n".join(
        f'{i+1}. ({v["surah_name"]} {v["ayah"]}) "{v["albanian"]}"' for i, v in enumerate(verses)
    )
    prompt = f"""Tema: {theme}
Ajetet (përkthimi i Sherif Ahmetit), në këtë rend:
{vtxt}

Shkruaj tekstin për një video të gjatë YouTube (rreth 6-8 minuta me zë).
Sistemi lexon çdo ajet para reflektimit përkatës.
Kthe JSON:
{{
 "intro": "hyrje 70-100 fjalë: përshëndetje me Es-selamu alejkum, pse kjo temë ka rëndësi sot",
 "sections": [ {{"heading": "titull i shkurtër", "reflection": "130-180 fjalë reflektim mbi ajetin përkatës, me shembuj nga jeta"}} ],
 "outro": "përmbyllje 50-80 fjalë me një lutje të përgjithshme (pa citime) dhe ftesë për të komentuar",
 "seo_keyword": "fraza kryesore e kërkimit",
 "title": "titull SEO 45-60 karaktere, fillon me fjalën kyçe",
 "description": "4-6 fjali, e para me fjalën kyçe",
 "tags": ["12-15 fraza kërkimi"],
 "hashtags": ["3 fjalë"],
 "thumbnail_text": "2-4 fjalë",
 "slug": "titull-i-shkurter-pa-shkronja-speciale"
}}
"sections" duhet të ketë saktësisht {len(verses)} elemente, një për çdo ajet në rend."""

    def validate(o):
        errs = []
        if len(o.get("sections", [])) != len(verses):
            errs.append(f"sections duhet të ketë {len(verses)} elemente")
        for k in ("intro", "outro", "title", "description", "tags", "thumbnail_text"):
            if not o.get(k):
                errs.append(f"mungon {k}")
        return errs

    return _generate(model, prompt, validate)