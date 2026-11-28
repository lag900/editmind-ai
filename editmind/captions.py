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
    four-line wall on screen)."""
    cues: list[dict] = []
    cur: list[dict] = []
    for w in words:
        text_len = sum(len(x["word"]) for x in cur) + max(len(cur) - 1, 0)
        would = text_len + (1 if cur else 0) + len(w["word"])
        if cur and (would > MAX_CUE_CHARS
                    or w["end"] - cur[0]["start"] > MAX_CUE_SECONDS
                    or w["start"] - cur[-1]["end"] > MAX_PAUSE_JOIN):
            cues.append({"start": cur[0]["start"],
                         "end": cur[-1]["end"] + 0.15,
                         "text": " ".join(x["word"].strip() for x in cur)})
            cur = []
        cur.append(w)
    if cur:
        cues.append({"start": cur[0]["start"], "end": cur[-1]["end"] + 0.15,
                     "text": " ".join(x["word"].strip() for x in cur)})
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
