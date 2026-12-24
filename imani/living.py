"""Turns ONE picture (Cloudflare) into a calm, seamless moving loop: the look of the channel's palm video.

The picture's depth is measured (Depth Anything V2 small, free, on the GitHub machine), then a camera glides
slowly from side to side: near grass moves more than far hills. Leaves, grass and water breathe a little, soft
specks of light drift by. Every movement returns exactly to where it started, so the loop has no visible seam.
"""
import subprocess
from pathlib import Path

import cv2
import numpy as np

SECONDS, FPS = 24, 24
DEPTH = ("onnx-community/depth-anything-v2-small", "onnx/model.onnx")


def depth_of(img):
    """0 = far, 1 = near."""
    h, w = img.shape[:2]
    try:
        import onnxruntime as ort
        from huggingface_hub import hf_hub_download
        net = ort.InferenceSession(hf_hub_download(*DEPTH), providers=["CPUExecutionProvider"])
        x = cv2.cvtColor(cv2.resize(img, (924, 518), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB).astype(np.float32) / 255
        x = (x - np.float32([0.485, 0.456, 0.406])) / np.float32([0.229, 0.224, 0.225])
        d = np.squeeze(net.run(None, {net.get_inputs()[0].name: x.transpose(2, 0, 1)[None]})[0])
        lo, hi = np.percentile(d, 1), np.percentile(d, 99)
        d = np.clip((d - lo) / max(1e-6, hi - lo), 0, 1).astype(np.float32)
        print("[living] depth measured")
    except Exception as e:
        print(f"[living] depth model unavailable ({str(e)[:160]}); simple depth used")
        d = np.clip((np.linspace(0, 1, 518, dtype=np.float32) - 0.45) / 0.55, 0, 1)[:, None].repeat(924, 1)
    d = cv2.dilate(d, np.ones((9, 9), np.uint8))          # near edges keep their own background strip
    d = cv2.GaussianBlur(d, (0, 0), 5)
    return cv2.resize(d, (w, h), interpolation=cv2.INTER_CUBIC)


def grade(img):
    """The palm video's colours: fresh deep greens, creamy highlights, a gentle glow; keeps the scene's own time of day."""
    f = img.astype(np.float32) / 255
    glow = cv2.resize(cv2.GaussianBlur(cv2.resize(f, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA), (0, 0), 14),
                      (img.shape[1], img.shape[0]))
    f = 1 - (1 - f) * (1 - 0.13 * glow)
    lum = f.mean(axis=2, keepdims=True)
    f = f + np.float32([-0.030, 0.006, 0.030]) * lum + np.float32([0.010, 0.004, -0.006]) * (1 - lum)
    return np.clip(f * 255, 0, 255).astype(np.uint8)


def make(picture, out, W=1920, H=1080, seed=0):
    src = cv2.imread(str(picture))
    if src is None:
        raise RuntimeError("no picture to animate")
    margin = 1.10
    s = max(W * margin / src.shape[1], H * margin / src.shape[0])
    if abs(s - 1) > 0.01:
        src = cv2.resize(src, None, fx=s, fy=s, interpolation=cv2.INTER_LANCZOS4 if s > 1 else cv2.INTER_AREA)
    ph, pw = int(H * margin), int(W * margin)
    y0 = int((src.shape[0] - ph) * 0.55); x0 = (src.shape[1] - pw) // 2
    src = grade(src[y0:y0 + ph, x0:x0 + pw])
    d = depth_of(src)
    rnd = np.random.default_rng(seed)
    gx, gy = np.meshgrid(np.arange(W, dtype=np.float32) + (pw - W) / 2, np.arange(H, dtype=np.float32) + (ph - H) / 2)
    # breathing: a few slow waves, only where there is fine detail (leaves, grass, water), never in the sky
    g = cv2.cvtColor(src, cv2.COLOR_BGR2GRAY).astype(np.float32)
    detail = cv2.GaussianBlur(np.abs(g - cv2.GaussianBlur(g, (0, 0), 3)), (0, 0), 18)
    detail = np.clip(detail / (np.percentile(detail, 85) + 1e-3), 0, 1) * np.clip(d * 1.6, 0.0, 1)
    detail = cv2.remap(detail, gx, gy, cv2.INTER_LINEAR)
    waves = []
    for _ in range(4):
        a = rnd.uniform(0, 2 * np.pi); k = float(2 * np.pi / rnd.uniform(170, 420))
        waves.append(((k * (float(np.cos(a)) * gx + float(np.sin(a)) * gy)).astype(np.float32) + float(rnd.uniform(0, 6.28)), int(rnd.integers(3, 8)), float(rnd.uniform(0.5, 1.0))))
    n = 34   # drifting specks of light
    sp = {"x": rnd.uniform(0, W, n), "y": rnd.uniform(H * 0.25, H, n), "r": rnd.uniform(1.6, 4.2, n),
          "ax": rnd.uniform(30, 110, n), "ay": rnd.uniform(20, 70, n), "p": rnd.uniform(0, 6.28, n),
          "k": rnd.integers(1, 3, n), "a": rnd.uniform(0.12, 0.42, n)}
    d0 = cv2.remap(d, gx, gy, cv2.INTER_LINEAR)
    N = SECONDS * FPS
    enc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS),
                            "-i", "-", "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
                            "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
    for i in range(N):
        ph_ = 2 * np.pi * i / N
        cam, lift = float(np.sin(ph_)), float(0.5 * (1 - np.cos(ph_)))
        reach = 14 + 58 * d0                                # px: far 14, near 72
        dn = cv2.remap(d, gx + cam * reach, gy, cv2.INTER_LINEAR)   # depth where the ray really lands
        reach = 14 + 58 * dn
        sway = sum(np.sin(ph + m * ph_) * a for ph, m, a in waves) * detail
        mx = gx + cam * reach + 1.5 * sway
        my = gy + lift * (4 + 14 * dn) - 6 + 0.9 * sway
        f = cv2.remap(src, mx.astype(np.float32), my.astype(np.float32), cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)
        light = np.zeros((H // 2, W // 2), np.uint8)
        for j in range(n):
            q = ph_ * sp["k"][j] + sp["p"][j]
            x, y = sp["x"][j] + sp["ax"][j] * np.sin(q) - cam * 30, sp["y"][j] + sp["ay"][j] * np.cos(q)
            v = sp["a"][j] * (0.55 + 0.45 * np.sin(2 * ph_ * sp["k"][j] + 3 * sp["p"][j]))
            cv2.circle(light, (int(x * 8), int(y * 8)), int(sp["r"][j] * 8), int(255 * max(0, v)), -1, cv2.LINE_AA, 4)
        light = cv2.resize(cv2.GaussianBlur(light, (0, 0), 2.2), (W, H))
        f = cv2.add(f, cv2.merge([cv2.convertScaleAbs(light, alpha=0.72), cv2.convertScaleAbs(light, alpha=0.92), light]))
        enc.stdin.write(f.tobytes())
    enc.stdin.close()
    if enc.wait():
        raise RuntimeError("the loop could not be encoded")
    print(f"[living] {SECONDS} s loop made from {Path(picture).name}")
    return Path(out)
