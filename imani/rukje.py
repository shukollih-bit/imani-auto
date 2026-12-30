"""Rukje videos: chosen ayahs from several surahs, one after the other, repeated.

A theme with "parts" is made here: [{"surah": 1}, {"surah": 2, "ayahs": [255, 255]}, ...] and "repeat": 7.
Only the human recitation of the no-claim library is used. Every ayah is cut at the exact times heard in the
recording (state/ayah_times.json), so nothing starts or ends in the middle of a word, and the text on screen
is always the ayah being recited."""
import subprocess

import numpy as np

from . import align, library, listen
from .tts import duration

PAUSE, ROUND_PAUSE = 0.9, 2.2


def surahs(theme):
    return sorted({p["surah"] for p in theme.get("parts", [])})


def _quiet(db, t):
    """The quietest moment just before an ayah starts: a cut there never touches a word."""
    a, b = max(0, int((t - 0.7) / align.HOP)), max(1, int((t + 0.02) / align.HOP))
    w = np.convolve(db[a:b], np.ones(5) / 5, mode="same") if b - a >= 5 else db[a:b]
    return (a + int(np.argmin(w[2:-2] if len(w) > 8 else w)) + (2 if len(w) > 8 else 0)) * align.HOP


def build(th, reciter, work, get_file, get_text, loudness):
    """-> (audio file, ayahs in the order they are heard, start of each one)"""
    src, level = {}, None
    for n in surahs(th):
        e = library.pick(n, reciter, None)
        f = work / f"src_{n}.mp3"
        f.write_bytes(get_file(e["url"]))
        ayahs = get_text(n)
        heard = listen.times_for(library.key(e["url"]), f, [a["arabic"] for a in ayahs], n)
        src[n] = (f, ayahs, heard, duration(f), align._energy_db(f))
        print(f"[rukje] surah {n}: {e['reciter']} - {e['licence']}")
    bismillah = dict(get_text(1)[0], ref="Bismilahi")
    pieces, k = [], 0                       # one round: (wav, ayah or bismillah list with offsets, length)
    for p in th["parts"]:
        n = p["surah"]
        f, ayahs, heard, end, db = src[n]
        a, b = p.get("ayahs") or [1, len(ayahs)]
        st = heard["starts"]
        whole = a == 1 and n not in (1, 9) and heard.get("bismillah") is not None
        t0 = max(0.0, _quiet(db, heard["bismillah"] if whole else st[a - 1]))
        t1 = _quiet(db, st[b]) if b < len(st) else end
        if level is None:
            level = loudness(f)
            gain = 0.0
        else:
            gain = max(-10.0, min(10.0, level - loudness(f)))
        out = work / f"piece_{k}.wav"; k += 1
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t0:.3f}", "-to", f"{t1:.3f}", "-i", str(f), "-af",
                        f"volume={gain:.1f}dB,afade=t=in:d=0.05,areverse,afade=t=in:d=0.25,areverse", "-ar", "44100", "-ac", "2",
                        str(out)], check=True)
        marks = ([(heard["bismillah"] - t0, bismillah)] if whole else []) + \
                [(st[i] - t0, ayahs[i]) for i in range(a - 1, b)]
        for _ in range(int(p.get("times", 1))):
            pieces.append((out, marks, duration(out)))
    rounds = int(th.get("repeat", 1))
    gaps = {}
    for g in (PAUSE, ROUND_PAUSE):
        gaps[g] = work / f"gap_{g}.wav"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", str(g),
                        str(gaps[g])], check=True)
    lst, t, order, starts = [], 0.0, [], []
    for r in range(rounds):
        for i, (f, marks, d) in enumerate(pieces):
            for off, ayah in marks:
                starts.append(round(t + max(0.0, off), 2)); order.append(ayah)
            lst.append(f); t += d
            if r == rounds - 1 and i == len(pieces) - 1:
                break
            g = ROUND_PAUSE if i == len(pieces) - 1 else PAUSE
            lst.append(gaps[g]); t += duration(gaps[g])
    (work / "list.txt").write_text("".join(f"file '{f.resolve()}'\n" for f in lst))
    out = work / "surah.wav"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(work / "list.txt"), "-c", "copy",
                    str(out)], check=True)
    assert abs(duration(out) - t) < 1.0, (duration(out), t)
    print(f"[rukje] {rounds} x {len(pieces)} parts, {t / 60:.1f} min")
    return out, order, starts
