"""Find where each ayah starts inside a whole-surah recording.

The no-claim library has one file per surah (Aaqib Azeez, Copyright Free Sadaqah), so the video
needs each ayah's start time to show the right Arabic + Albanian text while it is recited.

How: the reciter pauses after every ayah (and sometimes inside a long ayah). We find all pauses,
then pick exactly one start per ayah so that each ayah's length best matches the length of its
Arabic text, preferring longer pauses. Found times are saved in state/ayah_starts.json and reused,
and every ayah's time is printed in the log so it can be checked (and corrected by hand in
recitations.json → "audio": {"starts": [...]}, which always wins).
"""
import json
import re
import subprocess
import unicodedata
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "state" / "ayah_starts.json"
SR = 16000
HOP = 0.02  # 20 ms frames


def letters(arabic):
    """Count the spoken letters of an ayah (no diacritics, no Quran marks, no spaces)."""
    s = "".join(c for c in unicodedata.normalize("NFD", arabic)
                if unicodedata.category(c) not in ("Mn", "Mc", "Cf") and c != "\u0640")
    return max(1, len(re.sub(r"[^\u0621-\u064A\u0671-\u06D3]", "", s)))


def _energy_db(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"],
                         check=True, capture_output=True).stdout
    x = np.frombuffer(raw, "<i2").astype(np.float32) / 32768
    n = int(HOP * SR)
    frames = x[: len(x) // n * n].reshape(-1, n)
    return 20 * np.log10(np.sqrt((frames ** 2).mean(axis=1)) + 1e-6)


def _pauses(db, min_pause=0.25):
    """Speech onsets after each pause: [(onset_time, pause_length)], plus speech start and end."""
    lo, hi = np.percentile(db, 10), np.percentile(db, 90)
    thr = lo + 0.30 * (hi - lo)
    speech = db > thr
    # close tiny gaps / remove tiny blips (smoothing over 3 frames)
    k = np.convolve(speech.astype(float), np.ones(5) / 5, mode="same") > 0.5
    idx = np.flatnonzero(k)
    if not len(idx):
        raise RuntimeError("no speech found in the recitation file")
    first, last = idx[0], idx[-1]
    onsets = [(first * HOP, 3.0)]  # the very first sound counts as a strong boundary
    i = first
    while i <= last:
        if not k[i]:
            j = i
            while j <= last and not k[j]:
                j += 1
            gap = (j - i) * HOP
            if gap >= min_pause:
                onsets.append((j * HOP, gap))
            i = j
        else:
            i += 1
    return onsets, (last + 1) * HOP


def find_starts(audio_path, ayah_texts):
    """Return one start time (seconds, from the start of the file) per ayah."""
    db = _energy_db(audio_path)
    onsets, end = _pauses(db)
    t = np.array([o[0] for o in onsets])
    gap = np.array([o[1] for o in onsets])
    L = np.array([letters(a) for a in ayah_texts], dtype=float)
    N, C = len(L), len(t)
    if C < N:
        raise RuntimeError(f"only {C} pauses found for {N} ayahs – check the file")
    best = None
    # the file may open with ta'awwudh + Bismillah before ayah 1: try the first few onsets as ayah 1
    for first in range(min(6, C - N + 1)):
        rate = (end - t[first]) / L.sum()  # seconds per letter for this reciter
        nxt = np.append(t, end)  # end time of a segment that starts at onset m and ends at the next chosen one
        INF = 1e18
        # cost[i][m] = best cost with ayah i starting at onset m
        prev = np.full(C, INF)
        prev[first] = 0.0
        back = []
        for i in range(1, N):
            # ayah i-1 runs from onset j to onset m (m > j)
            dur = t[None, :] - t[:, None]  # [j, m]
            with np.errstate(divide="ignore", invalid="ignore"):
                ratio = dur / (rate * L[i - 1])
                c = np.where(dur > 0.3, np.log(ratio) ** 2, INF)
            c = c - 0.35 * np.minimum(gap, 1.5)[None, :]  # prefer longer pauses as ayah boundaries
            total = prev[:, None] + c
            arg = total.argmin(axis=0)
            prev = total[arg, np.arange(C)]
            back.append(arg)
        last_dur = end - t
        with np.errstate(divide="ignore", invalid="ignore"):
            lc = np.where(last_dur > 0.3, np.log(last_dur / (rate * L[-1])) ** 2, INF)
        final = prev + lc
        m = int(final.argmin())
        if final[m] >= INF / 2:
            continue
        path = [m]
        for arg in reversed(back):
            m = int(arg[m])
            path.append(m)
        path.reverse()
        score = float(final[path[-1]])
        if best is None or score < best[0]:
            best = (score, [round(float(t[p]), 2) for p in path], rate)
    if best is None:
        raise RuntimeError("could not match the ayahs to the recording")
    return best[1], best[2], end


def starts_for(url_key, audio_path, ayah_texts, log=print):
    """Cached start times for this file, or find them now (and save them)."""
    try:
        cache = json.loads(CACHE.read_text(encoding="utf-8"))
    except Exception:
        cache = {}
    hit = cache.get(url_key)
    if hit and len(hit) == len(ayah_texts):
        log(f"[align] using saved ayah times ({len(hit)} ayahs)")
        return hit
    starts, rate, end = find_starts(audio_path, ayah_texts)
    log(f"[align] found {len(starts)} ayah starts (speech ends {end:.1f}s, {rate * 60:.1f} s per 60 letters):")
    for i, s in enumerate(starts):
        e = starts[i + 1] if i + 1 < len(starts) else end
        exp = rate * letters(ayah_texts[i])
        flag = "  <-- check" if not 0.55 < (e - s) / exp < 1.8 else ""
        log(f"[align]   ayah {i + 1:3d}: {s:8.2f}s  ({e - s:5.1f}s, expected ~{exp:4.1f}s){flag}")
    cache[url_key] = starts
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    return starts
