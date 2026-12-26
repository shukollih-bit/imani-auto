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


def make_surah_thumbnail(bg_image, out_jpg, arabic_name, text, fonts):
    """Surah videos, like the channel's best one: bright picture with the person on the right, the surah's name in
    large golden Arabic and 2-5 big Albanian words on the left."""
    import cv2
    import numpy as np
    W, H = 1280, 720
    img = cv2.imread(str(bg_image))
    if img.shape[1] / img.shape[0] < 1.4:      # a square picture: on the right; behind the words only its soft colours
        P = 880
        img = cv2.resize(img, (P, P), interpolation=cv2.INTER_AREA if img.shape[0] > P else cv2.INTER_LANCZOS4)
        y0 = int((P - H) * 0.22)
        img = img[y0:y0 + H]
        edge = cv2.GaussianBlur(np.hstack([img[:, :W - P][:, ::-1], img]), (0, 0), 55).astype(np.float32)
        sharp = np.hstack([np.zeros((H, W - P, 3), np.uint8), img]).astype(np.float32)
        a = np.clip((np.arange(W, dtype=np.float32) - (W - P)) / 170, 0, 1)[None, :, None]
        a = a * a * (3 - 2 * a)
        img = sharp * a + edge * (1 - a)
    else:
        sc = max(W / img.shape[1], H / img.shape[0])
        img = cv2.resize(img, None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA if sc < 1 else cv2.INTER_LANCZOS4)
        y0, x0 = int((img.shape[0] - H) * 0.45), (img.shape[1] - W) // 2
        img = img[y0:y0 + H, x0:x0 + W]
    img = img.astype(np.float32)
    x = np.linspace(0, 1, W, dtype=np.float32)
    shade = 0.46 + 0.54 * np.clip((x - 0.38) / 0.34, 0, 1) ** 1.2        # dark only behind the words
    img = np.clip((img * 1.06 + 4) * shade[None, :, None], 0, 255).astype(np.uint8)
    prepared, ass = Path(out_jpg).with_suffix(".bg.png"), Path(out_jpg).with_suffix(".ass")
    cv2.imwrite(str(prepared), img)
    lines = _lines(_esc(text), 13)
    longest = max(len(re.sub(r"\*", "", ln)) for ln in lines)
    size = min(132, int(1260 / max(8, longest)), int(350 / len(lines)))
    body = re.sub(r"\*(.+?)\*", lambda m: "{\\c" + GOLD + "}" + m.group(1) + "{\\c&HFFFFFF&}", "\\N".join(lines))
    letters = len(re.sub(r"[\u064B-\u065F\u0670\u06D6-\u06ED\u0640]", "", arabic_name))
    ar_size = min(350, int(3150 / max(9, letters)))
    ass.write_text(f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Ar,{fonts['arabic']},{ar_size},&H008FD8F5,&H000000FF,&H00101820,&H78000000,0,0,0,0,100,100,0,0,1,3,3,5,0,0,0,1
Style: Sq,{fonts['caption']},{size},&H00FFFFFF,&H000000FF,&H00101010,&H78000000,-1,0,0,0,100,100,0,0,1,4,3,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,0:00:05.00,Ar,,0,0,0,,{{\\pos(400,195)}}{arabic_name}
Dialogue: 1,0:00:00.00,0:00:05.00,Sq,,0,0,0,,{{\\pos(400,510)}}{body}
""", encoding="utf-8")
    a = str(ass).replace("\\", "/").replace(":", "\\:")
    fontsdir = Path(__file__).resolve().parent.parent / "fonts"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(prepared), "-frames:v", "1", "-vf",
                    f"subtitles='{a}':fontsdir='{fontsdir}'", "-q:v", "2", str(out_jpg)], check=True)
    ass.unlink(missing_ok=True); prepared.unlink(missing_ok=True)
    return out_jpg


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
