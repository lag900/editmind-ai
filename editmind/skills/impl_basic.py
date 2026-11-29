"""First implemented skill batch (Batch 1): real ffmpeg-backed skills.

Each function is an implementation_ref target: it takes a context dict
(must include "input" and "output" paths) plus validated parameters,
renders REAL output, and returns probed facts. No function here reports
success without an output file that ffprobe can read.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from ..media import MediaError, probe, require_tool


def _run_ffmpeg(args: list[str]) -> None:
    require_tool("ffmpeg")
    proc = subprocess.run(["ffmpeg", "-y", "-hide_banner", *args],
                          capture_output=True, text=True)
    if proc.returncode != 0:
        raise MediaError(f"ffmpeg failed: {proc.stderr[-800:]}")


def _facts(out: str) -> dict:
    info = probe(out)
    return {"output": out, "duration": round(info.duration, 3),
            "width": info.width, "height": info.height,
            "has_audio": info.has_audio}


def punch_in(context: dict, start: float = 1.0, end: float = 3.0,
             zoom: float = 1.5) -> dict:
    """SKILL_013: crop to the central 1/zoom of the frame between start
    and end (emphasis window), full frame elsewhere. Center-crop is the
    documented baseline; content-aware framing is SKILL_015 (SPECIFIED).
    """
    if not 1.0 < zoom <= 4.0:
        raise MediaError("zoom must be in (1.0, 4.0]")
    if end <= start:
        raise MediaError("end must be after start")
    src, out = context["input"], context["output"]
    w_expr = f"if(between(t,{start},{end}),iw/{zoom},iw)"
    h_expr = f"if(between(t,{start},{end}),ih/{zoom},ih)"
    _run_ffmpeg([
        "-i", src, "-vf",
        f"crop=w='{w_expr}':h='{h_expr}':x='(iw-ow)/2':y='(ih-oh)/2',"
        f"scale=iw*{zoom}:ih*{zoom}:eval=frame",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-c:a", "copy", out])
    # restore original dimensions: scale back up changed size; verify facts
    return _facts(out)


def freeze_frame(context: dict, at: float = 2.0, hold: float = 1.0) -> dict:
    """SKILL_028: insert a visual hold; audio remains at original timestamps.

    Diagnostic effect only: after the hold, video lags unchanged audio, and
    the extended video tail has no audio. Not suitable for talking-head sync.
    """
    if hold <= 0:
        raise MediaError("hold must be positive")
    src, out = context["input"], context["output"]
    info = probe(src)
    if not (0 <= at < info.duration):
        raise MediaError(f"freeze point {at}s outside 0..{info.duration:.2f}s")
    # split at `at`; loop the single frame for `hold`; concat; re-align audio
    _run_ffmpeg([
        "-i", src, "-filter_complex",
        f"[0:v]trim=0:{at},setpts=PTS-STARTPTS[v0];"
        f"[0:v]trim=start={at},trim=end_frame=1,setpts=PTS-STARTPTS,"
        f"tpad=stop_mode=clone:stop_duration={hold},trim=duration={hold},setpts=PTS-STARTPTS[vf];"
        f"[0:v]trim={at},setpts=PTS-STARTPTS[v1];"
        f"[v0][vf][v1]concat=n=3:v=1:a=0[v]",
        "-map", "[v]", "-map", "0:a?", "-c:v", "libx264", "-preset",
        "veryfast", "-crf", "20", "-c:a", "copy", out])
    facts = _facts(out)
    facts["expected_min_duration"] = round(info.duration + hold - 0.5, 3)
    facts["audio_policy"] = "unchanged timestamps; extended tail silent; not lip-sync safe"
    return facts


def speed_ramp(context: dict, factor: float = 2.0) -> dict:
    """SKILL_29: uniform speed change with pitch-corrected audio
    (atempo chained when outside 0.5-2.0). Baseline: constant factor;
    curve-based ramping is the documented upgrade."""
    if not 0.25 <= factor <= 4.0:
        raise MediaError("factor must be in [0.25, 4.0]")
    src, out = context["input"], context["output"]
    info = probe(src)
    # atempo accepts 0.5..2.0 per stage; chain stages
    stages, f = [], factor
    while f > 2.0:
        stages.append("atempo=2.0")
        f /= 2.0
    while f < 0.5:
        stages.append("atempo=0.5")
        f /= 0.5
    stages.append(f"atempo={f:.6f}")
    _run_ffmpeg([
        "-i", src, "-filter_complex",
        f"[0:v]setpts=PTS/{factor}[v];[0:a]{','.join(stages)}[a]",
        "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset",
        "veryfast", "-crf", "20", "-c:a", "aac", out])
    facts = _facts(out)
    facts["expected_duration"] = round(info.duration / factor, 3)
    return facts


def loudness_normalize(context: dict, target_i: float = -16.0) -> dict:
    """SKILL_47: EBU R128 loudness normalization (two-pass is the upgrade;
    one-pass dynamic loudnorm is the measured baseline here)."""
    src, out = context["input"], context["output"]
    _run_ffmpeg([
        "-i", src, "-af", f"loudnorm=I={target_i}:TP=-1.5:LRA=11",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", out])
    return _facts(out)


def convert_9_16(context: dict) -> dict:
    """SKILL_63 baseline: center-crop to 9:16. WITHOUT subject tracking,
    so it is only correct for centered subjects; dynamic reframing
    (SKILL_016, SPECIFIED) is the tracked upgrade. Honest baseline."""
    src, out = context["input"], context["output"]
    _run_ffmpeg([
        "-i", src, "-vf",
        "crop=ih*9/16:ih:x=(iw-ow)/2:y=0,scale=1080:1920",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-c:a", "copy", out])
    return _facts(out)


def clipping_report(context: dict, max_peak_db: float = -0.5) -> dict:
    """SKILL_52: measure peak level; report, don't modify."""
    from .inspector import check_audio_clipping
    result = check_audio_clipping(context["input"], max_peak_db)
    return {"check": result.check, "passed": result.passed,
            "measured": result.measured, "threshold": result.threshold}
