"""Frame engine: renders every scene (image or map) with camera motion, crossfades between
scenes, adds grain, and pipes frames straight into ffmpeg together with subtitles and audio."""
import math
import subprocess
from pathlib import Path

import cv2
import numpy as np

from .maps import MapScene, ease

FPS = 30
XFADE = 0.45  # seconds of crossfade between scenes


class ImageScene:
    """Ken Burns on a still: Shorts pan across the square image, 16:9 does a slow push/pan."""

    def __init__(self, path, W, H, duration, motion="in", dim=0.0):
        self.W, self.H, self.dur = W, H, max(0.5, duration)
        img = cv2.imread(str(path))
        if img is None:
            img = np.full((1024, 1024, 3), 30, np.uint8)
        # warm cinematic grade
        img = cv2.convertScaleAbs(img, alpha=1.06, beta=-6)
        b, g, r = cv2.split(img)
        img = cv2.merge([cv2.convertScaleAbs(b, alpha=0.92), g, cv2.convertScaleAbs(r, alpha=1.04)])
        if dim:
            img = cv2.convertScaleAbs(img, alpha=1 - dim)
        k = 1.12
        sc = max(W * k / img.shape[1], H * k / img.shape[0])
        img = cv2.resize(img, (int(img.shape[1] * sc), int(img.shape[0] * sc)), interpolation=cv2.INTER_LANCZOS4)
        blur = cv2.GaussianBlur(img, (0, 0), 1.2)
        self.img = cv2.addWeighted(img, 1.35, blur, -0.35, 0)  # light sharpen after upscaling
        self.motion = motion
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        d = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2)
        self.vign = (cv2.merge([np.clip(1.1 - 0.45 * d ** 2, 0.35, 1)] * 3) * 255).astype(np.uint8)

    def frame(self, t):
        p = ease(min(1.0, max(0.0, t / self.dur)))
        ih, iw = self.img.shape[:2]
        W, H = self.W, self.H
        if self.motion == "out":
            z = 1.08 - 0.08 * p
        else:
            z = 1.0 + 0.08 * p
        cw, ch = W / z, H / z                     # source window size
        maxx, maxy = iw - cw, ih - ch
        if self.motion == "left":
            x, y = maxx * (1 - p), maxy / 2
        elif self.motion == "right":
            x, y = maxx * p, maxy / 2
        else:
            x, y = maxx / 2, maxy / 2
        M = np.float32([[z, 0, -x * z], [0, z, -y * z]])
        f = cv2.warpAffine(self.img, M, (W, H), flags=cv2.INTER_LINEAR)
        return cv2.multiply(f, self.vign, scale=1 / 255)


class Timeline:
    """scenes: list of dicts {start, end, make: callable(duration)->scene}"""

    def __init__(self, W, H, scenes, total):
        self.W, self.H, self.items, self.total = W, H, scenes, total
        self.live = {}
        rng = np.random.default_rng(3)
        self.grain = [rng.integers(0, 14, (H, W, 1), dtype=np.uint8).repeat(3, axis=2) for _ in range(6)]

    def _get(self, i):
        if i not in self.live:
            it = self.items[i]
            self.live[i] = it["make"](it["vend"] - it["vstart"])
            for k in [k for k in self.live if k < i - 1]:
                del self.live[k]
        return self.live[i]

    def frames(self):
        n = int(math.ceil(self.total * FPS))
        idx = 0
        for fi in range(n):
            t = fi / FPS
            while idx + 1 < len(self.items) and t >= self.items[idx + 1]["vstart"] + XFADE:
                idx += 1
            cur = self.items[idx]
            f = self._get(idx).frame(t - cur["vstart"])
            nxt = idx + 1
            if nxt < len(self.items) and t >= self.items[nxt]["vstart"]:
                a = (t - self.items[nxt]["vstart"]) / XFADE
                g = self._get(nxt).frame(t - self.items[nxt]["vstart"])
                f = cv2.addWeighted(f, 1 - a, g, a, 0)
            f = cv2.subtract(cv2.add(f, self.grain[fi % 6]), 7)
            yield f


def encode(timeline, audio, ass, out_mp4, ambience=None, ambience_volume=0.25, fontsdir=None):
    W, H, total = timeline.W, timeline.H, timeline.total
    ass_arg = str(ass).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
    fd = f":fontsdir='{fontsdir}'" if fontsdir else ""
    filt = (f"[0:v]subtitles='{ass_arg}'{fd},format=yuv420p[v];"
            f"[1:a]apad=pad_dur=2,loudnorm=I=-15:TP=-1.5:LRA=11,aformat=channel_layouts=stereo")
    if ambience:
        filt += (",asplit=2[voice][sc];"
                 f"[2:a]aformat=channel_layouts=stereo,volume={ambience_volume},afade=t=in:d=2,"
                 f"afade=t=out:st={max(0.0, total - 2):.2f}:d=2[amb0];"
                 "[amb0][sc]sidechaincompress=threshold=0.03:ratio=3:attack=80:release=700[amb];"
                 "[voice][amb]amix=inputs=2:normalize=0:duration=first[a]")
    else:
        filt += "[a]"
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-i", str(audio)]
    if ambience:
        cmd += ["-stream_loop", "-1", "-i", str(ambience)]
    cmd += ["-filter_complex", filt, "-map", "[v]", "-map", "[a]", "-t", f"{total:.2f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-movflags", "+faststart", str(out_mp4)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for f in timeline.frames():
            proc.stdin.write(f.tobytes())
    finally:
        proc.stdin.close()
        proc.wait()
    if proc.returncode:
        raise RuntimeError("ffmpeg failed")
