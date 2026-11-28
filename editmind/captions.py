"""Caption generation with source->output timestamp remapping.

Captions are authored against *source* timestamps (from the transcript) and
must survive the rough cut: anything cut is dropped, anything partially cut
is clipped, and everything is remapped to output time via the Timeline.
Arabic text is passed through untouched; RTL shaping is a *rendering*
concern handled by libass at burn-in time (spec section 17), not something
we mangle in the text layer.
"""

from __future__ import annotations

from .timeline import Timeline
from .transcribe import Transcript

# Bidi control characters (invisible, safe in UTF-8 SRT)
RLE = "\u202b"  # right-to-left embedding
PDF = "\u202c"  # pop directional formatting

_ARABIC_RANGES = ((0x0600, 0x06FF), (0x0750, 0x077F), (0x08A0, 0x08FF),
                  (0xFB50, 0xFDFF), (0xFE70, 0xFEFF))


def _has_arabic(text: str) -> bool:
    return any(lo <= ord(c) <= hi for c in text for lo, hi in _ARABIC_RANGES)


def _has_latin(text: str) -> bool:
    return any(("a" <= c.lower() <= "z") for c in text)


def wrap_for_burn(text: str) -> str:
    """Wrap MIXED Arabic+Latin text in RLE..PDF for libass burn-in.

    Measured finding (2026-11-28, ffmpeg 4.4.2/libass, Noto Naskh Arabic):
    pure-Arabic cues render with correct RTL paragraph direction, but
    mixed Arabic-Latin cues render with an LTR base direction (first word
    lands leftmost) unless wrapped in RLE..PDF. RLM (U+200F) did NOT fix
    it; RLE..PDF did. Verified by visual frame inspection.
    Applied ONLY to burn-in text; stored SRT/VTT keep the original text.
    """
    if _has_arabic(text) and _has_latin(text):
        return RLE + text + PDF
    return text


def _fmt_srt(t: float) -> str:
    if t < 0:
        t = 0.0
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = int(t % 60)
    ms = int(round((t - int(t)) * 1000))
    if ms == 1000:  # rounding overflow
        s += 1
        ms = 0
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _fmt_vtt(t: float) -> str:
    return _fmt_srt(t).replace(",", ".")


MAX_CUE_CHARS = 42       # one comfortable reading line
MAX_CUE_SECONDS = 4.0    # reading speed guard
MAX_PAUSE_JOIN = 0.5     # a longer silence always starts a new cue


def _chunk_words(words: list[dict]) -> list[dict]:
    """Group remapped words into readable cues: a new cue starts when the
    line would exceed MAX_CUE_CHARS, the cue would run past
    MAX_CUE_SECONDS, or the speaker paused. Whisper segments are far too
    long to burn as-is (measured: one 84-char segment wrapped into a
    four-line wall on screen). Each cue keeps its per-word timings under
    "words" for word-by-word animation."""
    cues: list[dict] = []
    cur: list[dict] = []

    def _flush() -> None:
        if cur:
            cues.append({"start": cur[0]["start"],
                         "end": cur[-1]["end"] + 0.15,
                         "text": " ".join(x["word"].strip() for x in cur),
                         "words": [{"start": x["start"], "end": x["end"],
                                    "word": x["word"].strip()}
                                   for x in cur]})

    for w in words:
        text_len = sum(len(x["word"]) for x in cur) + max(len(cur) - 1, 0)
        would = text_len + (1 if cur else 0) + len(w["word"])
        if cur and (would > MAX_CUE_CHARS
                    or w["end"] - cur[0]["start"] > MAX_CUE_SECONDS
                    or w["start"] - cur[-1]["end"] > MAX_PAUSE_JOIN):
            _flush()
            cur = []
        cur.append(w)
    _flush()
    return cues


def remap_captions(transcript: Transcript, timeline: Timeline) -> list[dict]:
    """Remap transcript segments through the timeline.

    Returns caption cues in OUTPUT time. Segments spanning a cut produce
    multiple cues; fully-cut segments vanish. When word timestamps exist
    (always, with faster-whisper) cues are chunked to readable length
    with exact per-word timing; without them the segment text is split
    with time allocated proportionally by characters.
    """
    cues: list[dict] = []
    for seg in transcript.segments:
        if seg.words:
            remapped: list[dict] = []
            for w in seg.words:
                for ws, we in timeline.map_interval(w.start, w.end):
                    remapped.append({"start": ws, "end": we, "word": w.word})
            cues.extend(_chunk_words(remapped))
        else:
            for out_start, out_end in timeline.map_interval(seg.start, seg.end):
                words = seg.text.split()
                if not words:
                    continue
                span = max(out_end - out_start, 1e-6)
                total = sum(len(x) for x in words)
                t = out_start
                timed = []
                for x in words:
                    dur = span * len(x) / total
                    timed.append({"start": t, "end": t + dur, "word": x})
                    t += dur
                cues.extend(_chunk_words(timed))
    cues.sort(key=lambda c: c["start"])
    # never let cues overlap (libass would draw two layers at once)
    for prev, cur in zip(cues, cues[1:]):
        if cur["start"] < prev["end"]:
            prev["end"] = cur["start"]
    return cues


def validate_captions(cues: list[dict]) -> list[str]:
    """Quality check on the cue list (Quality Inspector, captions part).
    Returns a list of problems; empty means clean. Catches the two ways
    burned captions break visually: overlapping cues (two layers drawn at
    once) and over-long cues (wall of text)."""
    problems = []
    for prev, cur in zip(cues, cues[1:]):
        if cur["start"] < prev["end"] - 1e-6:
            problems.append(
                f"overlap: cue at {prev['start']:.2f} ends {prev['end']:.2f} "
                f"after next starts {cur['start']:.2f}")
    for c in cues:
        if len(c["text"]) > MAX_CUE_CHARS * 2:
            problems.append(
                f"over-long cue at {c['start']:.2f}: {len(c['text'])} chars")
        if not c["text"].strip():
            problems.append(f"empty cue at {c['start']:.2f}")
        dur = c["end"] - c["start"]
        if dur > 0.2 and len(c["text"]) / dur > 25:  # reading-speed limit
            problems.append(
                f"too fast to read at {c['start']:.2f}: "
                f"{len(c['text']) / dur:.0f} chars/sec")
    return problems


def wrap_two_lines(text: str, max_line: int = 21) -> str:
    """Balance words across at most two lines without breaking words.
    Line balancing: prefer the split point that minimises length
    difference, at a punctuation boundary when one exists."""
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > max_line:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    if len(lines) <= 2:
        return "\n".join(lines)
    # rebalance everything into exactly two lines, preferring to break
    # after punctuation
    best, best_cost = 1, 1e9
    for i in range(1, len(words)):
        a = len(" ".join(words[:i]))
        b = len(" ".join(words[i:]))
        if a > max_line * 1.4 or b > max_line * 1.4:
            continue
        cost = abs(a - b) - (6 if words[i - 1].endswith((",", ".", "!", "?",
                                                       ":", ";")) else 0)
        if cost < best_cost:
            best, best_cost = i, cost
    return " ".join(words[:best]) + "\n" + " ".join(words[best:])


# --- professional style profiles (Phase 4B item 1) -------------------------
# ASS fields: fontname, fontsize, colours (ASS BGR hex), outline, shadow,
# alignment (2=bottom centre), margin_v (safe area), bold.
STYLE_PROFILES: dict[str, dict] = {
    "premium_minimal": {
        "fontname": "DejaVu Sans", "fontsize": 34, "bold": 0,
        "primary": "&H00FFFFFF", "outline": "&H80000000",
        "outline_w": 1.0, "shadow": 0.0, "margin_v": 48, "alignment": 2,
        "highlight": "&H0000D7FF"},
    "educational_tech": {
        "fontname": "DejaVu Sans", "fontsize": 38, "bold": 1,
        "primary": "&H00FFFFFF", "outline": "&H00000000",
        "outline_w": 2.0, "shadow": 0.5, "margin_v": 60, "alignment": 2,
        "highlight": "&H0000BFFF"},
    "dynamic_youtube": {
        "fontname": "DejaVu Sans", "fontsize": 46, "bold": 1,
        "primary": "&H0000FFFF", "outline": "&H00000000",
        "outline_w": 3.0, "shadow": 1.0, "margin_v": 70, "alignment": 2,
        "highlight": "&H000000FF"},
    "cinematic": {
        "fontname": "DejaVu Serif", "fontsize": 32, "bold": 0,
        "primary": "&H00F0F0F0", "outline": "&H90000000",
        "outline_w": 0.8, "shadow": 0.0, "margin_v": 80, "alignment": 2,
        "highlight": "&H00FFFFFF"},
    "vertical_shorts": {
        "fontname": "DejaVu Sans", "fontsize": 44, "bold": 1,
        "primary": "&H00FFFFFF", "outline": "&H00000000",
        "outline_w": 3.0, "shadow": 1.0, "margin_v": 220, "alignment": 2,
        "highlight": "&H0000D7FF"},
}


def pick_keywords(text: str) -> list[str]:
    """Highlight candidates measured from the text itself: numbers and
    ALL-CAPS technical tokens (API, JSON, SQL...). Never rewrites speech."""
    out = []
    for w in text.split():
        bare = w.strip(".,!?:;()[]{}\"'")
        if any(c.isdigit() for c in bare) and len(bare) >= 1:
            out.append(bare)
        elif len(bare) >= 2 and bare.isupper() and bare.isalpha():
            out.append(bare)
    return out


def to_ass(cues: list[dict], profile: str = "educational_tech",
           play_res: tuple[int, int] = (540, 960),
           keywords: list[str] | None = None,
           placement: str = "bottom") -> str:
    """ASS burn file: professional typography, <=2 balanced lines, keyword
    highlight, safe-area margins, RTL/mixed text wrapped as for SRT burn."""
    st = STYLE_PROFILES[profile]
    w, h = play_res
    kw = set(keywords or [])
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{st['fontname']},{st['fontsize']},{st['primary']},&H000000FF,{st['outline']},&H64000000,{st['bold']},0,0,0,100,100,0,0,1,{st['outline_w']},{st['shadow']},{8 if placement == "top" else st['alignment']},28,28,{st['margin_v']},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    for c in cues:
        text = wrap_for_burn(c["text"]).replace("\n", " ")
        # keyword highlight via inline colour override
        words = []
        for word in text.split():
            bare = word.strip(".,!?:;()[]{}\"'")
            if bare in kw:
                word = word.replace(
                    bare, "{\\1c" + st["highlight"] + "&}" + bare
                    + "{\\1c" + st["primary"] + "&}")
            words.append(word)
        body = wrap_two_lines(" ".join(words), max_line=40).replace(
            "\n", "\\N")
        start = _fmt_ass(c["start"])
        end = _fmt_ass(c["end"])
        events.append(f"Dialogue: 0,{start},{end},Cap,,0,0,0,,{body}")
    return header + "\n".join(events) + "\n"


def _fmt_ass(t: float) -> str:
    if t < 0:
        t = 0.0
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def to_srt(cues: list[dict], for_burn: bool = False) -> str:
    blocks = []
    for i, c in enumerate(cues, 1):
        text = wrap_for_burn(c["text"]) if for_burn else c["text"]
        blocks.append(
            f"{i}\n{_fmt_srt(c['start'])} --> {_fmt_srt(c['end'])}\n{text}\n"
        )
    return "\n".join(blocks)


def to_vtt(cues: list[dict]) -> str:
    blocks = ["WEBVTT\n"]
    for c in cues:
        blocks.append(
            f"{_fmt_vtt(c['start'])} --> {_fmt_vtt(c['end'])}\n{c['text']}\n"
        )
    return "\n".join(blocks)


def write_captions(
    transcript: Transcript,
    timeline: Timeline,
    srt_path: str | None = None,
    vtt_path: str | None = None,
    burn_srt_path: str | None = None,
    burn_profile: str | None = None,
    play_res: tuple[int, int] = (540, 960),
    keywords: list[str] | None = None,
) -> list[dict]:
    cues = remap_captions(transcript, timeline)
    if srt_path:
        with open(srt_path, "w", encoding="utf-8") as f:
            f.write(to_srt(cues))
    if vtt_path:
        with open(vtt_path, "w", encoding="utf-8") as f:
            f.write(to_vtt(cues))
    if burn_srt_path:
        with open(burn_srt_path, "w", encoding="utf-8") as f:
            if burn_profile:
                kw = keywords if keywords is not None else []
                f.write(to_ass(cues, profile=burn_profile,
                               play_res=play_res, keywords=kw))
            else:
                f.write(to_srt(cues, for_burn=True))
    return cues


# ---------------------------------------------------------------------------
# TypeX production renderer (user P0, Telegram 30168649): the old DejaVu
# STYLE_PROFILES path produced 38px captions he rejected as unreadable.
# This path is TypeX-only: paired Arabic+Latin fonts from the downloaded
# library, resolution-aware scaling, pixel-measured adaptive sizing, max two
# lines, bottom safe area 6-10% of height, word-by-word karaoke timing from
# real word timestamps, keyword highlighting for Latin technical terms, and
# fail-loud font resolution (never silent DejaVu fallback).

from . import typex as _tx
from . import textgate as _tgate

# Legacy profile name -> TypeX category, so old style configs still render,
# just through the professional path.
LEGACY_PROFILE_MAP = {
    "educational_tech": "educational",
    "premium_minimal": "minimal",
    "dynamic_youtube": "premium_youtube",
    "cinematic": "cinematic",
    "vertical_shorts": "viral_shorts",
}

_LATIN_TOKEN = None  # lazily compiled below


def _latin_runs(text: str) -> list[tuple[str, bool]]:
    """Split text into (chunk, is_latin) runs, preserving order/spaces."""
    import re
    global _LATIN_TOKEN
    if _LATIN_TOKEN is None:
        _LATIN_TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9_+()#./-]*")
    parts: list[tuple[str, bool]] = []
    pos = 0
    for m in _LATIN_TOKEN.finditer(text):
        if m.start() > pos:
            parts.append((text[pos:m.start()], False))
        parts.append((m.group(0), True))
        pos = m.end()
    if pos < len(text):
        parts.append((text[pos:], False))
    return parts


def _pil_measure(text: str, font_file: str, size: int) -> int:
    """Pixel width of one shaped line via PIL+raqm (real glyph bboxes)."""
    from PIL import ImageFont
    f = ImageFont.truetype(font_file, size)
    try:
        f.getbbox("test", features=["-latn"])  # probe raqm availability
    except Exception:
        pass
    l, t, r, b = f.getbbox(text, direction="rtl" if _has_arabic(text) else "ltr")
    return r - l


def _measure_mixed(text: str, ar_file: str, lat_file: str, size: int,
                   ar_scale: float = 1.0, lat_scale: float = 1.0) -> int:
    """Width of a mixed line: Arabic runs measured with the Arabic face,
    Latin runs with the Latin face (libass shapes them separately too).
    render_scale corrects PIL's metric width to libass's rendered width
    (measured per font by scripts/calibrate_render_scale.py)."""
    total = 0
    for chunk, is_lat in _latin_runs(text):
        if not chunk.strip():
            total += _pil_measure(chunk or " ", ar_file, size) * ar_scale
        else:
            total += (_pil_measure(chunk, lat_file if is_lat else ar_file,
                                   size)
                      * (lat_scale if is_lat else ar_scale))
    return int(total)


def _wrap_pixels(words: list[str], ar_file: str, lat_file: str, size: int,
                 max_width: int, ar_scale: float = 1.0,
                 lat_scale: float = 1.0) -> list[str] | None:
    """Greedy pixel-measured wrap into at most two lines. None if 2 lines
    cannot hold the text at this size."""
    lines: list[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip()
        if cur and _measure_mixed(cand, ar_file, lat_file, size,
                                  ar_scale, lat_scale) > max_width:
            lines.append(cur)
            cur = w
            if len(lines) == 2:
                return None
        else:
            cur = cand
    if cur:
        lines.append(cur)
    if len(lines) > 2:
        return None
    return lines


def fit_font_size(words: list[str], ar_file: str, lat_file: str,
                  start_size: int, max_width: int,
                  min_size: int, ar_scale: float = 1.0,
                  lat_scale: float = 1.0) -> tuple[int, list[str]]:
    """Adaptive sizing: walk down from start_size until the cue fits two
    lines inside the safe width; never below the optical floor."""
    size = start_size
    while size > min_size:
        lines = _wrap_pixels(words, ar_file, lat_file, size, max_width,
                             ar_scale, lat_scale)
        if lines is not None:
            return size, lines
        size -= 2
    lines = _wrap_pixels(words, ar_file, lat_file, min_size, max_width,
                         ar_scale, lat_scale)
    if lines is None:  # even the floor overflows: two longest-measure lines
        lines = _wrap_pixels(words, ar_file, lat_file, min_size,
                             max_width * 2) or [" ".join(words)]
    return min_size, lines


def _kf_words(cue: dict) -> str | None:
    """Word-by-word karaoke body from REAL word timings: each word gets a
    \\kf tag (centiseconds from cue start); libass sweeps Secondary->Primary
    as speech lands. Returns None when the cue has no word timings."""
    words = cue.get("words")
    if not words:
        return None
    base = cue["start"]
    parts = []
    for w in words:
        k = max(1, int(round((w["end"] - base) * 100)))
        parts.append(f"{{\\kf{k}}}{w['word']}")
    return " ".join(parts)


def to_ass_typex(cues: list[dict], play_res: tuple[int, int],
                 preset: dict | str | None = None,
                 category: str = "educational",
                 keywords: list[str] | None = None,
                 animate_words: bool = True,
                 placement: str | None = None) -> str:
    """Production ASS via TypeX. `preset` may be a preset dict, a preset
    name, or None (deterministic select by category). Quarantined fonts
    (e.g. Changa, broken through libass) raise instead of falling back."""
    lib = _tx.FontLibrary()
    if preset is None:
        preset = _tx.select_preset(category, orientation=(
            "9:16" if play_res[0] < play_res[1] else "16:9"))
    elif isinstance(preset, str):
        preset = next((p for p in _tx.PRESETS if p["name"] == preset), None)
    if preset is None:
        raise _tx.FontFallbackError(f"no TypeX preset for {category!r}")
    for role in ("arabic_font", "english_font"):
        if preset[role] in _tx.QUARANTINED_FONTS:
            raise _tx.FontFallbackError(
                f"preset {preset['name']!r} uses quarantined font "
                f"{preset[role]!r} (broken through libass); pick another")
        _tx.assert_font_resolves(preset[role])  # loud, never silent
    ar_entry = lib.resolve(preset["arabic_font"], preset["weight"])
    lat_entry = lib.resolve(preset["english_font"], preset["weight"])
    if not ar_entry or not lat_entry:
        raise _tx.FontFallbackError(
            f"registry has no file for {preset['arabic_font']!r} or "
            f"{preset['english_font']!r}")
    ar_file = str(_tx.FONTS_ROOT / ar_entry["file"])
    lat_file = str(_tx.FONTS_ROOT / lat_entry["file"])
    # libass renders each font at its own measured scale relative to the
    # declared ASS size (Cairo 0.488, DejaVu 1.0, ...): declare
    # size/render_scale so the RENDERED size is the intended one, and
    # convert PIL metric widths to rendered widths with the same scale.
    # script-specific scales first: the generic render_scale on a Latin-only
    # font was measured through fallback shaping and is bogus (Inter: 0.50
    # vs the true Latin 0.70).
    ar_scale = float(ar_entry.get("render_scale_ar")
                     or ar_entry.get("render_scale") or 1.0)
    lat_scale = float(lat_entry.get("render_scale_lat")
                      or lat_entry.get("render_scale") or 1.0)

    import math
    w, h = play_res
    margin_v = max(math.ceil(h * 0.06), min(int(h * 0.10),
                                            int(h * preset["safe_area"])))
    max_width = int(w * 0.90)
    floor = _tx.optical_size("subtitles", play_res)
    start_size = max(floor, int(round(preset["size"] * h / _tx.REF_HEIGHT)),
                     math.ceil(h * 0.044))  # user floor: 48px at 1080p

    style = _tx.preset_to_ass_style(preset, play_res, min_size=floor)
    # karaoke needs a meaningful SecondaryColour: dim version of primary
    prim = preset["color"]
    sec = "&H00808080" if animate_words else "&H000000FF"
    parts = style.split(",")
    parts[3 + 1] = sec  # SecondaryColour field
    parts[2] = str(start_size)  # user floor beats the preset's authored size
    style = ",".join(parts)
    # enforce the user's safe-area floor on the style's MarginV
    parts = style.split(",")
    parts[-2] = str(margin_v)
    if placement == "top":
        parts[-5] = "8"  # Alignment: top centre (order: ...,Alignment,MarginL,MarginR,MarginV,Encoding)
    style = ",".join(parts)

    # preset animation -> real typex_effects override tag (wired, not dead)
    from . import typex_effects as _fx
    anim_map = {"pop": _fx.pop, "bounce": _fx.bounce,
                "smooth_scale": _fx.smooth_scale, "fade": _fx.fade_in}
    anim = anim_map.get(preset["animation"], lambda: "")()

    kw = set(keywords or [])
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
{style}
{style.replace('TypeX,', 'TypeXDim,', 1)}

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    hi = preset["highlight"]
    lat = preset["english_font"]
    # Cue tails (+0.15s breath room) must never bleed into the next cue:
    # overlapping dim layers print two lines on top of each other.
    cue_end = {}
    ordered = sorted(cues, key=lambda c: c["start"])
    for i, c in enumerate(ordered):
        nxt = ordered[i + 1]["start"] if i + 1 < len(ordered) else None
        cue_end[id(c)] = min(c["end"], nxt) if nxt is not None else c["end"]
    for c in cues:
        words = c["text"].split()
        fit_size, lines = fit_font_size(words, ar_file, lat_file, start_size,
                                        max_width, floor)
        shrink = f"{{\\fs{fit_size}}}" if fit_size < start_size else ""
        body_lines = []
        for line in lines:
            out = []
            for chunk, is_lat in _latin_runs(line):
                if not is_lat:
                    out.append(chunk)
                    continue
                bare = chunk.strip(".,!?:;()[]{}\"'")
                piece = "{\\fn" + lat + "}" + chunk + "{\\fn}"
                if bare in kw:
                    piece = ("{\\1c" + hi + "&}" + piece
                             + "{\\1c" + prim + "&}")
                out.append(piece)
            body_lines.append("".join(out))
        # --- positioned emission (user 30374046 items 3+4): visual order
        # is computed ONCE here (textgate.visual_word_order, UBA-verified)
        # and every fragment is placed with an absolute \pos, so libass
        # never reorders anything. RTL cue: first spoken word at the RIGHT
        # edge, line flows leftward, Latin terms LTR inside. Karaoke = dim
        # base layer (full cue interval) + bright word layer at each word's
        # REAL timing: the sweep follows speech, in the corrected order.
        line_h = int(fit_size * 1.35)
        bottom = h - margin_v
        n_lines = len(lines)
        for li, line in enumerate(lines):
            cy = bottom - (n_lines - 1 - li) * line_h - int(fit_size * 0.55)
            frags = []  # (text, is_latin, word_index_in_line)
            for wi, word in enumerate(line.split()):
                for chunk, is_lat in _latin_runs(word):
                    if chunk.strip():
                        frags.append((chunk.strip(), is_lat, wi))
            if not frags:
                continue
            order = _tgate.visual_word_order([f[0] for f in frags])
            # Tight, even word gaps (visual review): a third of the font's
            # space glyph, and ZERO gap after a fragment ending in tatweel
            # so an "الـ" prefix stays attached to its noun.
            # \fs already compensates 1/render_scale, so rendered widths
            # equal PIL widths at fit_size - do NOT scale the metrics here.
            space_w = max(3, _pil_measure(" ", ar_file, fit_size) // 2)
            # libass advances run a few percent wider than PIL getlength
            # (measured: +6.5% on Cairo); padding here keeps inter-word
            # gaps positive everywhere - touching words read as one.
            widths = [int(_pil_measure(t, lat_file if isl else ar_file,
                                       fit_size) * 1.05) + 2
                      for t, isl, _ in frags]
            visual = list(reversed(order))  # rightmost fragment first
            gaps = [0 if frags[oi][0].endswith("ـ") else space_w
                    for oi in visual[:-1]]
            total = sum(widths[oi] for oi in visual) + sum(gaps)
            x = w / 2 + total / 2  # right edge of the line
            for gi, oi in enumerate(visual):
                text, is_lat, wi = frags[oi]
                fw = widths[oi]
                cx = x - fw / 2
                x -= fw + (gaps[gi] if gi < len(gaps) else 0)
                fn = f"{{\\fn{lat}}}" if is_lat else ""
                bare = text.strip(".,!?:;()[]{}\"'")
                hi_tag = ("{\\1c" + hi + "&}") if (is_lat and bare in kw) else ""
                fs_tag = max(8, round(fit_size
                                      / (lat_scale if is_lat else ar_scale)))
                base_tags = (f"{{\\an5\\pos({cx:.0f},{cy})\\fs{fs_tag}}}"
                             f"{fn}")
                events.append(
                    f"Dialogue: 0,{_fmt_ass(c['start'])},"
                    f"{_fmt_ass(cue_end[id(c)])},"
                    f"TypeXDim,,0,0,0,,{base_tags}{{\\1c&H00C8C8C8&}}{text}")
                span = None
                if animate_words and c.get("words"):
                    matches = [t for t in c["words"]
                               if _norm_word(t["word"]) == _norm_word(text)]
                    if matches:
                        t0 = min(m["start"] for m in matches)
                        t1 = max(m["end"] for m in matches)
                        span = (t0, max(t1, t0 + 0.08))
                if span:
                    pop = ("{\\fscx128\\fscy128"
                           "\\t(0,140,\\fscx100\\fscy100)}")
                    events.append(
                        f"Dialogue: 1,{_fmt_ass(span[0])},{_fmt_ass(span[1])},"
                        f"TypeX,,0,0,0,,{base_tags}{pop}{anim}{hi_tag}{text}")
    return header + "\n".join(events) + "\n"


def _norm_word(w: str) -> str:
    return w.strip().strip(".,!?:;()[]{}\"'").lower()


def _ass_rgb(ass_color: str) -> tuple[int, int, int]:
    """ASS &HAABBGGRR (or #RRGGBB) -> (r, g, b)."""
    s = ass_color.strip()
    if s.startswith("#"):
        return int(s[1:3], 16), int(s[3:5], 16), int(s[5:7], 16)
    hx = s.upper().removeprefix("&H")
    if len(hx) == 8:
        hx = hx[2:]  # drop alpha
    bb, gg, rr = int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)
    return rr, gg, bb


_PIL_FONT_CACHE: dict = {}


def _pil_font(font_file: str, size: int):
    from PIL import ImageFont
    key = (font_file, size)
    if key not in _PIL_FONT_CACHE:
        _PIL_FONT_CACHE[key] = ImageFont.truetype(font_file, size)
    return _PIL_FONT_CACHE[key]


def _draw_frag_png(text: str, font_file: str, size: int,
                   fill: tuple, out_path, stroke: int | None = None,
                   direction: str = "ltr") -> tuple[int, int]:
    """Draw one shaped fragment on a tight transparent canvas (black
    outline, like the ASS BorderStyle=1 look). Returns (w, h)."""
    from PIL import Image, ImageDraw
    sw = stroke if stroke is not None else max(2, size // 22)
    font = _pil_font(font_file, size)
    probe = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    bbox = probe.textbbox((0, 0), text, font=font, direction=direction,
                          stroke_width=sw)
    pad = sw + 4
    w = bbox[2] - bbox[0] + 2 * pad
    h = bbox[3] - bbox[1] + 2 * pad
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    dr.text((pad - bbox[0], pad - bbox[1]), text, font=font, fill=fill,
            direction=direction, stroke_width=sw, stroke_fill=(10, 10, 14))
    im.save(out_path)
    return w, h


def to_png_overlays_typex(cues: list[dict], play_res: tuple[int, int],
                          out_dir, preset: dict | str | None = None,
                          category: str = "educational",
                          keywords: list[str] | None = None,
                          animate_words: bool = True,
                          pop_scale: float = 1.06,
                          pop_dur: float = 0.14,
                          pop_lift: float = 0.14) -> tuple[list[dict], list[dict]]:
    """The TypeX positioned-caption design, rendered by PIL/raqm to PNG
    overlays instead of ASS/libass (whose FriBidi PF-B path prints
    placeholder boxes for lam-alef and hamza-alef in gftools-built
    fonts - measured). Same layout math as to_ass_typex: visual order
    from textgate, first spoken word at the RIGHT edge. Slot widths are
    the ACTUAL rendered PNG widths (stroke+padding included); using the
    bare text estimate let wider PNGs bleed into neighbours (measured:
    mid-line glyph collisions). Returns (overlay_entries, cue_map):
    entries carry path/x/y/start/end for the ffmpeg overlay chain;
    cue_map feeds the final-frame gate with expected ink widths."""
    import math
    from pathlib import Path
    lib = _tx.FontLibrary()
    if preset is None:
        preset = _tx.select_preset(category, orientation=(
            "9:16" if play_res[0] < play_res[1] else "16:9"))
    elif isinstance(preset, str):
        preset = next((p for p in _tx.PRESETS if p["name"] == preset), None)
    for role in ("arabic_font", "english_font"):
        _tx.assert_font_resolves(preset[role])
    ar_entry = lib.resolve(preset["arabic_font"], preset["weight"])
    lat_entry = lib.resolve(preset["english_font"], preset["weight"])
    ar_file = str(_tx.FONTS_ROOT / ar_entry["file"])
    lat_file = str(_tx.FONTS_ROOT / lat_entry["file"])

    w, h = play_res
    margin_v = max(math.ceil(h * 0.06), min(int(h * 0.10),
                                            int(h * preset["safe_area"])))
    max_width = int(w * 0.90)
    floor = _tx.optical_size("subtitles", play_res)
    start_size = max(floor, int(round(preset["size"] * h / _tx.REF_HEIGHT)),
                     math.ceil(h * 0.044))
    hi_rgb = _ass_rgb(preset["highlight"]) + (255,)
    dim_rgb = (200, 200, 200, 255)
    act_rgb = (255, 255, 255, 255)
    kw = set(keywords or [])
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    ordered = sorted(cues, key=lambda c: c["start"])
    cue_end = {}
    for i, c in enumerate(ordered):
        nxt = ordered[i + 1]["start"] if i + 1 < len(ordered) else None
        cue_end[id(c)] = min(c["end"], nxt) if nxt is not None else c["end"]

    overlays: list[dict] = []
    cue_map: list[dict] = []
    for ci, c in enumerate(ordered):
        words = c["text"].split()
        fit_size, lines = fit_font_size(words, ar_file, lat_file, start_size,
                                        max_width, floor)
        line_h = int(fit_size * 1.35)
        bottom = h - margin_v
        n_lines = len(lines)
        cue_ink = 0
        for li, line in enumerate(lines):
            cy = bottom - (n_lines - 1 - li) * line_h - int(fit_size * 0.55)
            frags = []
            for wi, word in enumerate(line.split()):
                for chunk, is_lat in _latin_runs(word):
                    if chunk.strip():
                        frags.append((chunk.strip(), is_lat, wi))
            if not frags:
                continue
            order = _tgate.visual_word_order([f[0] for f in frags])
            space_w = max(3, _pil_measure(" ", ar_file, fit_size) // 2)
            visual = list(reversed(order))
            rend = []
            for gi, oi in enumerate(visual):
                text, is_lat, wi = frags[oi]
                bare = text.strip(".,!?:;()[]{}\"'")
                ffile = lat_file if is_lat else ar_file
                dirn = "ltr" if is_lat else "rtl"
                base = out_dir / f"cue{ci:02d}_l{li}_f{gi:02d}"
                dwh = _draw_frag_png(text, ffile, fit_size, dim_rgb,
                                     str(base) + "_dim.png", direction=dirn)
                span = None
                if animate_words and c.get("words"):
                    matches = [t for t in c["words"]
                               if _norm_word(t["word"]) == _norm_word(text)]
                    if matches:
                        t0 = min(m["start"] for m in matches)
                        t1 = max(m["end"] for m in matches)
                        t1 = min(max(t1, t0 + 0.08), cue_end[id(c)])
                        span = (t0, t1) if t0 < t1 else None
                pwh = awh = None
                lift = round(fit_size * pop_lift)
                if span:
                    fill = hi_rgb if (is_lat and bare in kw) else act_rgb
                    # pop = small scale + vertical lift. A large scale
                    # (1.18x) makes wide Arabic words collide with their
                    # neighbours (measured on الفونكشن, cue 1) - Arabic
                    # glyph collisions read as typos, so the pop must
                    # grow mostly upward, not sideways.
                    pop_size = max(9, round(fit_size * pop_scale))
                    pwh = _draw_frag_png(text, ffile, pop_size, fill,
                                         str(base) + "_pop.png",
                                         direction=dirn)
                    lift = round(fit_size * pop_lift)
                    awh = _draw_frag_png(text, ffile, fit_size, fill,
                                         str(base) + "_act.png",
                                         direction=dirn)
                rend.append((oi, dwh, pwh, awh, span))
            gaps = [0 if frags[oi][0].endswith("ـ") else space_w
                    for oi in visual[:-1]]
            pad = max(2, fit_size // 22) + 4  # _draw_frag_png's pad
            total = sum(r[1][0] for r in rend) + sum(gaps)
            cue_ink = max(cue_ink,
                          total - 2 * pad * len(rend))  # visible text only
            x = w / 2 + total / 2
            for gi, (oi, dwh, pwh, awh, span) in enumerate(rend):
                fw = dwh[0]
                cx = x - fw / 2
                x -= fw + (gaps[gi] if gi < len(gaps) else 0)
                base = out_dir / f"cue{ci:02d}_l{li}_f{gi:02d}"
                # dim is split around the word's highlight span: drawing
                # dim under a lifted pop double-prints the word (stray
                # strokes under the pop - measured on قلت, cue 7)
                dim_windows = [(round(c["start"], 3),
                                round(cue_end[id(c)], 3))]
                if span:
                    dim_windows = []
                    if span[0] > c["start"] + 0.02:
                        dim_windows.append((round(c["start"], 3),
                                            round(span[0], 3)))
                    if span[1] < cue_end[id(c)] - 0.02:
                        dim_windows.append((round(span[1], 3),
                                            round(cue_end[id(c)], 3)))
                for dw0, dw1 in dim_windows:
                    overlays.append({
                        "path": str(base) + "_dim.png",
                        "x": round(cx - dwh[0] / 2),
                        "y": round(cy - dwh[1] / 2),
                        "start": dw0, "end": dw1,
                        "fade_in": 0.01, "fade_out": 0.01,
                        "kind": "caption_dim", "cue": ci})
                if span:
                    overlays.append({
                        "path": str(base) + "_pop.png",
                        "x": round(cx - pwh[0] / 2),
                        "y": round(cy - pwh[1] / 2) - lift,
                        "start": round(span[0], 3),
                        "end": round(min(span[0] + pop_dur, span[1]), 3),
                        "fade_in": 0.01, "fade_out": 0.01,
                        "kind": "caption_pop", "cue": ci})
                    overlays.append({
                        "path": str(base) + "_act.png",
                        "x": round(cx - awh[0] / 2),
                        "y": round(cy - awh[1] / 2),
                        "start": round(min(span[0] + pop_dur, span[1]), 3),
                        "end": round(span[1], 3),
                        "fade_in": 0.01, "fade_out": 0.01,
                        "kind": "caption_act", "cue": ci})
        cue_map.append({"cue": ci, "start": round(c["start"], 3),
                        "end": round(cue_end[id(c)], 3), "text": c["text"],
                        "expected_ink_px": cue_ink, "fit_size": fit_size})
    return overlays, cue_map
