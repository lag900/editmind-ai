#!/usr/bin/env python3
"""Real-footage validation for the ChromaX Hybrid Engine.

Runs traditional / AI / hybrid on the same real footage segment, composited
over a real licensed background, and writes a JSON report with measured
timings. All timings are CPU wall-clock in this environment
(GPU-UNVALIDATED on the user's RTX 4050 until scripts/benchmark_chromax.py
runs there).
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from editmind.media import probe
from editmind.chromax_hybrid import HybridEngine


def fps_of(path):
    return probe(path).fps or 30.0


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--src", required=True)
    p.add_argument("--background", default=None)
    p.add_argument("--out", required=True, help="output prefix")
    p.add_argument("--start", type=float, default=0.0)
    p.add_argument("--duration", type=float, default=5.0)
    p.add_argument("--mode", choices=["traditional", "ai", "hybrid"], default="hybrid")
    p.add_argument("--plate", choices=["uniform", "temporal_median"], default="uniform")
    p.add_argument("--scale", type=float, default=1.0,
                   help="decode scale factor <1.0 to bound memory; output resolution is scaled")
    args = p.parse_args()

    engine = HybridEngine()
    t0 = time.perf_counter()
    rep = engine.process_video(
        args.src, args.background, args.out,
        start=args.start, duration=args.duration,
        fps=fps_of(args.src), force=args.mode, plate_mode=args.plate,
        scale=args.scale)
    wall = time.perf_counter() - t0
    import dataclasses
    out = dataclasses.asdict(rep)
    out["wall_seconds_total"] = round(wall, 2)
    out["ms_per_frame"] = round(rep.seconds_cpu / max(rep.frames, 1) * 1000, 1)
    out["mode"] = args.mode
    out["plate_mode"] = args.plate
    out["scale"] = args.scale
    out["src"] = args.src
    out["timing_label"] = "CPU (sandbox); GPU-UNVALIDATED on RTX 4050"
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
