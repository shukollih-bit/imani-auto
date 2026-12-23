#!/usr/bin/env python3
"""Make seamless nature loops for the recitations with Google Veo (GOOGLE_API_KEY, billed to the Google Cloud
credits). Each Veo clip (8 s, 720p, no people, no sound) becomes a 6 s seamless loop upscaled to 1080p:
the clip's last 2 s cross-fade into its first 2 s, so the loop's last frame flows into its first.

usage: veo_loops.py PROMPTS.json OUT_DIR LIBRARY.json COUNT
PROMPTS.json: [{"id": "oasis_dawn", "category": "oasis", "night": false, "prompt": "..."}]  (ids already in the
library are skipped; COUNT caps how many new clips are paid for in one run)."""
import json, os, subprocess, sys, time
from pathlib import Path
import requests

KEY = os.environ["GOOGLE_API_KEY"]
BASE = "https://generativelanguage.googleapis.com/v1beta/"
H = {"x-goog-api-key": KEY}
STYLE = (", slow gentle continuous camera drift, calm, cinematic, photorealistic, vivid natural colours, "
         "clear air, no people, no animals in focus, no text, no logos, seamless ambient loop")

prompts, out_dir, lib_path, count = json.load(open(sys.argv[1])), Path(sys.argv[2]), Path(sys.argv[3]), int(sys.argv[4])
out_dir.mkdir(parents=True, exist_ok=True)
lib = json.loads(lib_path.read_text()) if lib_path.exists() else {
    "_about": "Seamless 1080p nature loops made with Google Veo for the recitations (own content, no licence limits).",
    "loops": []}
have = {x["id"] for x in lib["loops"]}


def veo_models():
    r = requests.get(BASE + "models?pageSize=1000", headers=H, timeout=60)
    r.raise_for_status()
    ms = [m["name"].split("/", 1)[1] for m in r.json().get("models", [])
          if "veo" in m["name"] and "predictLongRunning" in m.get("supportedGenerationMethods", [])]
    # cheapest first: fast/lite before full models, newest version first
    return sorted(ms, key=lambda n: (0 if ("lite" in n or "fast" in n) else 1, [-ord(c) for c in n]))


MODELS = veo_models()
print("Veo models:", MODELS, flush=True)
if not MODELS:
    sys.exit("this key has no Veo model")


def make_clip(prompt, path):
    errs = []
    for model in MODELS[:3]:
        params = {"aspectRatio": "16:9", "durationSeconds": 8, "personGeneration": "dont_allow", "resolution": "720p"}
        for attempt in range(2):
            r = requests.post(f"{BASE}models/{model}:predictLongRunning", headers=H, timeout=120,
                              json={"instances": [{"prompt": prompt}], "parameters": params})
            if r.status_code == 400 and "resolution" in r.text:
                params.pop("resolution"); continue
            break
        if not r.ok:
            errs.append(f"{model}: {r.status_code} {r.text[:200]}"); continue
        op = r.json()["name"]
        for _ in range(120):
            time.sleep(10)
            o = requests.get(BASE + op, headers=H, timeout=60).json()
            if o.get("done"):
                break
        else:
            errs.append(f"{model}: timed out"); continue
        if "error" in o:
            errs.append(f"{model}: {o['error']}"); continue
        samples = (o.get("response", {}).get("generateVideoResponse", {}) or {}).get("generatedSamples") or []
        if not samples:
            errs.append(f"{model}: no video (filtered) {str(o)[:200]}"); continue
        uri = samples[0]["video"]["uri"]
        v = requests.get(uri, headers=H, timeout=300, allow_redirects=True)
        v.raise_for_status()
        path.write_bytes(v.content)
        return model
    raise RuntimeError(" | ".join(errs))


def dur(p):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                                capture_output=True, text=True, check=True).stdout.strip())


made = 0
for it in prompts:
    if made >= count:
        break
    lid = f"veo_{it['id']}"
    if lid in have:
        continue
    raw, out = out_dir / f"{lid}.raw.mp4", out_dir / f"{lid}.mp4"
    try:
        model = make_clip(it["prompt"] + STYLE, raw)
        L, X = dur(raw), 2.0
        vf = "scale=1920:1080:flags=lanczos:force_original_aspect_ratio=increase,crop=1920:1080,fps=30,setsar=1,unsharp=5:5:0.6,format=yuv420p"
        fc = (f"[0:v]{vf},split[a][b];[a]trim=start={X}:end={L:.2f},setpts=PTS-STARTPTS[main];"
              f"[b]trim=start=0:end={X},setpts=PTS-STARTPTS[head];"
              f"[main][head]xfade=transition=fade:duration={X}:offset={L - 2 * X:.2f}[v]")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-filter_complex", fc, "-map", "[v]", "-an",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-movflags", "+faststart", str(out)], check=True)
        raw.unlink()
        lib["loops"].append({"id": lid, "file": out.name, "category": it["category"], "night": it.get("night", False),
                             "title": it["prompt"][:80], "source": "veo", "model": model,
                             "licence": "Own content made with Google Veo", "seconds": round(dur(out), 2)})
        lib_path.write_text(json.dumps(lib, ensure_ascii=False, indent=1) + "\n")
        made += 1
        print(f"OK   {lid} ({model})", flush=True)
    except Exception as e:
        print(f"FAIL {lid}: {str(e)[:400]}", flush=True)
print(f"{made} new Veo loops; library has {len(lib['loops'])}")
