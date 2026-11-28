"""TransitionX hardening: verify every rendered preview really transitions.

For each preview MP4: first frame must look like source A, last frame
like source B, mid frames must differ from both (a visible transition).
Colours are compared as mean-RGB distance; thresholds are calibrated
against the known synthetic sources. CPU-rendered results only; GPU
validation is a separate, empty column until his RTX 4050 runs it.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path


def _mean_rgb(path: str, t: float) -> tuple[float, float, float]:
    out = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-ss", str(t),
         "-i", path, "-frames:v", "1", "-f", "rawvideo", "-pix_fmt",
         "rgb24", "-"], capture_output=True).stdout
    if not out:
        return (0.0, 0.0, 0.0)
    n = len(out) // 3
    return (sum(out[0::3]) / n, sum(out[1::3]) / n, sum(out[2::3]) / n)


def _dist(a: tuple, b: tuple) -> float:
    return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5


def verify_preview(preview: str, src_a: str, src_b: str) -> dict:
    info_d = float(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", preview], capture_output=True,
        text=True).stdout.strip())
    a0, b0 = _mean_rgb(src_a, 0.0), _mean_rgb(src_b, 0.0)
    first, mid, last = (_mean_rgb(preview, 0.02),
                        _mean_rgb(preview, info_d / 2),
                        _mean_rgb(preview, max(info_d - 0.06, 0.0)))
    return {
        "preview": Path(preview).stem,
        "duration": round(info_d, 3),
        "first_matches_a": _dist(first, a0) < _dist(first, b0),
        "last_matches_b": _dist(last, b0) < _dist(last, a0),
        "mid_differs": min(_dist(mid, a0), _dist(mid, b0)) > 8.0,
    }


def compatibility_report(preview_dir: str, src_a: str, src_b: str,
                         batch_log: str | None = None) -> dict:
    rows = []
    for p in sorted(Path(preview_dir).glob("*.mp4")):
        r = verify_preview(str(p), src_a, src_b)
        r["cpu_software_gl"] = "rendered+verified" if all(
            r[k] for k in ("first_matches_a", "last_matches_b",
                           "mid_differs")) else "rendered, check flags"
        r["gpu"] = "unvalidated"
        rows.append(r)
    verified = sum(1 for r in rows
                   if r["cpu_software_gl"] == "rendered+verified")
    return {"total_previews": len(rows), "verified": verified,
            "flagged": [r["preview"] for r in rows
                        if r["cpu_software_gl"] != "rendered+verified"],
            "rows": rows}
