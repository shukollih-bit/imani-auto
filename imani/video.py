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


# Ebabil palette: luminance -> colour (RGB), taken from the first video (Viti i Elefantit)
EBABIL_STOPS = [(0.00, (17, 10, 27)), (0.24, (27, 17, 40)), (0.42, (46, 29, 70)), (0.60, (68, 44, 100)),
                (0.80, (96, 66, 132)), (0.94, (132, 98, 160)), (0.975, (236, 194, 118)), (1.00, (255, 246, 222))]


def _ebabil_lut():
    xs = np.array([x for x, _ in EBABIL_STOPS]) * 255
    lut = np.zeros((256, 1, 3), np.uint8)
    for ch, idx in ((0, 2), (1, 1), (2, 0)):      # BGR
        lut[:, 0, ch] = np.interp(np.arange(256), xs, [c[idx] for _, c in EBABIL_STOPS]).astype(np.uint8)
    return lut


EBABIL_LUT = _ebabil_lut()


def _grade(img, grade):
    """Colour mood: day = clean and neutral, night = cool blue, pastel = soft and airy."""
    if grade == "ebabil":   # every picture mapped onto the Ebabil purple-night-gold palette
        img = cv2.bilateralFilter(cv2.resize(img, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA), 9, 60, 9)
        img = cv2.resize(cv2.medianBlur(img, 5), None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)  # flat, no paper texture
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        # every picture spread over the whole palette by rank (dark pictures stay readable, bright ones never
        # turn the sky gold): the darkest part becomes the silhouettes, the brightest small part the moon/lights
        eq = cv2.equalizeHist(gray)
        gray = cv2.addWeighted(eq, 0.75, gray, 0.25, 0)
        gray = cv2.LUT(gray, np.clip(np.arange(256) * 0.93, 0, 255).astype(np.uint8))  # only real lights reach gold
        out = cv2.LUT(cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR), EBABIL_LUT)
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)   # lamps, windows, fire: keep them gold (the only accent)
        warm = cv2.inRange(hsv, (8, 110, 150), (40, 255, 255))
        warm = cv2.morphologyEx(warm, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        n, lab, st, _ = cv2.connectedComponentsWithStats(warm, 8)
        big = np.where(st[:, cv2.CC_STAT_AREA] > warm.size * 0.004)[0]   # a big warm area is sky, not a lamp
        for k in big[big > 0]:
            warm[lab == k] = 0
        warm = cv2.GaussianBlur(warm, (0, 0), 1.5)
        a = cv2.merge([warm] * 3)
        gold = np.full_like(out, (112, 192, 240))
        # moon and stars: small bright spots of the original stay cream / white
        lum = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        small = cv2.resize(lum, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)
        bg = cv2.resize(cv2.morphologyEx(small, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (41, 41))),
                        (lum.shape[1], lum.shape[0]))
        bright = cv2.bitwise_and(cv2.inRange(cv2.subtract(lum, bg), 18, 255), cv2.inRange(lum, max(140, int(np.percentile(lum, 97))), 255))  # spots brighter than around them
        bright = cv2.morphologyEx(bright, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))  # no thin edges
        n2, lab2, st2, _ = cv2.connectedComponentsWithStats(bright, 8)
        for k in np.where(st2[:, cv2.CC_STAT_AREA] > bright.size * 0.02)[0]:
            if k:
                bright[lab2 == k] = 0
        b = cv2.merge([cv2.GaussianBlur(bright, (0, 0), 1.2)] * 3)
        out = cv2.add(cv2.multiply(out, 255 - b, scale=1 / 255), cv2.multiply(np.full_like(out, (214, 240, 250)), b, scale=1 / 255))
        return cv2.add(cv2.multiply(out, 255 - a, scale=1 / 255), cv2.multiply(gold, a, scale=1 / 255))
    b, g, r = cv2.split(img)
    if grade == "night":
        img = cv2.merge([cv2.convertScaleAbs(b, alpha=1.06, beta=6), g, cv2.convertScaleAbs(r, alpha=0.9)])
        return cv2.convertScaleAbs(img, alpha=0.95, beta=-4)
    if grade == "pastel":
        img = cv2.convertScaleAbs(img, alpha=0.86, beta=30)            # lift shadows, softer contrast
        gray = cv2.cvtColor(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
        img = cv2.addWeighted(img, 0.85, gray, 0.15, 0)                 # a little less saturation
        b, g, r = cv2.split(img)
        return cv2.merge([cv2.convertScaleAbs(b, alpha=1.03), g, r])
    # day: neutral, slightly crisp, pull any yellow cast back
    img = cv2.merge([cv2.convertScaleAbs(b, alpha=1.03), g, cv2.convertScaleAbs(r, alpha=0.98)])
    return cv2.convertScaleAbs(img, alpha=1.04, beta=-3)


class ImageScene:
    """Ken Burns on a still: Shorts pan across the square image, 16:9 does a slow push/pan."""

    def __init__(self, path, W, H, duration, motion="in", dim=0.0, grade="day", zoom=0.08):
        self.W, self.H, self.dur = W, H, max(0.5, duration)
        img = cv2.imread(str(path))
        if img is None:
            img = np.full((1024, 1024, 3), 30, np.uint8)
        img = _grade(img, grade)
        if dim:
            img = cv2.convertScaleAbs(img, alpha=1 - dim)
        k = 1.12
        sc = max(W * k / img.shape[1], H * k / img.shape[0])
        img = cv2.resize(img, (int(img.shape[1] * sc), int(img.shape[0] * sc)), interpolation=cv2.INTER_LANCZOS4)
        blur = cv2.GaussianBlur(img, (0, 0), 1.2)
        self.img = cv2.addWeighted(img, 1.35, blur, -0.35, 0)  # light sharpen after upscaling
        self.motion, self.zoom = motion, zoom
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        d = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2)
        self.vign = (cv2.merge([np.clip(1.1 - 0.45 * d ** 2, 0.35, 1)] * 3) * 255).astype(np.uint8)

    def frame(self, t):
        p = ease(min(1.0, max(0.0, t / self.dur)))
        ih, iw = self.img.shape[:2]
        W, H = self.W, self.H
        if self.motion == "out":
            z = 1 + self.zoom - self.zoom * p
        else:
            z = 1.0 + self.zoom * p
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


class LoopScene:
    """A seamless loop video (already W x H, 30 fps) played over and over for the scene's duration."""

    def __init__(self, path, W, H, duration, dim=0.0, text_shade=0.0):
        self.shade = None
        if text_shade:   # the picture stays bright; only a soft shadow lies behind the text in the middle
            y, x = np.mgrid[0:H, 0:W].astype(np.float32)
            r = np.maximum(np.abs(x - W / 2) / (W * 0.40), np.abs(y - H * 0.44) / (H * 0.44))
            m = cv2.GaussianBlur(np.clip(1.25 - r, 0, 1), (0, 0), W / 24)
            m = 1 - dim - text_shade * np.clip(m / m.max(), 0, 1)
            self.shade, dim = cv2.merge([(m * 255).astype(np.uint8)] * 3), 0.0
        self.path, self.W, self.H, self.dur, self.dim = str(path), W, H, duration, dim
        self.cap = cv2.VideoCapture(self.path)
        self.n = max(1, int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT)))
        self.fps = self.cap.get(cv2.CAP_PROP_FPS) or FPS
        self.pos, self.last = -1, None

    def frame(self, t):
        idx = int(t * self.fps + 1e-6) % self.n
        if idx < self.pos or self.last is None and idx > 0:
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, idx); self.pos = idx - 1
        while self.pos < idx:
            ok, f = self.cap.read()
            if not ok:
                self.cap.release(); self.cap = cv2.VideoCapture(self.path); self.pos = -1; continue
            self.pos += 1; self.last = f
        f = self.last
        if f.shape[1] != self.W or f.shape[0] != self.H:
            f = cv2.resize(f, (self.W, self.H), interpolation=cv2.INTER_AREA)
        if self.shade is not None:
            return cv2.multiply(f, self.shade, scale=1 / 255)
        return cv2.convertScaleAbs(f, alpha=1 - self.dim) if self.dim else f


class Timeline:
    """scenes: list of dicts {start, end, make: callable(duration)->scene}"""

    def __init__(self, W, H, scenes, total, xfade=XFADE, fps=FPS):
        self.W, self.H, self.items, self.total = W, H, scenes, total
        self.xfade, self.fps = xfade, fps
        self.live = {}

    def _get(self, i):
        if i not in self.live:
            it = self.items[i]
            self.live[i] = it["make"](it["vend"] - it["vstart"])
            for k in [k for k in self.live if k < i - 1]:
                del self.live[k]
        return self.live[i]

    def frames(self):
        n = int(math.ceil(self.total * self.fps))
        idx = 0
        for fi in range(n):
            t = fi / self.fps
            while idx + 1 < len(self.items) and t >= self.items[idx + 1]["vstart"] + self.xfade:
                idx += 1
            cur = self.items[idx]
            f = self._get(idx).frame(t - cur["vstart"])
            nxt = idx + 1
            if nxt < len(self.items) and t >= self.items[nxt]["vstart"]:
                a = ease((t - self.items[nxt]["vstart"]) / self.xfade)
                g = self._get(nxt).frame(t - self.items[nxt]["vstart"])
                f = cv2.addWeighted(f, 1 - a, g, a, 0)
            yield f


def encode(timeline, audio, ass, out_mp4, ambience=None, ambience_volume=0.25, fontsdir=None):
    W, H, total = timeline.W, timeline.H, timeline.total
    ass_arg = str(ass).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
    fd = f":fontsdir='{fontsdir}'" if fontsdir else ""
    filt = (f"[0:v]subtitles='{ass_arg}'{fd},format=yuv420p[v];"
            f"[1:a]apad=pad_dur=2,loudnorm=I=-15:TP=-1.5:LRA=11,aformat=channel_layouts=stereo")
    if ambience:
        filt += (",asplit=2[voice][sc];"
                 # background always far under the voice: brought to a fixed low loudness first (about 20 LU
                 # under the narration, whatever the file's own level), then ducked further while someone speaks
                 f"[2:a]aformat=channel_layouts=stereo,loudnorm=I=-35:TP=-9:LRA=7,volume={ambience_volume},"
                 f"afade=t=in:d=3,afade=t=out:st={max(0.0, total - 3):.2f}:d=3[amb0];"
                 "[amb0][sc]sidechaincompress=threshold=0.02:ratio=6:attack=40:release=900[amb];"
                 "[voice][amb]amix=inputs=2:normalize=0:duration=first[a]")
    else:
        filt += "[a]"
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(timeline.fps), "-i", "-",
           "-i", str(audio)]
    if ambience:
        cmd += ["-stream_loop", "-1", "-i", str(ambience)]
    cmd += ["-filter_complex", filt, "-map", "[v]", "-map", "[a]", "-t", f"{total:.2f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-maxrate", "8M", "-bufsize", "16M",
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
