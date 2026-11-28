#!/usr/bin/env python3
"""ChromaX 4-way comparison from IDENTICAL frames (steering 29601801).

Renders original / traditional / AI / hybrid composites of the same frames
over a real background into one 2x2 grid video, extracts close-up crops
(hair, hands, face, clothing - boxes are tool inputs, not engine logic),
and measures temporal edge stability (mean |dAlpha| between consecutive
frames) per strategy on a moving sequence.

Example:
  python scripts/compare_chromax.py --src footage.webm --background bg.webm \
      --out /tmp/cmp --start 30 --duration 5 \
      --crops "520,20,140,140,hair;330,60,120,120,face;80,180,160,120,hands"
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
from PIL import Image

from editmind.media import probe
from editmind.chromax_hybrid import (HybridEngine, VideoWriter, composite,
                                     decode_frames, selective_color_match,
                                     environmental_tint, adaptive_light_wrap,
                                     contact_shadow)

MODES = ["original", "traditional", "ai", "hybrid"]


def parse_crops(spec: str):
    out = []
    for part in spec.split(";"):
        x, y, w, h, label = part.split(",")
        out.append((int(x), int(y), int(w), int(h), label))
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--src", required=True)
    p.add_argument("--background", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--start", type=float, default=0.0)
    p.add_argument("--duration", type=float, default=5.0)
    p.add_argument("--scale", type=float, default=1.0)
    p.add_argument("--plate", choices=["uniform", "temporal_median"], default="uniform")
    p.add_argument("--crops", default="", help="x,y,w,h,label;...")
    p.add_argument("--crop-frame", type=float, default=None,
                   help="seconds into the segment for crop extraction (default: middle)")
    args = p.parse_args()

    info = probe(args.src)
    fps = info.fps or 30.0
    engine = HybridEngine()
    crops = parse_crops(args.crops) if args.crops else []

    bg = next(decode_frames(args.background, duration=0.1, scale=args.scale))
    frame_iter = decode_frames(args.src, start=args.start,
                               duration=args.duration, scale=args.scale)
    first = next(frame_iter)
    h, w = first.shape[:2]
    if bg.shape[:2] != (h, w):
        bg = np.asarray(Image.fromarray((np.clip(bg, 0, 1) * 255).astype(np.uint8))
                        .resize((w, h)), dtype=np.float32) / 255.0

    crop_idx = int((args.crop_frame if args.crop_frame is not None
                    else args.duration / 2) * fps)

    grid = VideoWriter(f"{args.out}_grid.mp4", w * 2, h * 2, fps)
    per_mode = {m: VideoWriter(f"{args.out}_{m}.mp4", w, h, fps) for m in MODES}

    # per-mode engine state; ALL modes share ONE BGMv2 session (memory)
    from editmind.chromax_hybrid import BGMv2
    shared_bgmv2 = BGMv2()
    engines = {m: HybridEngine(bgmv2=shared_bgmv2) for m in MODES if m != "original"}
    prevs = {m: (None, None) for m in engines}
    flicker = {m: [] for m in engines}

    crop_sheet_tiles: dict[str, list] = {label: [] for *_, label in crops}

    import itertools
    n_frames = 0
    for i, frame in enumerate(itertools.chain([first], frame_iter)):
        n_frames += 1
        tiles = {"original": frame}
        for mode, eng in engines.items():
            prev_f, prev_a = prevs[mode]
            alpha, fg, stats, algo = eng.process_frame(
                frame, prev_f, prev_a, force=mode, plate_video=None)
            if prev_a is not None:
                flicker[mode].append(float(np.abs(alpha - prev_a).mean()))
            prevs[mode] = (frame, alpha)
            bg2 = contact_shadow(bg, alpha)
            fg2 = selective_color_match(fg, bg, alpha)
            fg2 = environmental_tint(fg2, bg, alpha)
            fg2 = adaptive_light_wrap(fg2, bg, alpha)
            tiles[mode] = composite(fg2, bg2, alpha)
        quad = np.concatenate([
            np.concatenate([tiles["original"], tiles["traditional"]], axis=1),
            np.concatenate([tiles["ai"], tiles["hybrid"]], axis=1)], axis=0)
        grid.write(quad)
        for m in MODES:
            per_mode[m].write(tiles[m])
        if i == crop_idx:
            for x, y, cw, ch, label in crops:
                for m in MODES:
                    tile = tiles[m][y:y + ch, x:x + cw]
                    crop_sheet_tiles[label].append(
                        (np.clip(tile, 0, 1) * 255).astype(np.uint8))

    grid.close()
    for wr in per_mode.values():
        wr.close()

    for label, tile_list in crop_sheet_tiles.items():
        ch, cw = tile_list[0].shape[:2]
        sheet = np.zeros((ch * 2, cw * 2, 3), np.uint8)
        for k, tile in enumerate(tile_list):
            r, c = divmod(k, 2)
            sheet[r * ch:(r + 1) * ch, c * cw:(c + 1) * cw] = tile
        Image.fromarray(sheet).save(f"{args.out}_crop_{label}.png")

    report = {
        "src": args.src, "frames": n_frames, "fps": fps,
        "scale": args.scale,
        "temporal_stability_mean_abs_dalpha": {
            m: round(float(np.mean(v)), 5) if v else None
            for m, v in flicker.items()},
        "crops": [f"{args.out}_crop_{label}.png" for *_, label in crops],
        "layout": "top-left original, top-right traditional, "
                  "bottom-left ai, bottom-right hybrid",
        "timing_label": "CPU (sandbox); GPU-UNVALIDATED on RTX 4050",
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
