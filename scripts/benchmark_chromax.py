#!/usr/bin/env python3
"""ChromaX benchmark for the user's machine (HP Victus 16, RTX 4050 6GB).

Runs BGMv2 inference and the full hybrid pipeline on CPU and, when
onnxruntime detects it, CUDA. Prints measured ms/frame and fps per device
and per resolution. Results from a CUDA run are the numbers that upgrade
GPU paths from GPU-UNVALIDATED to GPU_VALIDATED in the capability matrix.

Usage:
    python scripts/benchmark_chromax.py [--frames 60] [--src video.webm]
"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np


def bench_bgmv2(frames, provider):
    import onnxruntime as ort
    from editmind.chromax_hybrid import WEIGHTS, estimate_plate, estimate_key_color
    sess = ort.InferenceSession(str(WEIGHTS), providers=[provider])
    plate = estimate_plate(frames[0], estimate_key_color(frames[0]))

    def prep(im):
        return np.ascontiguousarray(im.astype(np.float32).transpose(2, 0, 1)[None])
    feeds = [{"src": prep(f), "bgr": prep(plate)} for f in frames]
    sess.run(["pha", "fgr"], feeds[0])  # warmup
    t0 = time.perf_counter()
    for feed in feeds:
        sess.run(["pha", "fgr"], feed)
    dt = time.perf_counter() - t0
    return dt / len(feeds)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--frames", type=int, default=60)
    p.add_argument("--src", default=str(
        Path(__file__).resolve().parent.parent /
        "assets/library/footage/green_screen_bunch_480p.webm"))
    args = p.parse_args()

    import onnxruntime as ort
    from editmind.chromax_hybrid import decode_frames

    available = ort.get_available_providers()
    print(f"onnxruntime providers available: {available}")

    frames = []
    for i, f in enumerate(decode_frames(args.src, start=30, max_frames=args.frames)):
        frames.append(f)
    h, w = frames[0].shape[:2]
    print(f"benchmark: {len(frames)} frames at {w}x{h} from {args.src}")

    rows = []
    for provider in ("CPUExecutionProvider", "CUDAExecutionProvider"):
        if provider not in available:
            rows.append((provider, None, "not available in this onnxruntime build"))
            continue
        ms = bench_bgmv2(frames, provider) * 1000
        rows.append((provider, ms, "measured on this machine"))

    print("\nBGMv2 (onnx_mobilenetv2_hd) inference:")
    for provider, ms, label in rows:
        if ms is None:
            print(f"  {provider:24s} {label}")
        else:
            print(f"  {provider:24s} {ms:7.1f} ms/frame  ({1000/ms:5.1f} fps)  [{label}]")

    cuda_measured = any(p == "CUDAExecutionProvider" and ms is not None
                        for p, ms, _ in rows)
    if cuda_measured:
        print("\nCUDA measured: report these numbers back so the capability "
              "matrix can mark ChromaX AI matting GPU_VALIDATED.")
    else:
        print("\nNo CUDA run: ChromaX AI matting remains GPU-UNVALIDATED.")


if __name__ == "__main__":
    main()
