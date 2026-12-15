"""Albanian voice-over.

Preferred: Azure AI Speech (official Microsoft service, free tier F0 = 500,000
characters/month, licensed for use in your videos). Set AZURE_SPEECH_KEY and
AZURE_SPEECH_REGION.

Fallback: edge-tts (same voices, no key, but it is an unofficial use of the
Edge read-aloud service, so its licensing for published videos is unclear).
"""
import asyncio
import os
import re
import subprocess
from xml.sax.saxutils import escape

import requests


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
    if os.environ.get("AZURE_SPEECH_KEY"):
        return _azure(text, voice, rate, str(out_mp3), pitch)
    words = asyncio.run(_edge(text, voice, rate, str(out_mp3), pitch))
    return words, duration(out_mp3)
