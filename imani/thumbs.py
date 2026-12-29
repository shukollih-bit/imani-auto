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


def make_punchy_thumbnail(bg_image, out_jpg, arabic_name, parts, fonts):
    """Long videos. Many viewers read only the picture, so it says everything itself: parts = (question or lead-in,
    the need in huge yellow letters, what to do in a red strip). The person stands on the right; arabic_name is the
    surah's name in Arabic ("" for history videos)."""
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
    shade = 0.26 + 0.74 * np.clip((x - 0.42) / 0.30, 0, 1) ** 1.2        # dark only behind the words
    img = np.clip((img * 1.10 + 4) * shade[None, :, None], 0, 255).astype(np.uint8)
    prepared, ass = Path(out_jpg).with_suffix(".bg.png"), Path(out_jpg).with_suffix(".ass")
    cv2.imwrite(str(prepared), img)
    lead, need, act = (_esc(p) for p in parts)

    def fit(txt, width, cap):          # Montserrat capitals: about 0.45 of the size per letter
        return int(min(cap, width / (0.45 * max(1, len(txt)))))

    lines = [need]
    if len(need) > 11 and " " in need:      # two lines, cut where the halves are most equal
        ws = need.split()
        cut = min(range(1, len(ws)), key=lambda i: max(len(" ".join(ws[:i])), len(" ".join(ws[i:]))))
        lines = [" ".join(ws[:cut]), " ".join(ws[cut:])]
    big = min(fit(ln, 770, 232 if len(lines) == 2 else 330) for ln in lines)
    s1, s3 = fit(lead, 740, 128), fit(act, 1150, 104)
    y = 168 if arabic_name else 100
    rows = [f"Dialogue: 1,0:00:00.00,0:00:05.00,Lead,,0,0,0,,{{\\an4\\pos(48,{y})\\fs{s1}}}{lead}"]
    mid = y + s1 * 0.40
    space = (585 - mid) / len(lines)
    for k, ln in enumerate(lines):
        rows.append(f"Dialogue: 1,0:00:00.00,0:00:05.00,Need,,0,0,0,,{{\\an4\\pos(44,{int(mid + space * (k + 0.5))})\\fs{big}}}{ln}")
    rows.append(f"Dialogue: 2,0:00:00.00,0:00:05.00,Act,,0,0,0,,{{\\an4\\pos(62,645)\\fs{s3}}}{act}")
    if arabic_name:
        rows.append(f"Dialogue: 1,0:00:00.00,0:00:05.00,Ar,,0,0,0,,{{\\an4\\pos(52,66)}}{arabic_name}")
    ass.write_text(f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Ar,{fonts['arabic']},138,&H00FFFFFF,&H000000FF,&H00000000,&H78000000,0,0,0,0,100,100,0,0,1,2,2,4,0,0,0,1
Style: Lead,{fonts['caption']},100,&H00FFFFFF,&H000000FF,&H00000000,&H78000000,-1,0,0,0,100,100,0,0,1,6,4,4,0,0,0,1
Style: Need,{fonts['caption']},200,&H0000DCFF,&H000000FF,&H00000000,&H78000000,-1,0,0,0,100,100,-2,0,1,8,5,4,0,0,0,1
Style: Act,{fonts['caption']},80,&H00FFFFFF,&H000000FF,&H001414D2,&H001414D2,-1,0,0,0,100,100,0,0,3,16,0,4,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""+"\n".join(rows)+"\n", encoding="utf-8")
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
