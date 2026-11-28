"""Quality Inspector: measurable checks over real rendered output.

Every check is an ffmpeg/ffprobe measurement with a stated threshold.
Automated checks only; subjective editorial judgement is labeled as such
and never given a fake numeric score (spec section 22).
"""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass, field

from ..media import probe, require_tool


@dataclass
class CheckResult:
    check: str
    passed: bool
    measured: str
    threshold: str


@dataclass
class QualityReport:
    path: str
    checks: list[CheckResult] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return all(c.passed for c in self.checks)

    def to_dict(self) -> dict:
        return {"path": self.path, "passed": self.passed,
                "checks": [c.__dict__ for c in self.checks]}


def check_duration(path: str, expected: float, tolerance: float = 0.35) -> CheckResult:
    actual = probe(path).duration
    drift = abs(actual - expected)
    return CheckResult("duration_drift", drift <= tolerance,
                       f"{drift:.3f}s (actual {actual:.3f}s vs expected {expected:.3f}s)",
                       f"<= {tolerance}s")


def check_streams(path: str, need_audio: bool = True, need_video: bool = True) -> CheckResult:
    info = probe(path)
    ok = (info.has_audio or not need_audio) and (info.has_video or not need_video)
    return CheckResult("streams_present", ok,
                       f"video={info.has_video} audio={info.has_audio}",
                       f"video={need_video} audio={need_audio}")


def check_black_frames(path: str, max_black_ratio: float = 0.10) -> CheckResult:
    """Total black-frame time must stay under the ratio of the duration."""
    require_tool("ffmpeg")
    proc = subprocess.run(
        ["ffmpeg", "-i", path, "-vf",
         "blackdetect=d=0.5:pix_th=0.10", "-an", "-f", "null", "-"],
        capture_output=True, text=True)
    total_black = 0.0
    for m in re.finditer(r"blackdetect.*black_start:[\d.]+ black_end:[\d.]+ black_duration:([\d.]+)",
                         proc.stderr):
        total_black += float(m.group(1))
    duration = probe(path).duration
    ratio = total_black / duration if duration else 0.0
    return CheckResult("black_frames", ratio <= max_black_ratio,
                       f"{total_black:.2f}s black of {duration:.2f}s ({ratio:.1%})",
                       f"<= {max_black_ratio:.0%}")


def check_audio_clipping(path: str, max_peak_db: float = -0.5) -> CheckResult:
    """Peak level must stay below the clipping threshold."""
    require_tool("ffmpeg")
    proc = subprocess.run(
        ["ffmpeg", "-i", path, "-af", "astats=metadata=1", "-f", "null", "-"],
        capture_output=True, text=True)
    m = re.search(r"Peak level dB:\s*(-?[\d.]+)", proc.stderr)
    if not m:
        return CheckResult("audio_clipping", False, "peak level not measurable",
                           f"<= {max_peak_db} dBFS")
    peak = float(m.group(1))
    return CheckResult("audio_clipping", peak <= max_peak_db,
                       f"peak {peak:.2f} dBFS", f"<= {max_peak_db} dBFS")


def inspect(path: str, expected_duration: float | None = None) -> QualityReport:
    report = QualityReport(path)
    report.checks.append(check_streams(path))
    if expected_duration is not None:
        report.checks.append(check_duration(path, expected_duration))
    report.checks.append(check_black_frames(path))
    report.checks.append(check_audio_clipping(path))
    return report
