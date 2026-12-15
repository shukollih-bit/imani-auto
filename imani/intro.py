"""Cinematic opening for recitation videos (first made for the expectant-mothers videos).

Turned on per theme in recitations.json with a "cinematic_intro" block:
    "cinematic_intro": {
      "narration": "Mirë se erdhe ...",      # read by the soft Albanian voice, sentence by sentence
      "lead": 15,                           # seconds of pictures before the voice starts
      "title_seconds": 5,                   # title on screen after the voice, before the Bismillah
      "voice_rate": "-18%", "voice_pitch": "-6Hz",
      "palette": "blush",                   # white, cream, blush pink, champagne
      "shots": ["misty flower garden ...", "pregnant woman ...", "swans ...", "veils ...", "..."]
    }

What it adds (only during the opening, never over the Quran):
* soft drifting mist, slowly falling rose/white petals and a gentle light, drawn on every frame;
* the narration, read slowly with pauses between sentences;
* a very quiet bed of water and soft wind that fades out completely before the Bismillah.
Free tools only: AI pictures (Cloudflare FLUX), edge-tts voice, ffmpeg-generated nature sound.
"""
import re
import subprocess
from pathlib import Path

import cv2
import numpy as np

from . import tts
from .video import ImageScene

PETAL_COLOURS = [(222, 226, 250), (205, 208, 246), (238, 240, 252), (214, 222, 240), (230, 236, 248)]  # BGR


def _smooth(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


class Atmosphere:
    """Mist, falling petals and soft light. Uses one global clock so the effect runs on
    smoothly through the crossfades between the opening pictures."""

    def __init__(self, W, H, end, seed=11, petals=30, mist=0.20, light=0.10):
        rng = np.random.default_rng(seed)
        self.W, self.H, self.end = W, H, end
        # mist: soft noise, twice the frame width so it can drift sideways, thicker near the ground
        small = rng.random((H // 48 + 3, (2 * W) // 48 + 3)).astype(np.float32)
        tex = cv2.resize(small, (2 * W, H), interpolation=cv2.INTER_CUBIC)
        tex = cv2.GaussianBlur(tex, (0, 0), 30)
        tex = (tex - tex.min()) / (tex.max() - tex.min() + 1e-6)
        yy = np.linspace(0, 1, H, dtype=np.float32)[:, None]
        tex = tex * (0.25 + 0.75 * yy ** 1.6)
        tex = np.clip(tex * mist * 255, 0, 255).astype(np.uint8)
        self.mist = cv2.merge([tex, (tex * 0.97).astype(np.uint8), (tex * 0.99).astype(np.uint8)])  # cream tint
        # light: wide soft glow from the upper right, like sun through mist
        g = np.zeros((H // 4, W // 4), np.float32)
        cv2.circle(g, (int(W / 4 * 0.80), int(H / 4 * 0.12)), int(W / 4 * 0.30), 1.0, -1, cv2.LINE_AA)
        g = cv2.GaussianBlur(g, (0, 0), W / 4 * 0.12)
        g = cv2.resize(g / max(g.max(), 1e-6), (W, H), interpolation=cv2.INTER_LINEAR)
        self.light = cv2.merge([(g * 225).astype(np.uint8), (g * 235).astype(np.uint8), (g * 250).astype(np.uint8)])
        self.light_amt = light
        # petals: each falls slowly and sways; positions wrap around
        s = W / 1920
        self.petals = [dict(
            x=rng.uniform(0, W), y=rng.uniform(-H, H), vy=rng.uniform(28, 60) * s,
            sway=rng.uniform(20, 70) * s, f=rng.uniform(0.15, 0.4), ph=rng.uniform(0, 6.3),
            a=rng.uniform(9, 17) * s, b=rng.uniform(5, 9) * s, rot=rng.uniform(0, 180),
            spin=rng.uniform(-30, 30), col=PETAL_COLOURS[rng.integers(len(PETAL_COLOURS))],
            blur=rng.random() < 0.35) for _ in range(petals)]

    def apply(self, frame, t):
        W, H = self.W, self.H
        # effects fade out over the last 3 seconds of the opening
        k = 1.0 - _smooth((t - (self.end - 3.0)) / 3.0)
        if k <= 0:
            return frame
        breath = 0.85 + 0.15 * np.sin(t * 0.4)
        f = cv2.addWeighted(frame, 1.0, self.light, self.light_amt * breath * k, 0)
        off = int((t * 18) % W)
        mist = self.mist[:, off:off + W]
        f = cv2.add(f, mist if k >= 0.999 else cv2.convertScaleAbs(mist, alpha=k))
        colour = np.zeros_like(f)
        mask = np.zeros(f.shape[:2], np.uint8)
        for p in self.petals:
            y = (p["y"] + p["vy"] * t) % (H + 40) - 20
            x = (p["x"] + p["sway"] * np.sin(p["f"] * t * 6.283 + p["ph"])) % W
            ang = p["rot"] + p["spin"] * t
            squash = abs(np.cos(t * 0.8 + p["ph"]))  # petal turning in the air
            ax = (int(p["a"]), max(1, int(p["b"] * (0.35 + 0.65 * squash))))
            c = (int(x), int(y))
            # colour drawn a little larger than the mask, so soft edges never pick up black
            cv2.ellipse(colour, c, (ax[0] + 3, ax[1] + 3), ang, 0, 360, p["col"], -1, cv2.LINE_AA)
            cv2.ellipse(mask, c, ax, ang, 0, 360, 230 if p["blur"] else 255, -1, cv2.LINE_AA)
        mask = cv2.GaussianBlur(mask, (0, 0), 1.6)
        a = cv2.merge([mask] * 3).astype(np.float32) * (0.85 * k / 255.0)
        f = (f.astype(np.float32) * (1 - a) + colour.astype(np.float32) * a).astype(np.uint8)
        return f


class IntroScene(ImageScene):
    """An opening picture with slow camera motion plus the shared atmosphere."""

    def __init__(self, path, W, H, duration, motion, atmos, t0, grade="pastel"):
        super().__init__(path, W, H, duration, motion, 0.0, grade, zoom=0.07)
        self.atmos, self.t0 = atmos, t0

    def frame(self, t):
        return self.atmos.apply(super().frame(t), self.t0 + t)


def narrate(text, voice, rate, pitch, out_mp3, work, gap=0.9):
    """Read the narration sentence by sentence (natural pauses between them). Returns duration."""
    work = Path(work)
    sentences = [s.strip() for s in re.split(r"(?<=[.!?…])\s+", text.strip()) if s.strip()]
    files, starts, t = [], [], 0.0
    for i, s in enumerate(sentences):
        f = work / f"narr_{i:02d}.mp3"
        tts.speak(s, voice, rate, f, pitch=pitch)
        d = tts.duration(f)
        files.append(f)
        starts.append(t)
        t += d + gap
    total = t - gap + 0.3
    inputs, filt, labels = [], [], []
    for i, (f, s) in enumerate(zip(files, starts)):
        inputs += ["-i", str(f)]
        ms = int(s * 1000)
        filt.append(f"[{i}:a]aresample=44100,aformat=channel_layouts=stereo,adelay={ms}|{ms}[n{i}]")
        labels.append(f"[n{i}]")
    filt.append("".join(labels) + f"amix=inputs={len(labels)}:normalize=0:duration=longest,"
                f"apad=whole_dur={total:.2f}[out]")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(filt),
                    "-map", "[out]", "-c:a", "libmp3lame", "-b:a", "160k", str(out_mp3)], check=True)
    print(f"[intro] narration: {len(sentences)} sentences, {total:.1f}s ({voice}, rate {rate}, pitch {pitch})")
    return total


# very quiet stream + soft wind; ends (faded out) before the Quran starts
BED = ("anoisesrc=color=white:amplitude=0.35:d={d},highpass=f=1200,lowpass=f=6000,"
       "tremolo=f=5:d=0.2,tremolo=f=0.17:d=0.25[w];"
       "anoisesrc=color=brown:amplitude=0.8:d={d},bandpass=f=400:width_type=h:w=350,"
       "tremolo=f=0.1:d=0.5,lowpass=f=1400[b];"
       "[w][b]amix=inputs=2:normalize=0,volume={vol},afade=t=in:d=3,afade=t=out:st={fo:.2f}:d=4")


def add_nature_bed(audio_in, end, work, vol=0.14):
    """Mix the quiet nature bed under the opening only (fully silent from "end" onwards)."""
    work = Path(work)
    out = work / "recitation_bed.m4a"
    d = max(6.0, end)
    graph = (BED.format(d=d, vol=vol, fo=d - 4)
             + "[bed];[0:a]aformat=channel_layouts=stereo[a0];[bed]aformat=channel_layouts=stereo,"
             "aresample=44100[bd];[a0][bd]amix=inputs=2:normalize=0:duration=first[out]")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(audio_in), "-filter_complex", graph,
                    "-map", "[out]", "-c:a", "aac", "-b:a", "160k", str(out)], check=True)
    print(f"[intro] nature bed under the opening, silent from {end:.1f}s")
    return out


def build_items(imgs, W, H, intro_end, xfade):
    """Timeline items for the opening pictures, spread evenly over [0, intro_end]."""
    n = len(imgs)
    seg = (intro_end + xfade) / n
    atmos = Atmosphere(W, H, intro_end + xfade)
    motions = ["in", "right", "in", "left", "out"]
    items = []
    for i, img in enumerate(imgs):
        vstart = 0.0 if i == 0 else i * seg - xfade
        items.append({"vstart": vstart, "img": img, "motion": motions[i % len(motions)]})
    for it in items:
        it["make"] = (lambda p, m, t0: lambda d: IntroScene(p, W, H, d, m, atmos, t0))(
            it["img"], it["motion"], it["vstart"])
    return items
