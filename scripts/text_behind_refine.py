#!/usr/bin/env python3
"""Refine a text-behind matte sequence in place (streaming, low-memory).

  1. Dropout frames (coverage ~0) interpolated from nearest valid
     neighbours (short gaps only; long gaps stay flagged).
  2. Speckles / pinholes removed via refine_matte.
  3. Background halo ring contracted via remove_edge_halo.

Writes stats_refined.json (coverage, median person bbox). Still not ship
quality until a composite frame is eyeballed.

Usage: text_behind_refine.py MATTE_DIR
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from editmind.chromax_hybrid import refine_matte, remove_edge_halo

DROPOUT_COV = 0.02
VALID_COV = 0.05
MAX_GAP = 6


def _load(f):
    return np.asarray(Image.open(f).convert("L"), dtype=np.float32) / 255.0


def main() -> int:
    d = Path(sys.argv[1])
    files = sorted(d.glob("matte_*.png"))
    if not files:
        print("no matte_*.png in", d)
        return 2
    cov = [float((_load(f) > 0.5).mean()) for f in files]

    interpolated = flagged = 0
    cov2 = []
    boxes = []
    for i, f in enumerate(files):
        m = _load(f)
        if cov[i] < DROPOUT_COV:
            prev = next((j for j in range(i - 1, -1, -1)
                         if cov[j] >= VALID_COV), None)
            nxt = next((j for j in range(i + 1, len(files))
                        if cov[j] >= VALID_COV), None)
            gap = (nxt - prev) if (prev is not None and nxt is not None) else 99
            if prev is not None and nxt is not None and gap <= MAX_GAP:
                w = (i - prev) / (nxt - prev)
                m = (1 - w) * _load(files[prev]) + w * _load(files[nxt])
                interpolated += 1
            elif prev is not None:
                m = _load(files[prev])
                interpolated += 1
            elif nxt is not None:
                m = _load(files[nxt])
                interpolated += 1
            else:
                flagged += 1
        m = remove_edge_halo(refine_matte(m))
        Image.fromarray((m * 255).astype(np.uint8)).save(f)
        cov2.append(float((m > 0.5).mean()))
        ys, xs = np.nonzero(m > 0.5)
        if len(xs):
            boxes.append((xs.min(), ys.min(), xs.max(), ys.max()))
        del m

    med = (np.median(np.array(boxes), axis=0).astype(int).tolist()
           if boxes else [0, 0, 0, 0])
    stats = {
        "frames": len(files),
        "coverage_mean": round(float(np.mean(cov2)), 4),
        "coverage_min": round(float(np.min(cov2)), 4),
        "dropouts_interpolated": interpolated,
        "dropouts_unrecoverable": flagged,
        "person_bbox_median_xyxy": med,
    }
    raw_stats = d / "stats.json"
    if raw_stats.exists():
        raw = json.loads(raw_stats.read_text())
        for k in ("window", "fps"):
            if k in raw:
                stats[k] = raw[k]
    (d / "stats_refined.json").write_text(json.dumps(stats, indent=1))
    print(json.dumps(stats))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
