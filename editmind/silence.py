"""Silence detection via FFmpeg's silencedetect filter.

This is deterministic signal processing, not an AI guess: FFmpeg measures
audio level against a threshold. Editorial judgement (which silences are
safe to cut) lives in roughcut.py, not here.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass

from .media import require_tool

_START_RE = re.compile(r"silence_start:\s*([0-9.]+)")
_END_RE = re.compile(r"silence_end:\s*([0-9.]+)\s*\|\s*silence_duration:\s*([0-9.]+)")


@dataclass
class Silence:
    start: float
    end: float

    @property
    def duration(self) -> float:
        return self.end - self.start


def detect_silences(
    path: str,
    noise_db: float = -35.0,
    min_duration: float = 0.5,
) -> list[Silence]:
    """Return measured silent intervals.

    noise_db: threshold in dB below which audio counts as silence.
    min_duration: minimum silence length FFmpeg reports (seconds).
    """
    require_tool("ffmpeg")
    proc = subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-nostats", "-i", path,
            "-af", f"silencedetect=noise={noise_db}dB:d={min_duration}",
            "-f", "null", "-",
        ],
        capture_output=True, text=True,
    )
    # silencedetect prints to stderr; a nonzero exit here means real failure
    # (no audio stream, unreadable file), since output is the null muxer.
    if proc.returncode != 0 and "silence_" not in proc.stderr:
        raise RuntimeError(f"ffmpeg silencedetect failed: {proc.stderr[-500:]}")
    silences: list[Silence] = []
    open_start: float | None = None
    for line in proc.stderr.splitlines():
        m = _START_RE.search(line)
        if m:
            open_start = float(m.group(1))
            continue
        m = _END_RE.search(line)
        if m and open_start is not None:
            silences.append(Silence(start=open_start, end=float(m.group(1))))
            open_start = None
    return silences
