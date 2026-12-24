"""Seamless nature LOOP VIDEOS for the recitations (owner's rule: moving video, never still pictures).
Clips come from Pexels (free licence, no attribution needed) and are downloaded at render time only, so no
stock file is ever stored in the public repo. Each clip becomes a seamless 1080p loop: a 20 s piece s is
cut to s[2:20] with its last 2 s cross-faded into s[0:2], so the last frame flows into the first.
No people: clips whose Pexels description names a person are skipped."""
import os
import random
import re
import subprocess
from pathlib import Path

import requests

DAY = ["tropical waterfall jungle", "desert oasis palm trees", "green forest stream", "turquoise lagoon",
       "flower meadow wind", "mountain lake reflection", "river valley green", "clouds over green valley",
       "rain on leaves", "sea waves clear water"]
NIGHT = ["milky way stars timelapse", "bioluminescent waves", "moon over sea night", "starry sky desert night",
         "night sky stars mountains", "moonlight lake"]
PEOPLE = re.compile(r"\b(man|men|woman|women|girl|boy|people|person|child|kid|couple|family|hand|hands|tourist|"
                    r"town|city|village|street|road|car|boat|building|house|hiker|surfer|swimmer|lady|guy|friends|bride|model|face|portrait|selfie|crowd|walking|dancing)\b")


def _dur(p):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                 str(p)], capture_output=True, text=True, check=True).stdout.strip())


def _search(query, key, page=1):
    r = requests.get("https://api.pexels.com/videos/search", headers={"Authorization": key}, timeout=60,
                     params={"query": query, "orientation": "landscape", "size": "large", "per_page": 15,
                             "page": page})
    r.raise_for_status()
    return r.json().get("videos", [])


def _best_file(v, W):
    files = [f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4" and (f.get("width") or 0) >= min(W, 1920)
             and (f.get("width") or 0) <= 4096 and (f.get("height") or 1) < (f.get("width") or 0)]
    return min(files, key=lambda f: f["width"]) if files else None


UA = {"User-Agent": "ImaniShqip/1.0 (https://github.com/shukollih-bit/imani-auto)"}
FREE = re.compile(r"^(cc0|public domain|pd|cc-zero)", re.I)


def _commons(query, rnd):
    """Wikimedia Commons videos that are CC0 / public domain (no attribution, free for YouTube)."""
    r = requests.get("https://commons.wikimedia.org/w/api.php", headers=UA, timeout=60, params={
        "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": 40,
        "gsrsearch": f"{query} filetype:video", "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata|mediatype", "iiextmetadatafilter": "LicenseShortName|ImageDescription"})
    r.raise_for_status()
    out = []
    for p in (r.json().get("query", {}).get("pages", {}) or {}).values():
        ii = (p.get("imageinfo") or [{}])[0]
        lic = ((ii.get("extmetadata") or {}).get("LicenseShortName") or {}).get("value", "")
        desc = ((ii.get("extmetadata") or {}).get("ImageDescription") or {}).get("value", "")
        if not FREE.search(lic.strip()) or (ii.get("width") or 0) < 1280 or (ii.get("duration") or 30) < 12:
            continue
        out.append({"id": f"c{p['pageid']}", "url": p["title"] + " " + re.sub("<[^>]+>", " ", desc),
                    "link": ii["url"], "duration": ii.get("duration") or 30, "licence": lic})
    rnd.shuffle(out)
    return out


def _pixabay(query, key, rnd):
    """Pixabay videos (Pixabay Content License: free for YouTube, no attribution)."""
    r = requests.get("https://pixabay.com/api/videos/", timeout=60, params={
        "key": key, "q": query, "video_type": "film", "per_page": 30, "safesearch": "true", "page": rnd.randint(1, 2)})
    r.raise_for_status()
    out = []
    for h in r.json().get("hits", []):
        v = (h.get("videos") or {})
        f = v.get("large") if (v.get("large") or {}).get("width", 0) >= 1920 else v.get("medium")
        if not f or not f.get("url") or (f.get("width") or 0) < 1280:
            continue
        out.append({"id": f"p{h['id']}", "url": h.get("pageURL", "") + " " + h.get("tags", ""), "link": f["url"],
                    "duration": h.get("duration") or 0, "licence": "Pixabay Content License"})
    return out


def make_loops(n, work, W=1920, H=1080, night=False, seed=0, used=None):
    """Return n paths of seamless loop mp4s (W x H, 30 fps, no audio).
    Source: Pexels if PEXELS_API_KEY is set, else Wikimedia Commons CC0 / public-domain videos."""
    key = os.environ.get("PEXELS_API_KEY")
    pix = os.environ.get("PIXABAY_API_KEY")
    work = Path(work); work.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(seed)
    queries = (NIGHT + DAY[:4]) if night else DAY[:]
    rnd.shuffle(queries)
    used = set(used or [])
    out, tried = [], 0
    for q in queries * 2:
        if len(out) >= n:
            break
        try:
            vids = (_search(q, key, page=rnd.randint(1, 2)) if key else
                    _pixabay(q, pix, rnd) if pix else _commons(q.replace(" timelapse", ""), rnd))
        except Exception as e:
            print(f"[loops] search '{q}' failed: {e}"); continue
        rnd.shuffle(vids)
        for v in vids:
            desc = (v.get("url", "") + " " + " ".join(t if isinstance(t, str) else "" for t in v.get("tags", []))).lower()
            if v["id"] in used or PEOPLE.search(re.sub(r"[-_]", " ", desc)) or (v.get("duration") or 0) < 12:
                continue
            f = _best_file(v, W) if key else {"link": v["link"]}
            if not f:
                continue
            tried += 1
            raw, loop = work / f"pex_{v['id']}.mp4", work / f"loop_{v['id']}.mp4"
            try:
                with requests.get(f["link"], stream=True, timeout=300, headers=UA) as r:
                    r.raise_for_status()
                    with open(raw, "wb") as fh:
                        for ch in r.iter_content(1 << 16):
                            fh.write(ch)
                d = _dur(raw)
                start = max(0.0, d / 2 - 10) if d > 22 else 0.0
                L, X = min(20.0, d - start), 2.0
                vf = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps=30,setsar=1,format=yuv420p"
                fc = (f"[0:v]trim=start={start:.2f}:duration={L:.2f},setpts=PTS-STARTPTS,{vf},split[a][b];"
                      f"[a]trim=start={X}:end={L:.2f},setpts=PTS-STARTPTS[m];[b]trim=start=0:end={X},setpts=PTS-STARTPTS[h];"
                      f"[m][h]xfade=transition=fade:duration={X}:offset={L - 2 * X:.2f}[v]")
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-filter_complex", fc, "-map", "[v]",
                                "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", str(loop)], check=True)
                raw.unlink(missing_ok=True)
                used.add(v["id"])
                out.append(loop)
                print(f"[loops] {len(out)}/{n}: {'Pexels' if key else v.get('licence', '')} {v['id']} ({q}) {v.get('url', '')[:120]}")
                import time as _t; _t.sleep(0 if (key or pix) else 5)   # Wikimedia asks for slow downloads
                break   # one clip per query: variety
            except Exception as e:
                print(f"[loops] clip {v['id']} failed: {e}")
                raw.unlink(missing_ok=True)
    if len(out) < n:
        raise RuntimeError(f"only {len(out)} of {n} loop videos found - not making a recitation with still pictures")
    return out
