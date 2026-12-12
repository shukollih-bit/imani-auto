"""Albanian numbers for the voice: captions show "1461", the voice says
"një mijë e katërqind e gjashtëdhjetë e një"."""
import re

ONES = ["zero", "një", "dy", "tre", "katër", "pesë", "gjashtë", "shtatë", "tetë", "nëntë", "dhjetë",
        "njëmbëdhjetë", "dymbëdhjetë", "trembëdhjetë", "katërmbëdhjetë", "pesëmbëdhjetë",
        "gjashtëmbëdhjetë", "shtatëmbëdhjetë", "tetëmbëdhjetë", "nëntëmbëdhjetë"]
TENS = {20: "njëzet", 30: "tridhjetë", 40: "dyzet", 50: "pesëdhjetë", 60: "gjashtëdhjetë",
        70: "shtatëdhjetë", 80: "tetëdhjetë", 90: "nëntëdhjetë"}
HUNDREDS = {1: "njëqind", 2: "dyqind", 3: "treqind", 4: "katërqind", 5: "pesëqind", 6: "gjashtëqind",
            7: "shtatëqind", 8: "tetëqind", 9: "nëntëqind"}


def _below_1000(n):
    parts = []
    if n >= 100:
        parts.append(HUNDREDS[n // 100]); n %= 100
    if n >= 20:
        parts.append(TENS[n // 10 * 10]); n %= 10
    if n or not parts:
        parts.append(ONES[n])
    return " e ".join(parts)


def to_words(n):
    n = int(n)
    if n < 1000:
        return _below_1000(n)
    if n < 1_000_000:
        th, rest = divmod(n, 1000)
        head = "një mijë" if th == 1 else f"{_below_1000(th)} mijë"
        return head + (f" e {_below_1000(rest)}" if rest else "")
    return str(n)


def speakable(text):
    """Replace digit groups (1461, 1.500, 313) with Albanian words for TTS."""
    def rep(m):
        raw = m.group(0).replace(".", "").replace(",", "")
        return to_words(raw) if raw.isdigit() else m.group(0)
    return re.sub(r"\d{1,3}(?:[.,]\d{3})+|\d+", rep, text)


def spoken_len(token):
    """Rough spoken length of a caption token (for caption timing)."""
    return len(speakable(token))
