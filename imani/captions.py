"""ASS subtitles in the reference styles:
  * captions: Montserrat ExtraBold, white with shadow; key words on a WHITE HIGHLIGHT BOX
  * headline (hook): Lora serif, white, key words in GOLD  (*marked* words)
  * year counter on maps: big gold serif digits at the top
  * verse card: Arabic (Amiri) + Albanian translation (Lora italic)
Line breaks are done here (not by libass) so a highlighted phrase is never split.
"""
import re

GOLD = "&H67B8E0&"   # #E0B867 in ASS BGR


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
    ar = int(W * (0.07 if vertical else 0.042))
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
Style: Arabic,{fonts['arabic']},{ar},&H00E6F2FA,&H000000FF,&H00101010,&H8C000000,0,0,0,0,100,100,0,0,1,1,3,5,{mlr},{mlr},0,178
Style: Trans,{fonts['serif']},{tr},&H00F4F1EA,&H000000FF,&H00000000,&H8C000000,0,-1,0,0,100,100,0,0,1,0,2,8,{mlr},{mlr},{int(H * 0.56)},1
Style: Tag,{fonts['caption']},{tag},&H50FFFFFF,&H000000FF,&H00000000,&H00000000,-1,0,0,0,100,100,2,0,1,0,0,9,{int(W*0.04)},{int(W*0.04)},{int(H*0.03)},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = [f"Dialogue: 0,{_t(0)},{_t(total)},Tag,,0,0,0,,{_esc(channel_name).upper()}"]
    for sc in scenes:
        s, e = sc["start"], sc["end"]
        if sc.get("chapter_card"):   # numbered chapter header + progress segments (long videos)
            idx, n, title = sc["chapter_card"]
            bar_w, gap, bar_h = int(W * 0.42), int(W * 0.008), max(4, int(H * 0.006))
            seg = (bar_w - gap * (n - 1)) / n
            x0, y0 = (W - bar_w) // 2, int(H * 0.04)
            for k in range(n):
                col = GOLD if k <= idx else "&HFFFFFF&"
                x = int(x0 + k * (seg + gap))
                ev.append(f"Dialogue: 1,{_t(s)},{_t(e)},Tag,,0,0,0,,{{\\an7\\pos({x},{y0})\\bord0\\shad0"
                          f"\\1c{col}\\1a{'&H00&' if k <= idx else '&H90&'}\\fad(400,300)\\p1}}"
                          f"m 0 0 l {int(seg)} 0 l {int(seg)} {bar_h} l 0 {bar_h}{{\\p0}}")
            ev.append(f"Dialogue: 2,{_t(s)},{_t(e)},Year,,0,0,0,,{{\\fad(400,300)\\pos({W // 2},{int(H * 0.065)})\\an8\\fscx80\\fscy80}}"
                      f"{idx + 1:02d}")
            ev.append(f"Dialogue: 2,{_t(s + 0.15)},{_t(e)},Head,,0,0,0,,{{\\fad(400,300)\\an8\\fscx72\\fscy72\\pos({W // 2},{int(H * 0.065 + year * 0.95)})}}"
                      f"{headline_markup(title, 34)}")
            continue
        if sc.get("headline"):
            ev.append(f"Dialogue: 2,{_t(s)},{_t(e + 0.2)},Head,,0,0,0,,{{\\fad(350,250)}}{headline_markup(sc['headline'], 17 if vertical else 34)}")
        if sc.get("year"):
            ev.append(f"Dialogue: 2,{_t(s + 0.2)},{_t(e + 0.2)},Year,,0,0,0,,{{\\fad(300,250)}}{_esc(str(sc['year']))}")
        if sc.get("verse"):
            v = sc["verse"]
            ar_lines = _wrap([(w, False) for w in _esc(v["arabic"]).split()], 34 if vertical else 70)
            ar_txt = "\\N".join(" ".join(t for t, _ in ln) for ln in ar_lines)
            ev.append(f"Dialogue: 2,{_t(s)},{_t(e + 0.3)},Arabic,,0,0,0,,{{\\fad(500,300)\\an2\\pos({W//2},{int(H*(0.47 if vertical else 0.42))})}}{ar_txt}")
            tr_lines = _wrap([(w, False) for w in _esc(v["albanian"]).split()], 30 if vertical else 64)
            trans = "\\N".join(" ".join(t for t, _ in ln) for ln in tr_lines)
            ev.append(f"Dialogue: 2,{_t(s + 0.4)},{_t(e + 0.3)},Trans,,0,0,0,,{{\\fad(500,300)}}“{trans}”"
                      f"\\N{{\\i0\\fs{int(tr*0.75)}\\c{GOLD}}}{_esc(v['surah_name'])} {v['surah']}:{v['ayah']}")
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
            if len(cur) >= per or (len(cur) >= 3 and re.search(r"[.!?;:]$", w["w"])):
                chunks.append(cur); cur = []
        if cur:
            if chunks and len(cur) <= 3:
                chunks[-1] += cur
            else:
                chunks.append(cur)
        for i, ch in enumerate(chunks):
            st = ch[0]["start"]
            en = chunks[i + 1][0]["start"] if i + 1 < len(chunks) else max(ch[-1]["end"] + 0.35, e)
            txt = _caption_text([w["w"] for w in ch], sc.get("highlight", ""), max_chars)
            ev.append(f"Dialogue: 3,{_t(st)},{_t(en)},Cap,,0,0,0,,{{\\fad(90,60)}}{txt}")
    with open(path, "w", encoding="utf-8") as f:
        f.write(hdr + "\n".join(ev) + "\n")
