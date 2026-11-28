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


def remap_captions(transcript: Transcript, timeline: Timeline) -> list[dict]:
    """Remap transcript segments through the timeline.

    Returns caption cues in OUTPUT time. Segments spanning a cut produce
    multiple cues; fully-cut segments vanish.
    """
    cues: list[dict] = []
    for seg in transcript.segments:
        for out_start, out_end in timeline.map_interval(seg.start, seg.end):
            cues.append({"start": out_start, "end": out_end, "text": seg.text})
    cues.sort(key=lambda c: c["start"])
    return cues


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
            f.write(to_srt(cues, for_burn=True))
    return cues
