"""ASS subtitles in the reference styles:
  * captions: Montserrat ExtraBold, white with shadow; key words on a WHITE HIGHLIGHT BOX
  * headline (hook): Lora serif, white, key words in GOLD  (*marked* words)
  * year counter on maps: big gold serif digits at the top
  * verse card: Arabic (Amiri) + Albanian translation (Lora italic)
Line breaks are done here (not by libass) so a highlighted phrase is never split.
"""
import re

GOLD = "&H67B8E0&"   # #E0B867 in ASS BGR

# "default" = Hira look; "ebabil" = identity of the first video (Viti i Elefantit): every caption is a whole
# sentence in a rounded dark-plum pill with a thin light border, white Montserrat; titles in gold Montserrat.
LOOK = "default"
EB_GOLD = "&H6AC4F0&"      # #F0C46A
EB_PILL = "&H2E1A22&"      # #221A2E (BGR)
EB_EDGE = "&H8A6E7A&"      # #7A6E8A
_FONT_FILE = None


def _font_file():
    global _FONT_FILE
    if _FONT_FILE is None:
        from pathlib import Path
        _FONT_FILE = str(Path(__file__).resolve().parent.parent / "fonts" / "Montserrat-Variable.ttf")
    return _FONT_FILE


def _text_w(text, size):
    """Width in pixels of a caption line in Montserrat Bold (for the pill behind it)."""
    try:
        from PIL import ImageFont
        f = ImageFont.truetype(_font_file(), size)
        try:
            f.set_variation_by_name("Bold")
        except Exception:
            pass
        return f.getlength(text) * 0.66   # libass draws a font a bit smaller than its nominal size
    except Exception:
        return len(text) * size * 0.56


def _pill(x0, y0, w, h, r):
    """ASS drawing of a rounded rectangle (origin top-left)."""
    r = min(r, h / 2, w / 2)
    k = r * 0.45
    return (f"m {r:.0f} 0 l {w - r:.0f} 0 b {w - k:.0f} 0 {w:.0f} {k:.0f} {w:.0f} {r:.0f} "
            f"l {w:.0f} {h - r:.0f} b {w:.0f} {h - k:.0f} {w - k:.0f} {h:.0f} {w - r:.0f} {h:.0f} "
            f"l {r:.0f} {h:.0f} b {k:.0f} {h:.0f} 0 {h - k:.0f} 0 {h - r:.0f} "
            f"l 0 {r:.0f} b 0 {k:.0f} {k:.0f} 0 {r:.0f} 0")


def _t(s):
    s = max(0.0, s)
    return f"{int(s // 3600)}:{int(s % 3600 // 60):02d}:{s % 60:05.2f}"


def _esc(s):
    return s.replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ").strip()


def _norm(w):
    return re.sub(r"[^\wëçË]", "", w.lower())


def _wrap(tokens, max_chars):
    """tokens: list of (text, is_highlight_group). Returns lines of tokens."""
    lines, cur, n = [], [], 0
    for tok in tokens:
        L = len(tok[0]) + (1 if cur else 0)
        if cur and n + L > max_chars:
            lines.append(cur); cur, n = [], 0; L = len(tok[0])
        cur.append(tok); n += L
    if cur:
        lines.append(cur)
    return lines


def _caption_text(words, highlight, max_chars):
    """Group the highlighted phrase into one unbreakable token."""
    hl = [_norm(w) for w in highlight.split()] if highlight else []
    toks, i = [], 0
    while i < len(words):
        if hl and [_norm(w) for w in words[i:i + len(hl)]] == hl:
            toks.append((" ".join(words[i:i + len(hl)]), True)); i += len(hl)
        else:
            toks.append((words[i], False)); i += 1
    out = []
    for line in _wrap(toks, max_chars):
        parts = []
        for text, is_hl in line:
            parts.append("{\\rHL}" + _esc(text) + "{\\rCap}" if is_hl else _esc(text))
        out.append(" ".join(parts))
    return "\\N".join(out)


def headline_markup(text, max_chars=18):
    """'*gold words*' → gold colour, wrapped into balanced lines (gold phrases never split)."""
    toks = re.findall(r"\*[^*]+\*|\S+", _esc(text).replace(" / ", " "))
    lines = _wrap([(t, False) for t in toks], max_chars)
    out = "\\N".join(" ".join(t for t, _ in ln) for ln in lines)
    return re.sub(r"\*(.+?)\*", lambda m: "{\\c" + GOLD + "\\fscx106\\fscy106}" + m.group(1) + "{\\r}", out)


def build(path, W, H, scenes, fonts, channel_name, total):
    """scenes: dicts with start, end, words[{w,start,end}], highlight, headline, year, verse, kind."""
    vertical = H > W
    cap = int(W * (0.066 if vertical else 0.034))
    head = int(W * (0.088 if vertical else 0.05))
    year = int(W * (0.11 if vertical else 0.07))
    ar = int(W * (0.13 if vertical else 0.08))   # Amiri has very tall line metrics: it draws small for its size
    tr = int(W * (0.054 if vertical else 0.032))
    tag = int(W * (0.026 if vertical else 0.016))
    mlr = int(W * 0.08)
    cap_v = int(H * (0.25 if vertical else 0.09))
    max_chars = 24 if vertical else 46
    box = max(8, cap // 7)

    hdr = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{fonts['caption']},{cap},&H00FFFFFF,&H000000FF,&H00000000,&H78000000,-1,0,0,0,100,100,0,0,1,0,{max(3, cap // 18)},{1 if vertical else 2},{mlr},{mlr},{cap_v},1
Style: HL,{fonts['caption']},{cap},&H00121212,&H000000FF,&H00FFFFFF,&H00FFFFFF,-1,0,0,0,100,100,0,0,3,{box},0,{1 if vertical else 2},{mlr},{mlr},{cap_v},1
Style: Head,{fonts['serif']},{head},&H00F4F1EA,&H000000FF,&H00000000,&H8C000000,-1,0,0,0,100,100,0,0,1,0,{max(3, head // 20)},8,{mlr},{mlr},{int(H * (0.13 if vertical else 0.09))},1
Style: Year,{fonts['serif']},{year},&H0067B8E0,&H000000FF,&H00000000,&H8C000000,-1,0,0,0,100,100,6,0,1,0,3,8,{mlr},{mlr},{int(H * (0.07 if vertical else 0.05))},1
Style: Arabic,{fonts['arabic']},{ar},&H00F2FAFF,&H000000FF,&H00101010,&H78000000,0,0,0,0,100,100,0,0,1,2,3,5,{mlr},{mlr},0,178
Style: Trans,{fonts['serif']},{tr},&H00F4F1EA,&H000000FF,&H00101010,&H78000000,0,-1,0,0,100,100,0,0,1,1.5,2,8,{mlr},{mlr},{int(H * 0.56)},1
Style: Tag,{fonts['caption']},{tag},&H50FFFFFF,&H000000FF,&H00000000,&H00000000,-1,0,0,0,100,100,2,0,1,0,0,9,{int(W*0.04)},{int(W*0.04)},{int(H*0.03)},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    if LOOK == "ebabil":   # Montserrat everywhere, gold titles, no shadows (flat look)
        cap = int(W * (0.06 if vertical else 0.034))
        max_chars = 30 if vertical else 66
        hdr = hdr.replace(f"Style: Cap,{fonts['caption']},{int(W * (0.066 if vertical else 0.034))},&H00FFFFFF,&H000000FF,&H00000000,&H78000000,-1,0,0,0,100,100,0,0,1,0,{max(3, int(W * (0.066 if vertical else 0.034)) // 18)}",
                          f"Style: Cap,Montserrat Bold,{cap},&H00FFFFFF,&H000000FF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,0,0")
        hdr = hdr.replace(f"Style: Head,{fonts['serif']},{head},&H00F4F1EA", f"Style: Head,{fonts['caption']},{head},&H006AC4F0")
        hdr = hdr.replace(f"Style: Year,{fonts['serif']},{year},&H0067B8E0", f"Style: Year,{fonts['caption']},{year},&H006AC4F0")
    ev = [f"Dialogue: 0,{_t(0)},{_t(total)},Tag,,0,0,0,,{_esc(channel_name).upper()}"]
    for sc in scenes:
        s, e = sc["start"], sc["end"]
        if sc.get("chapter_card"):   # numbered chapter header + progress segments (long videos)
            idx, n, title = sc["chapter_card"]
            bar_w, gap, bar_h = int(W * 0.42), int(W * 0.008), max(4, int(H * 0.006))
            seg = (bar_w - gap * (n - 1)) / n
            x0, y0 = (W - bar_w) // 2, int(H * 0.04)
            for k in range(n):
                col = (EB_GOLD if LOOK == "ebabil" else GOLD) if k <= idx else "&HFFFFFF&"
                x = int(x0 + k * (seg + gap))
                ev.append(f"Dialogue: 1,{_t(s)},{_t(e)},Tag,,0,0,0,,{{\\an7\\pos({x},{y0})\\bord0\\shad0"
                          f"\\1c{col}\\1a{'&H00&' if k <= idx else '&H90&'}\\fad(400,300)\\p1}}"
                          f"m 0 0 l {int(seg)} 0 l {int(seg)} {bar_h} l 0 {bar_h}{{\\p0}}")
            ev.append(f"Dialogue: 2,{_t(s)},{_t(e)},Year,,0,0,0,,{{\\fad(400,300)\\pos({W // 2},{int(H * 0.065)})\\an8\\fscx80\\fscy80}}"
                      f"{idx + 1:02d}")
            ev.append(f"Dialogue: 2,{_t(s + 0.15)},{_t(e)},Head,,0,0,0,,{{\\fad(400,300)\\an8\\fscx72\\fscy72\\pos({W // 2},{int(H * 0.065 + year * 0.95)})}}"
                      f"{headline_markup(title, 34)}")
            continue
        if sc.get("message"):     # "Mesazh për ty": one sentence at a time, big, in the middle of the screen
            words = re.sub(r"\*([^*]+)\*", lambda m: " ".join(f"*{w}*" for w in m.group(1).split()),
                           re.sub(r"\*([.,:?!]+)", r"\1*", sc["message"]))   # the full stop stays with its word
            txt = headline_markup(words, 14)
            longest = max(len(re.sub(r"\{[^}]*\}", "", ln)) for ln in txt.split("\\N"))
            size = int(min(W * 0.135, W * 0.84 / (0.50 * longest)))
            txt = txt.replace("{\\c" + GOLD + "\\fscx106\\fscy106}", "{\\c&H00DCFF&}").replace("{\\r}", "{\\c&HFFFFFF&}")
            ev.append(f"Dialogue: 2,{_t(s)},{_t(e + sc.get('hold', 0.4))},Head,,0,0,0,,{{\\an5\\pos({W // 2},{int(H * 0.44)})"
                      f"\\fad({0 if s <= 0 else 180},120)\\fn{fonts['caption']}\\fs{size}\\c&HFFFFFF&\\3c&H000000&\\bord{max(4, size // 22)}\\shad4}}{txt}")
            continue
        if sc.get("headline") and vertical:   # the hook: there from the first frame (no fade-in), big and easy to read
            words = re.sub(r"\*([^*]+)\*", lambda m: " ".join(f"*{w}*" for w in m.group(1).split()), sc["headline"].upper())
            hook = headline_markup(words, 12 if len(sc["headline"]) < 34 else 15)
            longest = max(len(re.sub(r"\{[^}]*\}", "", ln)) for ln in hook.split("\\N"))
            size = int(min(W * 0.15, W * 0.86 / (0.53 * longest)))      # as big as the longest line allows
            hook = hook.replace("{\\c" + GOLD, "{\\c&H00DCFF&").replace("{\\r}", "{\\c&HFFFFFF&\\fscx100\\fscy100}")
            ev.append(f"Dialogue: 2,{_t(0)},{_t(e + 0.2)},Head,,0,0,0,,{{\\fad(0,200)\\fn{fonts['caption']}\\fs{size}\\c&HFFFFFF&"
                      f"\\3c&H000000&\\bord{max(5, size // 16)}\\shad4}}{hook}")
        elif sc.get("headline"):
            ev.append(f"Dialogue: 2,{_t(s)},{_t(e + 0.2)},Head,,0,0,0,,{{\\fad(350,250)}}{headline_markup(sc['headline'], 17 if vertical else 34)}")
        if sc.get("year"):
            ev.append(f"Dialogue: 2,{_t(s + 0.2)},{_t(e + 0.2)},Year,,0,0,0,,{{\\fad(300,250)}}{_esc(str(sc['year']))}")
        if sc.get("verse"):
            v = sc["verse"]
            # size the Arabic to the verse: short verses big, long verses smaller, never above the top of the frame
            fs, ar_lines = ar, None
            for _ in range(8):
                chars = max(10, int((22 if vertical else 46) * ar / fs))
                ar_lines = _wrap([(w, False) for w in _esc(v["arabic"]).split()], chars)
                if len(ar_lines) * fs * 1.02 <= H * (0.34 if vertical else 0.36):
                    break
                fs = int(fs * 0.9)
            ar_txt = "\\N".join(" ".join(t for t, _ in ln) for ln in ar_lines)
            ev.append(f"Dialogue: 2,{_t(s)},{_t(e + 0.3)},Arabic,,0,0,0,,{{\\fad(200,250)\\an2\\fs{fs}\\pos({W//2},{int(H*(0.47 if vertical else 0.44))})}}{ar_txt}")
            tr_lines = _wrap([(w, False) for w in _esc(v["albanian"]).split()], 30 if vertical else 64)
            trans = "\\N".join(" ".join(t for t, _ in ln) for ln in tr_lines)
            ev.append(f"Dialogue: 2,{_t(s)},{_t(e + 0.3)},Trans,,0,0,0,,{{\\fad(200,250)}}“{trans}”"
                      f"\\N{{\\i0\\fs{int(tr*0.75)}\\c{GOLD}}}{_esc(v.get('ref') or v['surah_name'] + ' ' + str(v['surah']) + ':' + str(v['ayah']))}")
            continue  # the verse is on screen, no running captions
        words = sc["words"]
        if not words:
            continue
        # caption chunks: whole sentence pieces of ~2 lines
        per = 7 if vertical else 12
        hl = [_norm(x) for x in sc.get("highlight", "").split()]
        locked = set()  # word indexes inside the highlight phrase: never break there
        if hl:
            nw = [_norm(w["w"]) for w in words]
            for k in range(len(nw) - len(hl) + 1):
                if nw[k:k + len(hl)] == hl:
                    locked.update(range(k, k + len(hl) - 1))
        chunks, cur = [], []
        for j, w in enumerate(words):
            cur.append(w)
            if j in locked:
                continue
            brk = r"[.!?;:,]$" if LOOK == "ebabil" else r"[.!?;:]$"   # ebabil: one sentence piece per pill
            if len(cur) >= (14 if LOOK == "ebabil" and not vertical else per) or (len(cur) >= 3 and re.search(brk, w["w"])):
                chunks.append(cur); cur = []
        if cur:
            if chunks and len(cur) <= 3:
                chunks[-1] += cur
            else:
                chunks.append(cur)
        for i, ch in enumerate(chunks):
            st = ch[0]["start"]
            en = chunks[i + 1][0]["start"] if i + 1 < len(chunks) else max(ch[-1]["end"] + 0.35, e)
            if LOOK == "ebabil":
                lines = _wrap([(_esc(w["w"]), False) for w in ch], max_chars)
                lines = [" ".join(t for t, _ in ln) for ln in lines]
                lh = cap * 1.25
                padx, pady = cap * 0.62, cap * 0.28
                bw = max(_text_w(ln, cap) for ln in lines) + 2 * padx
                bh = lh * len(lines) + 2 * pady - (lh - cap * 1.05)
                bx, by = (W - bw) / 2, H - cap_v - bh + pady * 0.6
                e2 = 2
                ev.append(f"Dialogue: 2,{_t(st)},{_t(en)},Tag,,0,0,0,,{{\\an7\\pos({bx - e2:.0f},{by - e2:.0f})\\bord0\\shad0"
                          f"\\1c{EB_EDGE}\\1a&H50&\\fad(90,60)\\p1}}{_pill(0, 0, bw + 2 * e2, bh + 2 * e2, cap * 0.5 + e2)}{{\\p0}}")
                ev.append(f"Dialogue: 2,{_t(st)},{_t(en)},Tag,,0,0,0,,{{\\an7\\pos({bx:.0f},{by:.0f})\\bord0\\shad0"
                          f"\\1c{EB_PILL}\\1a&H0C&\\fad(90,60)\\p1}}{_pill(0, 0, bw, bh, cap * 0.5)}{{\\p0}}")
                ev.append(f"Dialogue: 3,{_t(st)},{_t(en)},Cap,,0,0,0,,{{\\an8\\pos({W // 2},{by + pady:.0f})\\fad(90,60)}}" + "\\N".join(lines))
                continue
            txt = _caption_text([w["w"] for w in ch], sc.get("highlight", ""), max_chars)
            ev.append(f"Dialogue: 3,{_t(st)},{_t(en)},Cap,,0,0,0,,{{\\fad(90,60)}}{txt}")
    with open(path, "w", encoding="utf-8") as f:
        f.write(hdr + "\n".join(ev) + "\n")
