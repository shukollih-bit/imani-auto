"""Albanian voice-over.

Preferred: Azure AI Speech (official Microsoft service, free tier F0 = 500,000
characters/month, licensed for use in your videos). Set AZURE_SPEECH_KEY and
AZURE_SPEECH_REGION.

Fallback: edge-tts (same voices, no key, but it is an unofficial use of the
Edge read-aloud service, so its licensing for published videos is unclear).
"""
import asyncio
import base64
import os
import re
import subprocess
import time
import uuid
from xml.sax.saxutils import escape

import requests


SPEKO_VOICES = {
    "arta": ("Vindemiatrix", "Native Albanian speaker. A 35-year-old documentary narrator, the main voice of the channel, gentle and trustworthy. Warm. Steady, unhurried pace. Clear pronunciation."),
    "besnik": ("Iapetus", "Native Albanian speaker. A 50-year-old history professor who tells stories of Islamic history, thoughtful and precise. Serious but warm. Measured pace. Clear pronunciation."),
    "driton": ("Enceladus", "Native Albanian speaker. A 40-year-old night-time storyteller who reads calm reminders before sleep, soft and intimate. Peaceful and soothing. Slow pace. Clear pronunciation."),
    "merita": ("Erinome", "Native Albanian speaker. A 40-year-old researcher of Arabic language and Quran commentary, precise and modest. Focused and kind. Measured pace. Clear pronunciation."),
    "xheli": ("Puck", "Native Albanian speaker. A 32-year-old funny uncle and bakery owner who makes everyone smile with gentle, respectful humor. Playful and cheerful, with a smile in the voice. Lively pace with small comic pauses. Clear pronunciation."),
}


def duration(path) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)]
    )
    return float(out.strip())


def _estimate_words(text, total, weigh=None):
    """Azure REST gives no word timings: spread words over the clip by their length.
    Parts are short (one sentence group), so captions stay well in sync."""
    words = text.split()
    if not words:
        return []
    base = weigh or (lambda w: len(re.sub(r"\W", "", w)))
    weights = [base(w) + 2 + (4 if re.search(r"[.,!?;:]$", w) else 0) for w in words]
    lead, tail = 0.08, 0.12
    span = max(0.1, total - lead - tail)
    unit = span / sum(weights)
    out, t = [], lead
    for w, wt in zip(words, weights):
        out.append({"w": w, "start": t, "end": t + wt * unit * 0.9})
        t += wt * unit
    return out


def _speko(text, voice, rate, out_mp3, pitch="+0Hz"):
    key = os.environ["SPEKO_API_KEY"]
    url = os.environ.get("SPEKO_API_URL", "https://router.speko.dev/v1/tts/speech")
    vkey = (voice or "besnik").strip().lower()
    if vkey in SPEKO_VOICES:
        voice_id, instructions = SPEKO_VOICES[vkey]
    else:
        by_id = {vid.lower(): (vid, instr) for vid, instr in SPEKO_VOICES.values()}
        voice_id, instructions = by_id.get(vkey, SPEKO_VOICES["besnik"])
    payload = {
        "model": "gemini-3.8-flash-tts",
        "input": text,
        "voice": voice_id,
        "instructions": instructions,
        "audio": {
            "encoding": "pcm_s16le",
            "sample_rate_hz": 24000,
            "channels": 1,
        },
        "constraints": {"allowedProviders": {"tts": ["google-tts:gemini-3.8-flash-tts"]}},
        "intent": {"language": "sq", "optimizeFor": "accuracy"},
    }
    r = None
    for attempt in range(1, 5):
        try:
            r = requests.post(
                url,
                headers={
                    "Authorization": f"Bearer {key}",
                    "Idempotency-Key": str(uuid.uuid4()),
                    "Content-Type": "application/json",
                    "User-Agent": "imani-auto",
                },
                json=payload,
                timeout=120,
            )
            if r.ok:
                break
            if r.status_code not in (429, 500, 502, 503, 504) or attempt == 4:
                raise RuntimeError(f"Speko TTS error {r.status_code}: {r.text[:400]}")
            print(f"[speko] attempt {attempt} got {r.status_code}, retrying...")
        except requests.RequestException as e:
            if attempt == 4:
                raise RuntimeError(f"Speko TTS request failed: {e}") from e
            print(f"[speko] attempt {attempt} network error ({e}), retrying...")
        time.sleep(2 * attempt)
    ctype = r.headers.get("content-type", "")
    if "application/json" in ctype:
        data = r.json()
        b64 = data.get("audio") or data.get("audio_base64") or data.get("data")
        if b64:
            audio_bytes = base64.b64decode(b64)
        elif data.get("url") or data.get("audio_url"):
            audio_bytes = requests.get(data.get("url") or data.get("audio_url"), timeout=120).content
        else:
            raise RuntimeError(f"Unexpected Speko JSON response: {list(data)}")
    else:
        audio_bytes = r.content
    if audio_bytes[:3] == b"ID3" or audio_bytes[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        with open(out_mp3, "wb") as f:
            f.write(audio_bytes)
    else:
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", "24000", "-ac", "1",
             "-i", "pipe:0", "-c:a", "libmp3lame", "-b:a", "192k", str(out_mp3)],
            input=audio_bytes,
            check=True,
        )
    d = duration(out_mp3)
    return _estimate_words(text, d), d


def _azure(text, voice, rate, out_mp3, pitch="+0Hz"):
    key = os.environ["AZURE_SPEECH_KEY"]
    region = os.environ.get("AZURE_SPEECH_REGION", "westeurope")
    lang = "-".join(voice.split("-")[:2])
    ssml = (
        f"<speak version='1.0' xml:lang='{lang}'><voice name='{voice}'>"
        f"<prosody rate='{rate}' pitch='{pitch}'>{escape(text)}</prosody></voice></speak>"
    )
    r = requests.post(
        f"https://{region}.tts.speech.microsoft.com/cognitiveservices/v1",
        headers={
            "Ocp-Apim-Subscription-Key": key,
            "Content-Type": "application/ssml+xml",
            "X-Microsoft-OutputFormat": "audio-24khz-96kbitrate-mono-mp3",
            "User-Agent": "imani-auto",
        },
        data=ssml.encode("utf-8"),
        timeout=120,
    )
    r.raise_for_status()
    with open(out_mp3, "wb") as f:
        f.write(r.content)
    d = duration(out_mp3)
    return _estimate_words(text, d), d


async def _edge(text, voice, rate, out_mp3, pitch="+0Hz"):
    import edge_tts

    try:
        comm = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, boundary="WordBoundary")
    except TypeError:  # older edge-tts versions emit word boundaries by default
        comm = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
    words = []
    with open(out_mp3, "wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / 1e7
                words.append({"w": chunk["text"], "start": start, "end": start + chunk["duration"] / 1e7})
    return words


def speak(text, voice, rate, out_mp3, pitch="+0Hz"):
    """Synthesize `text` to out_mp3. Returns (words, duration_seconds)."""
    if os.environ.get("SPEKO_API_KEY"):
        return _speko(text, voice, rate, str(out_mp3), pitch)
    if os.environ.get("AZURE_SPEECH_KEY"):
        return _azure(text, voice, rate, str(out_mp3), pitch)
    words = asyncio.run(_edge(text, voice, rate, str(out_mp3), pitch))
    return words, duration(out_mp3)
