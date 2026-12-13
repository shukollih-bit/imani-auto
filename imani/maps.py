"""Documentary maps in the style of @ilmwell: dark teal satellite terrain, faint borders,
countries highlighted in gold, glowing place markers, animated gold routes, slow camera push.

Data (free, downloaded once, then cached in data/):
  * NASA Blue Marble Next Generation (public domain), tiles B1+C1+D1 → covers Spain to Indonesia
  * Natural Earth 1:50m country borders (public domain)
Without the data (offline demo) a synthetic terrain is used.
"""
import json
import math
import os
from pathlib import Path

import cv2
import numpy as np
import requests
from PIL import Image, ImageDraw, ImageFont

from .places import PLACES

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
BM_URL = "https://eoimages.gsfc.nasa.gov/images/imagerecords/73000/73751/world.topo.bathy.200407.3x21600x21600.{tile}.jpg"
NE_URL = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_50m_admin_0_countries.geojson"

PPD = 120                 # basemap pixels per degree (half of NASA's full resolution)
LON0, LON1 = -30.0, 135.0  # basemap coverage
LAT0, LAT1 = 72.0, -20.0
GOLD = (103, 184, 224)     # BGR of #E0B867


def _download(url, dest, tries=3):
    import time
    dest.parent.mkdir(parents=True, exist_ok=True)
    last = None
    for attempt in range(tries):
        print(f"[maps] downloading {url} (try {attempt + 1})")
        try:
            with requests.get(url, stream=True, timeout=(30, 300)) as r:
                r.raise_for_status()
                tmp = dest.with_suffix(".part")
                with open(tmp, "wb") as f:
                    for chunk in r.iter_content(1 << 20):
                        f.write(chunk)
                tmp.rename(dest)
                return
        except Exception as e:
            last = e
            time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"download failed: {last}")


NE_RASTERS = [  # public-domain Natural Earth shaded relief, used if NASA does not answer
    "https://naturalearth.s3.amazonaws.com/10m_raster/NE1_HR_LC_SR_W.zip",
    "https://naciscdn.org/naturalearth/10m/raster/NE1_HR_LC_SR_W.zip",
    "https://naturalearth.s3.amazonaws.com/50m_raster/NE1_50M_SR_W.zip",
    "https://naciscdn.org/naturalearth/50m/raster/NE1_50M_SR_W.zip",
]


def _save_basemap(img, ppd):
    out = DATA / "basemap.jpg"
    cv2.imwrite(str(out), grade(img), [cv2.IMWRITE_JPEG_QUALITY, 90])
    (DATA / "basemap.json").write_text(json.dumps({"ppd": ppd}))
    return out


def _from_nasa():
    parts = []
    for tile, lon_a in (("B1", -90), ("C1", 0), ("D1", 90)):
        src = DATA / f"bm_{tile}.jpg"
        if not src.exists():
            _download(BM_URL.format(tile=tile), src)
        im = cv2.imread(str(src), cv2.IMREAD_REDUCED_COLOR_2)  # 10800x10800, 120 px/deg
        if im is None:
            raise RuntimeError(f"could not read {src}")
        x0 = int(max(0, (LON0 - lon_a)) * PPD)
        x1 = int(min(90, (LON1 - lon_a)) * PPD)
        if x1 > x0:
            parts.append(im[int((90 - LAT0) * PPD):int((90 - LAT1) * PPD), x0:x1])
        del im
    out = _save_basemap(np.hstack(parts), PPD)
    for tile in ("B1", "C1", "D1"):
        (DATA / f"bm_{tile}.jpg").unlink(missing_ok=True)
    return out


def _from_natural_earth():
    import zipfile
    last = None
    for url in NE_RASTERS:
        z = DATA / url.rsplit("/", 1)[1]
        try:
            if not z.exists():
                _download(url, z)
            with zipfile.ZipFile(z) as zf:
                tif = next(n for n in zf.namelist() if n.lower().endswith((".tif", ".tiff")))
                zf.extract(tif, DATA)
            world = cv2.imread(str(DATA / tif), cv2.IMREAD_COLOR)
            if world is None:
                raise RuntimeError("could not read raster")
            ppd = world.shape[1] / 360.0
            crop = world[int((90 - LAT0) * ppd):int((90 - LAT1) * ppd),
                         int((LON0 + 180) * ppd):int((LON1 + 180) * ppd)]
            out = _save_basemap(crop, ppd)
            (DATA / tif).unlink(missing_ok=True)
            z.unlink(missing_ok=True)
            print(f"[maps] using Natural Earth relief ({ppd:.0f} px/degree)")
            return out
        except Exception as e:
            last = e
            print(f"[maps] {url} failed: {e}")
            z.unlink(missing_ok=True)
    raise RuntimeError(f"no map source reachable: {last}")


def build_basemap():
    """Make the graded basemap once (cached): NASA Blue Marble, else Natural Earth."""
    out = DATA / "basemap.jpg"
    if out.exists():
        return out
    try:
        return _from_nasa()
    except Exception as e:
        print(f"[maps] NASA not reachable ({e}); trying Natural Earth")
        return _from_natural_earth()


def grade(img):
    """Satellite colours → muted dark teal documentary look."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    gray3 = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    mix = cv2.addWeighted(img, 0.35, gray3, 0.65, 0)
    x = np.arange(256, dtype=np.float32) / 255
    curve = np.clip(x ** 1.15 * 0.9 + 0.02, 0, 1)
    lut_b = (np.clip(curve * 0.92 + 0.06, 0, 1) * 255).astype(np.uint8)
    lut_g = (np.clip(curve * 0.95 + 0.07, 0, 1) * 255).astype(np.uint8)
    lut_r = (np.clip(curve * 0.78 + 0.03, 0, 1) * 255).astype(np.uint8)
    b, g, r = cv2.split(mix)
    return cv2.merge([cv2.LUT(b, lut_b), cv2.LUT(g, lut_g), cv2.LUT(r, lut_r)])


class Basemap:
    def __init__(self):
        self.synthetic = False
        self.alias = {}
        path = DATA / "basemap.jpg"
        try:
            if not path.exists() and os.environ.get("IMANI_OFFLINE") != "1":
                build_basemap()
            self.img = cv2.imread(str(path)) if path.exists() else None
        except Exception as e:
            print(f"[maps] basemap unavailable ({e}); using synthetic terrain")
            self.img = None
        if self.img is None:
            self.img = self._synthetic()
            self.synthetic = True
        self.countries = self._countries()

    def _synthetic(self):
        w, h = int((LON1 - LON0) * 20), int((LAT0 - LAT1) * 20)
        rng = np.random.default_rng(7)
        n = np.zeros((h, w), np.float32)
        for s, a in ((4, 1.0), (16, 0.5), (64, 0.25)):
            small = rng.random((h // (w // s) + 2, s + 2)).astype(np.float32)
            n += cv2.resize(small, (w, h), interpolation=cv2.INTER_CUBIC) * a
        n = (n - n.min()) / (n.max() - n.min())
        land = (n > 0.45).astype(np.float32)
        shade = cv2.GaussianBlur(n, (0, 0), 3)
        img = np.zeros((h, w, 3), np.float32)
        img[..., 0] = 0.20 + 0.10 * shade
        img[..., 1] = (0.24 + 0.20 * shade) * land + 0.18 * (1 - land)
        img[..., 2] = (0.20 + 0.16 * shade) * land + 0.08 * (1 - land)
        big = cv2.resize((img * 255).astype(np.uint8), (int((LON1 - LON0) * PPD // 2), int((LAT0 - LAT1) * PPD // 2)))
        self.ppd = PPD // 2
        return big

    @property
    def scale(self):
        if hasattr(self, "ppd"):
            return self.ppd
        meta = DATA / "basemap.json"
        try:
            self.ppd = json.loads(meta.read_text())["ppd"]
        except Exception:
            self.ppd = PPD
        return self.ppd

    def _countries(self):
        path = DATA / "countries.geojson"
        if not path.exists() and os.environ.get("IMANI_OFFLINE") != "1":
            try:
                _download(NE_URL, path)
            except Exception as e:
                print(f"[maps] borders unavailable: {e}")
        if not path.exists():
            return {}
        gj = json.loads(path.read_text(encoding="utf-8"))
        out = {}
        self.alias = {}
        for f in gj["features"]:
            props = f["properties"]
            name = props.get("NAME") or props.get("ADMIN")
            geom = f["geometry"]
            polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
            out[name] = [np.array(p[0], np.float32) for p in polys]  # outer rings, (lon, lat)
            for alt in (name, props.get("ADMIN"), props.get("NAME_LONG"), props.get("NAME_EN")):
                if alt:
                    self.alias[alt.lower()] = name
        return out

    def px(self, lon, lat):
        return (lon - LON0) * self.scale, (LAT0 - lat) * self.scale


_FONT_CACHE = {}


def font(name, size):
    key = (name, size)
    if key not in _FONT_CACHE:
        cands = {
            "serif": ["Lora-Bold.ttf", "Lora-Variable.ttf", "Lora[wght].ttf", "DejaVuSerif-Bold.ttf"],
        }[name]
        for d in (ROOT / "fonts", Path("/usr/share/fonts")):
            for c in cands:
                hits = list(d.rglob(c)) if d.exists() else []
                if hits:
                    f = ImageFont.truetype(str(hits[0]), size)
                    try:
                        f.set_variation_by_name("Bold")
                    except Exception:
                        pass
                    _FONT_CACHE[key] = f
                    break
            if key in _FONT_CACHE:
                break
        else:
            _FONT_CACHE[key] = ImageFont.load_default()
    return _FONT_CACHE[key]


def _label_sprite(text, size):
    f = font("serif", size)
    l, t, r, b = f.getbbox(text)
    pad = size // 2
    im = Image.new("RGBA", (r - l + pad * 2, b - t + pad * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for dx, dy in ((2, 3), (0, 2)):
        d.text((pad - l + dx, pad - t + dy), text, font=f, fill=(0, 0, 0, 150))
    d.text((pad - l, pad - t), text, font=f, fill=(245, 240, 228, 255))
    a = np.array(im)
    bgr = cv2.cvtColor(a[..., :3], cv2.COLOR_RGB2BGR)
    return bgr, a[..., 3].astype(np.float32) / 255.0


def _blend(frame, sprite, alpha, x, y):
    h, w = alpha.shape
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(frame.shape[1], x + w), min(frame.shape[0], y + h)
    if x1 <= x0 or y1 <= y0:
        return
    sa = alpha[y0 - y:y1 - y, x0 - x:x1 - x][..., None]
    roi = frame[y0:y1, x0:x1].astype(np.float32)
    frame[y0:y1, x0:x1] = (roi * (1 - sa) + sprite[y0 - y:y1 - y, x0 - x:x1 - x] * sa).astype(np.uint8)


def ease(t):
    return t * t * (3 - 2 * t)


class MapScene:
    """One map shot. spec: {places:[keys], route:[keys], highlight:[countries], zoom: close|region|wide}"""

    SPANS = {"close": 5.0, "region": 14.0, "wide": 45.0}

    def __init__(self, base: Basemap, spec, W, H, duration):
        self.W, self.H, self.dur = W, H, max(0.5, duration)
        keys = [k for k in spec.get("places", []) if k in PLACES]
        route = [k for k in spec.get("route", []) if k in PLACES]
        keys = list(dict.fromkeys(keys + route)) or ["makkah"]
        pts = [PLACES[k] for k in keys]
        lats = [p[1] for p in pts]; lons = [p[2] for p in pts]
        clat, clon = (max(lats) + min(lats)) / 2, (max(lons) + min(lons)) / 2
        coslat = max(0.35, math.cos(math.radians(clat)))
        span_lon = max(self.SPANS.get(spec.get("zoom", "region"), 14.0),
                       (max(lons) - min(lons)) * 1.6 + 1.5,
                       (max(lats) - min(lats)) * 1.6 / coslat * W / H + 1.5)
        span_lat = span_lon * coslat * H / W
        # start view is 18% wider; camera pushes in to the final view
        k0 = 1.18
        s = base.scale
        cw_deg, ch_deg = span_lon * k0, span_lat * k0
        x0 = int((clon - cw_deg / 2 - LON0) * s); y0 = int((LAT0 - (clat + ch_deg / 2)) * s)
        x1 = int((clon + cw_deg / 2 - LON0) * s); y1 = int((LAT0 - (clat - ch_deg / 2)) * s)
        crop = self._safe_crop(base.img, x0, y0, x1, y1)
        # undo equirectangular stretch, then resize so the START view equals W*k0 pixels wide
        cw = int(W * k0); ch = int(H * k0)
        self.canvas = cv2.resize(crop, (cw, ch), interpolation=cv2.INTER_CUBIC)
        self.k0 = k0

        def to_canvas(lon, lat):
            u = (lon - (clon - cw_deg / 2)) / cw_deg * cw
            v = ((clat + ch_deg / 2) - lat) / ch_deg * ch
            return u, v

        def ring_px(ring):
            return np.stack(to_canvas(ring[:, 0], ring[:, 1]), axis=1).astype(np.int32)

        self.to_canvas = to_canvas
        # borders + gold highlights drawn on the canvas once
        hl = {base.alias.get(h.lower(), h) for h in spec.get("highlight", [])}
        overlay = self.canvas.copy()
        for name, rings in base.countries.items():
            for ring in rings:
                if (ring[:, 0].max() < clon - cw_deg or ring[:, 0].min() > clon + cw_deg or
                        ring[:, 1].max() < clat - ch_deg or ring[:, 1].min() > clat + ch_deg):
                    continue
                pts_c = ring_px(ring)
                if name in hl:
                    cv2.fillPoly(overlay, [pts_c], GOLD, cv2.LINE_AA)
                cv2.polylines(self.canvas, [pts_c], True, (120, 135, 125), 1, cv2.LINE_AA)
        if hl & set(base.countries):
            self.canvas = cv2.addWeighted(overlay, 0.42, self.canvas, 0.58, 0)
            for name in hl:
                for ring in base.countries.get(name, []):
                    cv2.polylines(self.canvas, [ring_px(ring)], True, GOLD, 2, cv2.LINE_AA)

        self.points = [(PLACES[k][0], *to_canvas(PLACES[k][2], PLACES[k][1])) for k in keys]
        self.route = [to_canvas(PLACES[k][2], PLACES[k][1]) for k in route]
        lsize = int(W * (0.034 if H > W else 0.02))
        self.labels = [_label_sprite(name, lsize) for name, _, _ in self.points]
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        d = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2)
        self.vign = (cv2.merge([np.clip(1.15 - 0.55 * d ** 2, 0.25, 1)] * 3) * 255).astype(np.uint8)

    @staticmethod
    def _safe_crop(img, x0, y0, x1, y1):
        H, W = img.shape[:2]
        pad = max(0, -x0, -y0, x1 - W, y1 - H)
        if pad:
            img = cv2.copyMakeBorder(img, pad, pad, pad, pad, cv2.BORDER_REFLECT)
            x0, x1, y0, y1 = x0 + pad, x1 + pad, y0 + pad, y1 + pad
        return img[y0:y1, x0:x1]

    def frame(self, t):
        p = ease(min(1.0, max(0.0, t / self.dur)))
        z = 1.0 / self.k0 + (1.0 - 1.0 / self.k0) * p   # whole canvas → final view (push in)
        cx, cy = self.canvas.shape[1] / 2, self.canvas.shape[0] / 2
        M = np.float32([[z, 0, self.W / 2 - z * cx], [0, z, self.H / 2 - z * cy]])
        f = cv2.warpAffine(self.canvas, M, (self.W, self.H), flags=cv2.INTER_LINEAR)
        tr = lambda u, v: (int(M[0, 0] * u + M[0, 2]), int(M[1, 1] * v + M[1, 2]))

        # animated route (gold, curved, drawn progressively)
        if len(self.route) >= 2:
            prog = min(1.0, max(0.0, (t / self.dur - 0.12) / 0.6))
            path = []
            for (ua, va), (ub, vb) in zip(self.route, self.route[1:]):
                mx, my = (ua + ub) / 2, (va + vb) / 2
                nx, ny = -(vb - va), (ub - ua)
                ctrl = (mx + nx * 0.18, my + ny * 0.18)
                for i in range(41):
                    s = i / 40
                    path.append(((1 - s) ** 2 * ua + 2 * (1 - s) * s * ctrl[0] + s * s * ub,
                                 (1 - s) ** 2 * va + 2 * (1 - s) * s * ctrl[1] + s * s * vb))
            n = max(2, int(len(path) * prog))
            seg = np.array([tr(u, v) for u, v in path[:n]], np.int32)
            th = max(3, self.W // 220)
            cv2.polylines(f, [seg], False, (40, 60, 70), th + 4, cv2.LINE_AA)
            cv2.polylines(f, [seg], False, GOLD, th, cv2.LINE_AA)
            if prog < 1:
                cv2.circle(f, tuple(seg[-1]), th * 2, (200, 235, 250), -1, cv2.LINE_AA)

        # place markers with a soft pulse + labels
        r = max(6, self.W // 120)
        pulse = 0.5 + 0.5 * math.sin(t * 3.0)
        for (name, u, v), (spr, alpha) in zip(self.points, self.labels):
            x, y = tr(u, v)
            cv2.circle(f, (x, y), int(r * (2.2 + pulse)), GOLD, 2, cv2.LINE_AA)
            cv2.circle(f, (x, y), r + 3, (25, 30, 30), -1, cv2.LINE_AA)
            cv2.circle(f, (x, y), r, GOLD, -1, cv2.LINE_AA)
            fade = min(1.0, t / 0.6)
            _blend(f, spr, alpha * fade, x + r * 2, y - alpha.shape[0] // 2)

        return cv2.multiply(f, self.vign, scale=1 / 255)
