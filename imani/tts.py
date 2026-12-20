"""Albanian voice-over: ONLY Speko (router.speko.dev).

Main voice: Gemini TTS via Speko (the Imani cast below). Text is sent in short pieces
(sentence by sentence) with patient retries, because long requests time out at the
provider (504 request_timeout). If the main voice still fails, SpekoUnavailable is raised
and run.py makes the whole video again with the backup Speko voice (Soniox), so one video
never mixes two voices. No other TTS (edge-tts, Azure) is ever used.
"""
import base64
import os
import re
import subprocess
import time
import uuid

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


class SpekoUnavailable(RuntimeError):
    """Speko's main voice kept failing: run.py makes the whole video again with the backup Speko voice."""


# Backup voices, also routed through Speko (only used if the main Gemini voice keeps timing out).
SPEKO_BACKUP = {"arta": "Grace", "merita": "Grace", "besnik": "Adrian", "driton": "Daniel", "xheli": "Daniel"}
USE_BACKUP = os.environ.get("SPEKO_USE_BACKUP") == "1"
MAX_CHARS = 380          # short requests: long ones are what time out at the provider


def _chunks(text, limit=MAX_CHARS):
    """Split at sentence ends (then commas) so every Speko request stays short."""
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= limit:
        return [text] if text else []
    parts, cur = [], ""
    for sent in re.split(r"(?<=[.!?…;:])\s+", text):
        pieces = [sent] if len(sent) <= limit else re.split(r"(?<=,)\s+", sent)
        for pc in pieces:
            while len(pc) > limit:                      # very long clause: cut at a space
                cut = pc.rfind(" ", 0, limit)
                cut = cut if cut > 0 else limit
                parts.append(pc[:cut]); pc = pc[cut:].strip()
            if cur and len(cur) + 1 + len(pc) > limit:
                parts.append(cur); cur = pc
            else:
                cur = f"{cur} {pc}".strip()
    if cur:
        parts.append(cur)
    return [p for p in parts if p.strip()]


def _speko_request(text, vkey, backup):
    key = os.environ["SPEKO_API_KEY"]
    url = os.environ.get("SPEKO_API_URL", "https://router.speko.dev/v1/tts/speech")
    if backup:
        payload = {"model": "tts-rt-v2", "input": text, "voice": SPEKO_BACKUP.get(vkey, "Adrian"),
                   "constraints": {"allowedProviders": {"tts": ["soniox:tts-rt-v2"]}}}
    else:
        if vkey in SPEKO_VOICES:
            voice_id, instructions = SPEKO_VOICES[vkey]
        else:
            by_id = {vid.lower(): (vid, instr) for vid, instr in SPEKO_VOICES.values()}
            voice_id, instructions = by_id.get(vkey, SPEKO_VOICES["besnik"])
        payload = {"model": "gemini-3.8-flash-tts", "input": text, "voice": voice_id, "instructions": instructions,
                   "constraints": {"allowedProviders": {"tts": ["google-tts:gemini-3.8-flash-tts"]}}}
    payload["audio"] = {"encoding": "pcm_s16le", "sample_rate_hz": 24000, "channels": 1}
    payload["intent"] = {"language": "sq", "optimizeFor": "accuracy"}
    waits = [3, 8, 15, 25, 40, 60]
    for attempt in range(1, len(waits) + 2):
        try:
            r = requests.post(url, json=payload, timeout=150, headers={
                "Authorization": f"Bearer {key}", "Idempotency-Key": str(uuid.uuid4()),
                "Content-Type": "application/json", "User-Agent": "imani-auto"})
            if r.ok:
                return _audio_bytes(r)
            if r.status_code not in (408, 409, 425, 429, 500, 502, 503, 504):
                raise RuntimeError(f"Speko TTS error {r.status_code}: {r.text[:400]}")
            why = f"got {r.status_code}"
        except requests.RequestException as e:
            why = f"network error ({e.__class__.__name__})"
        if attempt > len(waits):
            break
        print(f"[speko{' backup' if backup else ''}] attempt {attempt} {why}, retrying in {waits[attempt-1]}s...")
        time.sleep(waits[attempt - 1])
    raise SpekoUnavailable(f"Speko {'backup ' if backup else ''}voice failed {len(waits)+1} times ({why})")


def _audio_bytes(r):
    if "application/json" in r.headers.get("content-type", ""):
        data = r.json()
        b64 = data.get("audio") or data.get("audio_base64") or data.get("data")
        if b64:
            return base64.b64decode(b64)
        if data.get("url") or data.get("audio_url"):
            return requests.get(data.get("url") or data.get("audio_url"), timeout=120).content
        raise RuntimeError(f"Unexpected Speko JSON response: {list(data)}")
    return r.content


def _to_pcm(audio_bytes, path):
    """Speko returns raw 24 kHz mono PCM (or an mp3): always keep raw PCM so chunks can be joined."""
    if audio_bytes[:3] == b"ID3" or audio_bytes[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2") or audio_bytes[:4] == b"RIFF":
        return subprocess.run(["ffmpeg", "-loglevel", "error", "-i", "pipe:0", "-f", "s16le", "-ar", "24000",
                               "-ac", "1", "pipe:1"], input=audio_bytes, capture_output=True, check=True).stdout
    return audio_bytes


def _speko(text, voice, rate, out_mp3, pitch="+0Hz"):
    vkey = (voice or "besnik").strip().lower()
    pcm = b""
    pause = b"\x00\x00" * int(24000 * 0.18)
    for i, part in enumerate(_chunks(text)):
        if i:
            pcm += pause
        pcm += _to_pcm(_speko_request(part, vkey, USE_BACKUP), out_mp3)
    if not pcm:
        pcm = b"\x00\x00" * 12000
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", "24000", "-ac", "1",
                    "-i", "pipe:0", "-c:a", "libmp3lame", "-b:a", "192k", str(out_mp3)], input=pcm, check=True)
    d = duration(out_mp3)
    return _estimate_words(text, d), d


def speak(text, voice, rate, out_mp3, pitch="+0Hz"):
    """Synthesize `text` to out_mp3 with Speko (the ONLY voice the channel uses). Returns (words, seconds)."""
    if not os.environ.get("SPEKO_API_KEY"):
        raise RuntimeError("SPEKO_API_KEY is missing: the channel's voice comes only from Speko, so nothing is made")
    return _speko(text, voice, rate, str(out_mp3), pitch)
