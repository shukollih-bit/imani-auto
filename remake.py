#!/usr/bin/env python3
"""Remake a finished video with the Speko voice and fresher colours, keeping its story and pictures.

  python remake.py --src dl/ --match hira --out out/

1. finds <src>/*<match>*/video.mp4 (+ metadata.json, thumbnail.jpg)
2. writes down what the old narrator says (faster-whisper, Albanian), sentence by sentence,
   and lets a text model fix spelling and names only (same sentences, same meaning)
3. reads every sentence again with the Speko voice (the only voice of the channel)
4. stretches each piece of the old picture to the new sentence's length, so the pictures
   and the burned-in captions stay with the words
5. colour: cooler and clearer, more saturated - no faded sunny / golden-hour look
6. writes out/<date>_remake_<name>/ (video.mp4, metadata.json, thumbnail.jpg) for upload.py
"""
import argparse
import datetime as dt
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from imani import tts  # noqa: E402

GRADE = ("colortemperature=temperature=7400:mix=0.55,"
         "eq=contrast=1.10:saturation=1.28:gamma=0.97,"
         "vibrance=intensity=0.25,unsharp=5:5:0.6")


def dur(p):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                 str(p)], capture_output=True, text=True, check=True).stdout.strip())


def transcribe(video, work):
    from faster_whisper import WhisperModel
    wav = work / "voice.wav"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-ac", "1", "-ar", "16000", str(wav)],
                   check=True)
    model = WhisperModel("medium", device="cpu", compute_type="int8")
    import wave
    import numpy as np
    with wave.open(str(wav)) as w:   # pass samples, not the file (avoids PyAV version problems)
        audio = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768.0
    segs, _ = model.transcribe(audio, language="sq", vad_filter=True, beam_size=5)
    out = [{"start": s.start, "end": s.end, "text": s.text.strip()} for s in segs if s.text.strip()]
    print(f"[remake] {len(out)} sentences heard")
    return out


def fix_spelling(segs, title):
    """Spelling, Albanian letters and names only - the same number of sentences, same meaning."""
    try:
        from imani.writer import _call_llm
        cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
        prompt = ("This is an automatic transcript of an Albanian narration for an Islamic history video titled "
                  f"'{title}'. Fix ONLY spelling, Albanian letters (ë, ç) and the spelling of names; do not add, "
                  "remove, merge or split sentences and do not change the meaning. Answer with JSON "
                  f'{{"sentences": [exactly {len(segs)} strings, in order]}}.\n\n'
                  + json.dumps([s["text"] for s in segs], ensure_ascii=False))
        fixed = _call_llm(cfg.get("script_model", "github:openai/gpt-4.1"), prompt).get("sentences")
        if isinstance(fixed, list) and len(fixed) == len(segs):
            for s, t in zip(segs, fixed):
                if isinstance(t, str) and t.strip():
                    s["text"] = t.strip()
            print("[remake] transcript spelling checked")
        else:
            print("[remake] spelling check gave a different number of sentences - kept the transcript as heard")
    except Exception as e:
        print(f"[remake] spelling check skipped: {e}")
    return segs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="dl")
    ap.add_argument("--match", required=True, help="part of the video folder name, e.g. hira")
    ap.add_argument("--out", default="out")
    ap.add_argument("--voice", default=None)
    args = ap.parse_args()
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    folder = next((p.parent for p in sorted(Path(args.src).rglob("video.mp4")) if args.match in p.parent.name), None)
    if folder is None:
        sys.exit(f"no video folder matching '{args.match}' in {args.src}")
    meta = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
    src = folder / "video.mp4"
    out_dir = Path(args.out) / f"{dt.date.today().isoformat()}_remake_{folder.name.split('_', 2)[-1]}"
    work = out_dir / "_work"
    work.mkdir(parents=True, exist_ok=True)
    total_old = dur(src)
    print(f"[remake] {meta['title']} ({total_old:.1f}s)")

    segs = fix_spelling(transcribe(src, work), meta["title"])
    if not segs:
        sys.exit("nothing was heard in the video")
    # piece boundaries in the old video: from the start of a sentence to the start of the next
    cuts = [0.0] + [s["start"] for s in segs[1:]] + [total_old]
    voice = args.voice or cfg.get("voice", "besnik")
    pieces, clips, t = [], [], 0.0
    lead = segs[0]["start"]   # the old silence before the first word is kept as it is
    for i, s in enumerate(segs):
        mp3 = work / f"v{i:03d}.mp3"
        tts.speak(s["text"], voice, cfg.get("voice_rate", "+0%"), mp3)
        new_len = dur(mp3) + 0.35 + (lead if i == 0 else 0)
        old_len = cuts[i + 1] - cuts[i]
        f = max(0.5, min(2.0, new_len / old_len))
        piece = work / f"p{i:03d}.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{cuts[i]:.3f}", "-to", f"{cuts[i + 1]:.3f}",
                        "-i", str(src), "-an", "-vf", f"setpts={f:.4f}*(PTS-STARTPTS),{GRADE},fps=30",
                        "-t", f"{new_len:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
                        "-pix_fmt", "yuv420p", str(piece)], check=True)
        pieces.append(piece)
        clips.append((mp3, t + (lead if i == 0 else 0)))
        t += dur(piece)
        print(f"[remake] {i + 1}/{len(segs)} old {old_len:.1f}s → new {new_len:.1f}s")

    lst = work / "list.txt"
    lst.write_text("".join(f"file '{p.resolve()}'\n" for p in pieces))
    silent = work / "silent.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-c", "copy", str(silent)], check=True)
    total = dur(silent)
    # the new voice, each sentence at its place; the channel's nasheed softly under it when there is one
    inputs, filt, labels = [], [], []
    for k, (mp3, at) in enumerate(clips):
        inputs += ["-i", str(mp3)]
        ms = int(at * 1000)
        filt.append(f"[{k + 1}:a]aresample=48000,aformat=channel_layouts=stereo,adelay={ms}|{ms}[a{k}]")
        labels.append(f"[a{k}]")
    n = len(clips)
    filt.append("".join(labels) + f"amix=inputs={n}:normalize=0:duration=longest,apad=whole_dur={total:.2f}[voice]")
    bed = ROOT / "sounds" / "nasheed.mp3"
    if bed.exists():
        inputs += ["-stream_loop", "-1", "-i", str(bed)]
        filt.append(f"[{n + 1}:a]volume=0.10,afade=t=out:st={max(0, total - 2):.2f}:d=2[bed];"
                    "[voice][bed]amix=inputs=2:normalize=0:duration=first,loudnorm=I=-15:TP=-1.5[a]")
    else:
        filt.append("[voice]loudnorm=I=-15:TP=-1.5[a]")
    script = work / "mix.filter"
    script.write_text(";".join(filt))
    video = out_dir / "video.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(silent), *inputs, "-filter_complex_script",
                    str(script), "-map", "0:v", "-map", "[a]", "-t", f"{total:.2f}", "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "160k", "-movflags", "+faststart", str(video)], check=True)
    meta = {**meta, "remake_of": folder.name, "style": "remake", "teaser": False}
    (out_dir / "metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    if (folder / "thumbnail.jpg").exists():   # same thumbnail, with the new colours
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(folder / "thumbnail.jpg"), "-vf",
                        GRADE.replace(",unsharp=5:5:0.6", ""), str(out_dir / "thumbnail.jpg")], check=True)
    (out_dir / "transcript.txt").write_text("\n".join(s["text"] for s in segs), encoding="utf-8")
    shutil.rmtree(work, ignore_errors=True)
    print(f"[remake] done → {video} ({total:.1f}s)")


if __name__ == "__main__":
    main()
