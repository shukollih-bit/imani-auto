"""Compose the final video with ffmpeg: looped background + darkening + subtitles + voice."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def render(bg, audio, ass, out_mp4, W, H, seconds, ambience=None, ambience_volume=0.25):
    fontsdir = ROOT / "fonts"
    ass_arg = str(ass).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
    vf = (
        f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps=30,"
        f"eq=brightness=-0.12:saturation=0.85,"
        f"drawbox=x=0:y=0:w=iw:h=ih:color=black@0.25:t=fill,"
        f"subtitles='{ass_arg}':fontsdir='{fontsdir}'[v];"
        f"[1:a]apad=pad_dur=1.2,loudnorm=I=-15:TP=-1.5:LRA=11,aformat=channel_layouts=stereo"
    )
    total = seconds + 1.2
    if ambience:
        # ambience stays low and dips further while the voice speaks (sidechain ducking)
        vf += (
            ",asplit=2[voice][sc];"
            f"[2:a]aformat=channel_layouts=stereo,volume={ambience_volume},"
            f"afade=t=in:d=2,afade=t=out:st={max(0.0, total - 2):.2f}:d=2[amb0];"
            "[amb0][sc]sidechaincompress=threshold=0.03:ratio=3:attack=80:release=700[amb];"
            "[voice][amb]amix=inputs=2:normalize=0:duration=first[a]"
        )
    else:
        vf += "[a]"
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-stream_loop", "-1", "-i", str(bg),
        "-i", str(audio),
    ]
    if ambience:
        cmd += ["-stream_loop", "-1", "-i", str(ambience)]
    cmd += [
        "-filter_complex", vf,
        "-map", "[v]", "-map", "[a]",
        "-t", f"{total:.2f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
        "-movflags", "+faststart", str(out_mp4),
    ]
    subprocess.run(cmd, check=True)


def thumbnail(video, out_jpg, at=2.5):
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-ss", str(at), "-i", str(video), "-frames:v", "1", "-q:v", "2", str(out_jpg)],
        check=True,
    )


def concat_audio(parts, gap, out_mp3):
    """Join mp3 parts with `gap` seconds of silence between them."""
    inputs, labels = [], []
    for i, p in enumerate(parts):
        inputs += ["-i", str(p)]
    filt = []
    n = len(parts)
    for i in range(n):
        filt.append(f"[{i}:a]aresample=24000,aformat=channel_layouts=mono[a{i}]")
        labels.append(f"[a{i}]")
        if i < n - 1:
            filt.append(f"anullsrc=r=24000:cl=mono,atrim=0:{gap}[s{i}]")
            labels.append(f"[s{i}]")
    filt.append("".join(labels) + f"concat=n={len(labels)}:v=0:a=1[out]")
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(filt),
         "-map", "[out]", "-c:a", "libmp3lame", "-b:a", "128k", str(out_mp3)],
        check=True,
    )
