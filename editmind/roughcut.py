"""Rough-cut engine (Phase 1 core).

Turns measured silences into a keep/cut timeline. The rules here are
deliberately conservative: only *measured* silence longer than a threshold
is removed, keep regions get padding so we never clip a word, and every
decision records its justification (spec sections 10 and 21).

What this does NOT do yet (documented, not faked):
- repeated-take / false-start detection needs a transcript + semantic
  similarity; that lands with the Content Understanding agent in Phase 2.
- dramatic-pause preservation is heuristic today: silences shorter than
  min_silence are never touched, so intentional short pauses survive.
"""

from __future__ import annotations

from .silence import Silence
from .timeline import Clip, Timeline

#: silences shorter than this are treated as natural rhythm, never cut
DEFAULT_MIN_CUT_SILENCE = 0.8
#: audio context kept around each spoken segment so words are never clipped
DEFAULT_PADDING = 0.12
#: gaps between keep regions smaller than this are merged (avoids micro-cuts)
DEFAULT_MERGE_GAP = 0.35
#: keep regions shorter than this are dropped as dead fragments
DEFAULT_MIN_KEEP = 0.25


def build_rough_cut(
    source_path: str,
    duration: float,
    silences: list[Silence],
    min_silence: float = DEFAULT_MIN_CUT_SILENCE,
    padding: float = DEFAULT_PADDING,
    merge_gap: float = DEFAULT_MERGE_GAP,
    min_keep: float = DEFAULT_MIN_KEEP,
) -> Timeline:
    """Build a keep-only timeline by removing long measured silences."""
    cuttable = [s for s in silences if s.duration >= min_silence]

    # Invert silences into raw keep regions.
    keeps: list[list[float]] = []
    cursor = 0.0
    for s in sorted(cuttable, key=lambda x: x.start):
        if s.start > cursor:
            keeps.append([cursor, s.start])
        cursor = max(cursor, s.end)
    if cursor < duration:
        keeps.append([cursor, duration])

    # Pad each keep region back into the surrounding silence (never into a
    # neighbour), so cuts land inside measured silence, not inside speech.
    padded = [
        [max(0.0, s - padding), min(duration, e + padding)] for s, e in keeps
    ]

    # Merge overlapping / near-touching regions.
    merged: list[list[float]] = []
    for s, e in sorted(padded):
        if merged and s <= merged[-1][1] + merge_gap:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])

    clips = [
        Clip(
            source_start=s,
            source_end=e,
            action="keep",
            justification="non-silent region (measured via ffmpeg silencedetect)",
        )
        for s, e in merged
        if e - s >= min_keep
    ]
    return Timeline(source_path=source_path, clips=clips)


def removed_ranges(timeline: Timeline, duration: float) -> list[tuple[float, float]]:
    """The source ranges the timeline cuts - for review and tests."""
    out: list[tuple[float, float]] = []
    cursor = 0.0
    for c in timeline.clips:
        if c.source_start > cursor:
            out.append((cursor, c.source_start))
        cursor = max(cursor, c.source_end)
    if cursor < duration:
        out.append((cursor, duration))
    return out
