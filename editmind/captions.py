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


def to_srt(cues: list[dict]) -> str:
    blocks = []
    for i, c in enumerate(cues, 1):
        blocks.append(
            f"{i}\n{_fmt_srt(c['start'])} --> {_fmt_srt(c['end'])}\n{c['text']}\n"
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
) -> list[dict]:
    cues = remap_captions(transcript, timeline)
    if srt_path:
        with open(srt_path, "w", encoding="utf-8") as f:
            f.write(to_srt(cues))
    if vtt_path:
        with open(vtt_path, "w", encoding="utf-8") as f:
            f.write(to_vtt(cues))
    return cues
