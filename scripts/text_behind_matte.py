#!/usr/bin/env python3
"""Person-matte extraction for text-behind-subject (Phase 7).

BGMv2 (MIT, local weights) with a temporal-median plate + temporal
smoothing, over a window of the cut footage. Writes a grayscale PNG
sequence (the alpha matte per frame) + the plate + a stats line.
Honesty gate: prints coverage/edge stats; a matte that misses the person
or eats the background must be rejected before compositing.

Usage: text_behind_matte.py BASE START END OUTDIR [FPS]
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from editmind.chromax_hybrid import (BGMv2, decode_frames,
                                     estimate_plate_from_video,
                                     temporal_smooth)


def _normalize_span(base: str, start: float, end: float, tmp: str) -> None:
    """Re-encode the needed span at a constant 30fps. VFR / 250fps screen
    recordings break the frame-count math (stride + max_frames assume a
    constant rate), so decode a normalized copy instead."""
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error",
                    "-ss", f"{start:.2f}", "-i", base,
                    "-t", f"{end - start:.2f}", "-vf", "fps=30", "-an",
                    "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p",
                    tmp], check=True)


def main() -> int:
    base, start, end, outdir = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), sys.argv[4]
    fps = float(sys.argv[5]) if len(sys.argv) > 5 else 15.0
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)

    span0 = max(0.0, start - 6.0)
    tmp = Path(tempfile.mkstemp(suffix=".mp4", prefix="tbs_norm_")[1])
    _normalize_span(base, span0, end + 6.0, str(tmp))
    base_n = str(tmp)
    w0 = start - span0  # window start inside the normalized span

    plate = estimate_plate_from_video(base_n, 0.0,
                                      min(end - start + 12.0, 47.0))
    if plate is None:
        print("PLATE INVALID: subject too static for a temporal-median "
              "plate; text-behind-subject must not ship on this window")
        return 2
    Image.fromarray((plate * 255).astype(np.uint8)).save(out / "plate.png")

    model = BGMv2()
    n, coverages, edge_soft = 0, [], []
    prev_a, prev_f = None, None
    src_fps = 30.0
    stride = max(1, round(src_fps / fps))
    for fi, frame in enumerate(decode_frames(
            base_n, start=w0, duration=end - start,
            max_frames=int((end - start) * src_fps + 2))):
        if fi % stride:
            continue
        n += 1
        alpha, _fgr = model.matte(frame, plate)
        alpha = temporal_smooth(alpha, prev_a, frame, prev_f)
        prev_a, prev_f = alpha, frame
        coverages.append(float((alpha > 0.5).mean()))
        edge_soft.append(float(((alpha > 0.1) & (alpha < 0.9)).mean()))
        Image.fromarray((alpha * 255).astype(np.uint8)).save(
            out / f"matte_{n:04d}.png")
    stats = {"frames": n, "window": [round(start, 3), round(end, 3)],
             "fps": fps,
             "coverage_mean": sum(coverages) / max(1, len(coverages)),
             "coverage_min": min(coverages) if coverages else 0,
             "edge_soft_mean": sum(edge_soft) / max(1, len(edge_soft))}
    (out / "stats.json").write_text(json.dumps(stats, indent=1))
    print(json.dumps(stats))
    return 0


if __name__ == "__main__":
    sys.exit(main())
