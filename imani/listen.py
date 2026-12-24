"""Exact ayah times: listen to the recitation (Whisper, free, runs on the GitHub machine) and match every
spoken word to the known Arabic text.

Why: the older finder (align.py) only looked at pauses and letter counts. Surahs that open with long letters
(Elif Lam Mim ...) fooled it, so the text came up to 22 s after the reciter had started. Here a start time is
the moment the ayah's own first word is heard. If the match is not good enough nothing is made: text that is
out of step with the Quran must never be posted.

Times are kept in state/ayah_times.json, so each recording is listened to only once.
"""
import json
import os
import re
import subprocess
import unicodedata
from pathlib import Path

import numpy as np

from . import align

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "state" / "ayah_times.json"
MODEL = "large-v3-turbo"
MIN_MATCH = 0.60     # share of the surah's letters that must be heard in the right order
MIN_AYAH = 0.35      # an ayah below this is "not clearly heard"
BISMILLAH = "بسم الله الرحمن الرحيم"
NAMES = {"ا": "الف", "ل": "لام", "م": "ميم", "ر": "را", "ص": "صاد", "ك": "كاف", "ه": "ها", "ي": "يا",
         "ع": "عين", "ط": "طا", "س": "سين", "ح": "حا", "ق": "قاف", "ن": "نون"}
OPENERS = {"الم", "المص", "الر", "المر", "كهيعص", "طه", "طسم", "طس", "يس", "ص", "حم", "عسق", "ق", "ن"}


def _plain(s):
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) not in ("Mn", "Mc", "Cf"))
    s = s.replace("\u0671", "ا").replace("ى", "ي").replace("ة", "ه").replace("\u0640", "").replace("ی", "ي").replace("ک", "ك")
    return re.sub(r"[^\u0621-\u064A ]", "", s)


def skeleton(s):
    """Consonants only: the Uthmani and the everyday spelling differ mostly in alif and hamza."""
    return re.sub(r"[اءؤئ ]", "", _plain(s))


def _spoken(text, ayah):
    """Opening letters are recited by name: الم -> الف لام ميم."""
    words = text.split()
    if ayah <= 2 and words and _plain(words[0]).replace(" ", "") in OPENERS:
        first = _plain(words[0]).replace(" ", "")
        return " ".join([NAMES[c] for c in first] + words[1:])
    return text


def transcribe(path):
    from faster_whisper import WhisperModel
    m = WhisperModel(MODEL, device="cpu", compute_type="int8", cpu_threads=4)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                         check=True, capture_output=True).stdout
    audio = np.frombuffer(raw, "<i2").astype(np.float32) / 32768
    def hear(x, t0=0.0, **kw):
        segs, _ = m.transcribe(x, language="ar", word_timestamps=True, vad_filter=False,
                               condition_on_previous_text=False, **kw)
        return [(w.word.strip(), t0 + float(w.start), t0 + float(w.end)) for g in segs for w in (g.words or [])]

    words = hear(audio, beam_size=1)
    # the model sometimes jumps over a passage: listen again to every stretch where it wrote nothing
    edges = [0.0] + [w[1] for w in words] + [len(audio) / 16000]
    extra = []
    for p, q in zip(edges, edges[1:]):
        if q - p > 9:
            a, b = max(0.0, p - 0.3), min(len(audio) / 16000, q + 0.3)
            for c in np.arange(a, b, 25.0):
                got = hear(audio[int(c * 16000):int(min(b, c + 25.0) * 16000)], c, beam_size=5)
                extra += [w for w in got if p + 0.4 < w[1] < q - 0.2]
    if extra:
        print(f"[listen] {len(extra)} words found on the second listen")
    return sorted(words + extra, key=lambda w: w[1])


def match(words, refs):
    """Global alignment of heard letters to the text's letters. Returns for each ref a list of
    (letter position, heard word index), and its match rate."""
    hyp, hw = [], []
    for i, (w, _, _) in enumerate(words):
        for c in skeleton(w):
            hyp.append(ord(c)); hw.append(i)
    ref, rid, rpos = [], [], []
    for i, r in enumerate(refs):
        for k, c in enumerate(skeleton(r)):
            ref.append(ord(c)); rid.append(i); rpos.append(k)
    H, R = np.array(hyp), np.array(ref)
    n, m = len(R), len(H)
    if not n or not m:
        raise RuntimeError("nothing was heard in the recitation")
    GAP = 1.0
    ramp = np.arange(m + 1) * GAP
    prev = np.zeros(m + 1)                       # free: anything heard before the text (A'udhu ...)
    back = np.zeros((n + 1, m + 1), np.int8)     # 0 = letter pair, 1 = text letter not heard, 2 = extra heard letter
    back[0, :] = 2
    for i in range(1, n + 1):
        diag = prev[:-1] + np.where(H == R[i - 1], 2.0, -1.0)
        up = prev - GAP
        best = up.copy(); b = np.ones(m + 1, np.int8)
        better = diag >= up[1:]
        best[1:][better] = diag[better]; b[1:][better] = 0
        run = np.maximum.accumulate(best + ramp) - ramp     # extra heard letters
        b[run > best + 1e-9] = 2
        back[i] = b
        prev = run
    j, i = int(prev.argmax()), n
    hits = [[] for _ in refs]
    while i > 0:
        b = back[i, j]
        if b == 0 and j > 0:
            if H[j - 1] == R[i - 1]:
                hits[rid[i - 1]].append((rpos[i - 1], hw[j - 1]))
            i -= 1; j -= 1
        elif b == 2 and j > 0:
            j -= 1
        else:
            i -= 1
    for h in hits:
        h.reverse()
    rate = [len(h) / max(1, len(skeleton(r))) for h, r in zip(hits, refs)]
    return hits, rate


def times_from(words, ayahs, onsets, end, with_bismillah, log=print):
    """ayahs: Arabic texts. onsets: [(time, pause before it)]. -> {"bismillah": s or None, "starts": [...]}"""
    refs = ([BISMILLAH] if with_bismillah else []) + [_spoken(a, i + 1) for i, a in enumerate(ayahs)]
    hits, rate = match(words, refs)
    size = np.array([len(skeleton(r)) for r in refs], float)
    total = float((np.array(rate) * size).sum() / size.sum())
    on = np.array([o[0] for o in onsets])
    starts = []
    for r, h, q in zip(refs, hits, rate):
        t = None
        early = [x for x in h if x[0] < max(4, 0.25 * len(skeleton(r)))]
        if early and (q >= MIN_AYAH or len(skeleton(r)) <= 6):
            pos, w = early[0]
            t = words[w][1] - (0.0 if pos <= 2 else 0.35 * pos)
        starts.append(t)
    known = [i for i, t in enumerate(starts) if t is not None]
    missing = [i for i, t in enumerate(starts) if t is None]
    log(f"[listen] {total:.0%} of the letters heard in order; {len(missing)} of {len(refs)} parts placed by length")
    first = 1 if with_bismillah else 0
    if total < MIN_MATCH or first in missing or len(missing) > 0.12 * len(refs) + 1:
        raise RuntimeError(f"ayah times are not reliable ({total:.0%} heard, {len(missing)} unplaced) - "
                           "not making a video with text out of step")
    for i in missing:            # between its neighbours, by text length
        lo = max((k for k in known if k < i), default=None)
        hi = min((k for k in known if k > i), default=None)
        if lo is None:
            continue             # a Bismillah that is not in the recording
        t0, t1 = starts[lo], starts[hi] if hi is not None else end
        starts[i] = t0 + (t1 - t0) * size[lo:i].sum() / size[lo:hi if hi is not None else len(refs)].sum()
    # The model counts the silence before a word as part of that word. The true start is therefore the moment the
    # voice comes back between the last word of the text before and the END of this text's first word.
    gap = np.array([o[1] for o in onsets])
    out = []
    for i, t in enumerate(starts):
        if t is None:
            out.append(None); continue
        lo, hi = t - 1.6, t + 1.6
        if i not in missing:
            pos, w = hits[i][0]
            if pos <= 2:
                hi = words[w][2] + 0.2
            if i and hits[i - 1]:
                lo = max(words[hits[i - 1][-1][1]][1] + 0.3, t - 6.0)
        if out and out[-1] is not None:
            lo = max(lo, out[-1] + 0.6)
        near = np.flatnonzero((on >= lo) & (on <= hi)) if len(on) else []
        if len(near):
            near = near[gap[near] >= 0.6 * gap[near].max()]
            t = on[near[0]]
        if out and out[-1] is not None:
            t = max(t, out[-1] + 0.6)
        out.append(round(float(t), 2))
    st = out[first:]
    if any(b <= a for a, b in zip(st, st[1:])):
        raise RuntimeError("ayah times are not in order - not making a video with text out of step")
    bis = out[0] if with_bismillah else None
    if bis is not None and bis >= st[0] - 0.5:
        bis = None
    if bis is not None:
        bis = max(0.0, bis)
    return {"bismillah": bis, "starts": st, "heard": round(total, 3)}


def times_for(url_key, audio_path, ayahs, surah, log=print):
    try:
        cache = json.loads(CACHE.read_text(encoding="utf-8"))
    except Exception:
        cache = {}
    hit = cache.get(url_key)
    if hit and len(hit["starts"]) == len(ayahs):
        log(f"[listen] using saved ayah times ({len(ayahs)} ayahs)")
        return hit
    words = transcribe(audio_path)
    log("[listen] heard first: " + " ".join(f"{w}@{s:.1f}" for w, s, _ in words[:25]))
    onsets, end = align._pauses(align._energy_db(audio_path))
    if os.environ.get("KEEP_WORDS"):     # for checking the times without listening again
        Path(os.environ["KEEP_WORDS"], f"{surah}.json").write_text(json.dumps(
            {"key": url_key, "words": words, "onsets": onsets, "end": end, "ayahs": ayahs}, ensure_ascii=False))
    res = times_from(words, ayahs, onsets, end, surah not in (1, 9), log)
    ends = res["starts"][1:] + [end]
    for i, (a, b) in enumerate(zip(res["starts"], ends)):
        log(f"[listen]   ayah {i + 1:3d}: {a:8.2f}s ({b - a:5.1f}s)")
    cache[url_key] = res
    CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    return res
