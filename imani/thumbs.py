"""Thumbnails in the reference styles.
  * Shorts (1080x1920): cinematic scene + Montserrat ExtraBold, key words on a white box
  * Long (1280x720): scene or map + Lora serif headline, key words in gold
`text` marks key words with *stars*.
"""
import re
import subprocess
from pathlib import Path

GOLD = "&H67B8E0&"


def _esc(s):
    return s.replace("\\", "").replace("{", "(").replace("}", ")").strip()


def _lines(text, max_chars):
    words, lines, cur = re.findall(r"\*[^*]+\*|\S+", text), [], ""
    for w in words:
        if cur and len(re.sub(r"\*", "", cur + " " + w)) > max_chars:
            lines.append(cur); cur = w
        else:
            cur = f"{cur} {w}".strip()
    return lines + ([cur] if cur else [])


def make_thumbnail(bg_image, out_jpg, text, fonts, vertical):
    W, H = (1080, 1920) if vertical else (1280, 720)
    ass_path = Path(out_jpg).with_suffix(".ass")
    text = _esc(text)
    if "*" not in text:  # no marked words → highlight the last two
        ws = text.split()
        text = " ".join(ws[:-2] + ["*" + " ".join(ws[-2:]) + "*"]) if len(ws) > 2 else f"*{text}*"

    if vertical:
        size = 150
        body = "\\N".join(_lines(text, 11))
        body = re.sub(r"\*(.+?)\*", lambda m: "{\\rHL}" + m.group(1).upper() + "{\\rBig}", body.upper() if False else body)
        style = (f"Style: Big,{fonts['caption']},{size},&H00FFFFFF,&H000000FF,&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,0,7,1,70,70,520,1\n"
                 f"Style: HL,{fonts['caption']},{size},&H00121212,&H000000FF,&H00FFFFFF,&H00FFFFFF,-1,0,0,0,100,100,0,0,3,20,0,1,70,70,520,1")
        dark = None
    else:
        size = 92
        body = "\\N".join(_lines(text, 20))
        body = re.sub(r"\*(.+?)\*", lambda m: "{\\c" + GOLD + "}" + m.group(1) + "{\\rBig}", body)
        style = (f"Style: Big,{fonts['serif']},{size},&H00F4F1EA,&H000000FF,&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,0,5,4,70,560,0,1\n"
                 f"Style: HL,{fonts['serif']},{size},&H0067B8E0,&H000000FF,&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,0,5,4,70,560,0,1")
        dark = None

    ass = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
{style}
Style: Tag,{fonts['caption']},{int(W*0.026)},&H40FFFFFF,&H000000FF,&H00000000,&H00000000,-1,0,0,0,100,100,2,0,1,0,0,9,40,40,30,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,0:00:05.00,Tag,,0,0,0,,IMANI
Dialogue: 1,0:00:00.00,0:00:05.00,Big,,0,0,0,,{body}
"""
    ass_path.write_text(ass, encoding="utf-8")
    import cv2
    import numpy as np
    img = cv2.imread(str(bg_image))
    sc = max(W / img.shape[1], H / img.shape[0])
    img = cv2.resize(img, (int(img.shape[1] * sc + 0.5), int(img.shape[0] * sc + 0.5)), interpolation=cv2.INTER_LANCZOS4)
    y0, x0 = (img.shape[0] - H) // 2, (img.shape[1] - W) // 2
    img = img[y0:y0 + H, x0:x0 + W]
    if vertical:   # darken the lower-middle where the text sits
        g = np.linspace(0, 1, H, dtype=np.float32)
        shade = 1 - 0.55 * np.clip(1 - np.abs(g - 0.68) / 0.3, 0, 1) ** 1.5
        shade = np.repeat(shade[:, None], W, axis=1)
    else:          # darken the left side, smooth fade to the right
        g = np.linspace(0, 1, W, dtype=np.float32)
        shade = 0.42 + 0.58 * np.clip((g - 0.25) / 0.45, 0, 1) ** 1.2
        shade = np.repeat(shade[None, :], H, axis=0)
    img = (img.astype(np.float32) * shade[..., None]).astype(np.uint8)
    prepared = Path(out_jpg).with_suffix(".bg.png")
    cv2.imwrite(str(prepared), img)
    a = str(ass_path).replace("\\", "/").replace(":", "\\:")
    fontsdir = Path(__file__).resolve().parent.parent / "fonts"
    vf = f"eq=contrast=1.08:saturation=1.1,subtitles='{a}':fontsdir='{fontsdir}'"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(prepared), "-frames:v", "1",
                    "-vf", vf, "-q:v", "3", str(out_jpg)], check=True)
    ass_path.unlink(missing_ok=True)
    prepared.unlink(missing_ok=True)
    return out_jpg
