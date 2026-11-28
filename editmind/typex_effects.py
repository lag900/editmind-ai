"""TypeX animated typography effects (spec 30010477 item 6, 30048207).

Every effect emits real ASS override markup that libass renders; Arabic is
animated at WORD boundaries only - never per character - so connected
letterforms can never break (items: cluster-aware animation). Latin-only
effects may animate per letter.

Timings are in centiseconds, ASS convention.
"""
from __future__ import annotations

import re

_WORD = re.compile(r"\S+", re.UNICODE)
_LATIN = re.compile(r"^[A-Za-z0-9_+()#./-]+$")


def _cs(seconds: float) -> str:
    t = max(0.0, seconds)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def dialogue(start: float, end: float, text: str, style: str = "TypeX",
             layer: int = 0, effect: str = "") -> str:
    return (f"Dialogue: {layer},{_cs(start)},{_cs(end)},{style},,0,0,0,"
            f"{effect},{text}")


def word_reveal(text: str, dur: float, *, lang: str = "ar") -> str:
    """Word-by-word reveal via karaoke sweeps at word boundaries (items
    10/17: smooth word reveal, Arabic cluster-aware)."""
    words = _WORD.findall(text)
    if not words:
        return text
    per = max(10, int(dur * 100 / len(words)))
    return "".join(f"{{\\kf{per}}}{w} " for w in words).strip()


def letter_reveal(text: str, dur: float) -> str:
    """Letter-by-letter reveal - LATIN words only. Arabic words are kept as
    whole-word sweeps so letterforms stay connected (30010477 item 6)."""
    words = _WORD.findall(text)
    if not words:
        return text
    latin_chars = sum(len(w) for w in words if _LATIN.match(w))
    n_ar = sum(1 for w in words if not _LATIN.match(w))
    total = max(1, latin_chars + n_ar)
    per = max(5, int(dur * 100 / total))
    out = []
    for w in words:
        if _LATIN.match(w):
            out.append("".join(f"{{\\kf{per}}}{c}" for c in w))
        else:
            out.append(f"{{\\kf{per}}}{w}")
    return " ".join(out)


def typewriter(text: str, dur: float) -> str:
    """Typewriter: letter reveal for code/Latin, word sweep for Arabic."""
    return letter_reveal(text, dur)


def keyword_highlight(text: str, keywords: list[str], color: str,
                      *, pulse: bool = True) -> str:
    """Animated keyword highlight (30048207 item 8): colour + scale pulse."""
    out = text
    for kw in sorted(keywords, key=len, reverse=True):
        if not kw:
            continue
        tag = f"{{\\c{color}&}}"
        if pulse:
            tag = ("{\\t(0,120,\\fscx115\\fscy115)\\t(120,260,"
                   "\\fscx100\\fscy100)" + tag)
        repl = tag + kw + "{\\c}{\\fscx100\\fscy100}"
        out = re.sub(f"(?<!\\S){re.escape(kw)}(?!\\S)", lambda m, r=repl: r, out)
    return out


def pop(dur: float = 0.35) -> str:
    return ("{\\fscx30\\fscy30\\t(0," + str(int(dur * 500)) +
            ",\\fscx110\\fscy110)\\t(" + str(int(dur * 500)) + "," +
            str(int(dur * 1000)) + ",\\fscx100\\fscy100)}")


def smooth_scale(pct: int = 106, dur: float = 1.2) -> str:
    ms = int(dur * 1000)
    return ("{\\fscx100\\fscy100\\t(0," + f"{ms},\\fscx{pct}\\fscy{pct}" + ")}")


def bounce(dur: float = 0.5) -> str:
    ms = int(dur * 1000)
    return ("{\\fscx60\\fscy140\\t(0," + f"{int(ms*0.5)},\\fscx108\\fscy94)"
            + "\\t(" + f"{int(ms*0.5)},{ms},\\fscx100\\fscy100)" + "}")


def fade_in(ms: int = 180) -> str:
    return f"{{\\fad({ms},0)}}"


def glow(color: str = "&H0000E5FF", blur: float = 6.0) -> str:
    """Glow layer - render the same text on a lower layer with blur."""
    return f"{{\\blur{blur}\\bord0\\shad0\\c{color}&}}"


def kinetic_words(text: str, dur: float, *, lang: str = "ar") -> str:
    """Kinetic typography: per-word karaoke + size pulse, word-granular so
    Arabic stays connected (items 9/17)."""
    words = _WORD.findall(text)
    if not words:
        return text
    per = max(10, int(dur * 100 / len(words)))
    return "".join(
        f"{{\\kf{per}\\t(0,{per * 10},\\fscx118\\fscy118)"
        f"\\t({per * 10},{per * 20},\\fscx100\\fscy100)}}{w} "
        for w in words).strip()


def mask_reveal(play_res: tuple[int, int], dur: float, *,
                direction: str = "ltr") -> str:
    """Mask/clip reveal of the whole line (item: mask reveal)."""
    w, h = play_res
    ms = int(dur * 1000)
    if direction == "ltr":
        return ("{\\clip(0,0,0," + str(h) + ")\\t(0," + str(ms) +
                ",\\clip(0,0," + str(w) + "," + str(h) + "))}")
    return ("{\\clip(" + str(w) + ",0," + str(w) + "," + str(h) + ")\\t(0,"
            + str(ms) + ",\\clip(0,0," + str(w) + "," + str(h) + "))}")


def number_counter(start_val: float, end_val: float, dur: float, *,
                   fmt: str = "{:,.0f}", fps: int = 15, prefix: str = "",
                   suffix: str = "", suffix_font: str = "",
                   style: str = "TypeX", start_t: float = 0.0) -> list[str]:
    """Animated numerical counter as real dialogue frames (item 13).
    suffix_font: when the suffix is Arabic (or any script the counter font
    lacks), wrap it in an \\fn override so libass never glyph-falls-back
    to DejaVu - the pairing is explicit."""
    frames = max(2, int(dur * fps))
    if suffix_font and suffix:
        suffix = "{\\fn" + suffix_font + "}" + suffix
    events = []
    for i in range(frames):
        # ease-out cubic so the count decelerates like a pro counter
        p = i / (frames - 1)
        eased = 1 - (1 - p) ** 3
        val = start_val + (end_val - start_val) * eased
        t0 = start_t + i * dur / frames
        events.append(dialogue(t0, t0 + dur / frames * 1.05,
                               prefix + fmt.format(val) + suffix, style))
    return events


def lower_third(name: str, role: str, *, accent: str = "&H0000D7FF") -> str:
    """Professional lower third: name line + smaller accent role line
    (30048207 item 12). Sizes relative to the style's base size."""
    return ("{\\fad(150,150)}" + name +
            "\\N{\\fs55\\c" + accent + "&}" + role + "{\\c}{\\fs100}")


CODE_KEYWORDS = {"def", "class", "return", "if", "else", "for", "while",
                 "import", "from", "new", "public", "private", "static",
                 "void", "int", "var", "const", "let", "function"}
CODE_COLORS = {"keyword": "&H00FF7B72", "string": "&H0079C0FF",
               "number": "&H0056FF56", "comment": "&H008B949E",
               "default": "&H00E6EDF3"}


def syntax_highlight(code: str, *, mono_font: str = "JetBrains Mono") -> str:
    """Programming syntax highlighting (item 15), token-level colouring."""
    def colour(tok: str) -> str:
        if tok in CODE_KEYWORDS:
            return "{\\c" + CODE_COLORS["keyword"] + "&}" + tok + "{\\c}"
        if re.fullmatch(r"\d+(\.\d+)?", tok):
            return "{\\c" + CODE_COLORS["number"] + "&}" + tok + "{\\c}"
        if tok.startswith(("\"", "'")):
            return "{\\c" + CODE_COLORS["string"] + "&}" + tok + "{\\c}"
        return tok
    tokens = re.split(r"(\s+)", code)
    highlighted = "".join(colour(t) if not t.isspace() else t
                          for t in tokens)
    return "{\\fn" + mono_font + "}" + highlighted + "{\\fn}"


def behind_subject() -> int:
    """Layer policy for text behind/in front of subjects (item 14): the
    ChromaX person matte decides occlusion; TypeX just publishes the layer
    convention - captions layer 2 (in front), background titles layer 0
    (behind the matte composite)."""
    return 0
