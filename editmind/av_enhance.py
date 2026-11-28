"""Local audio / lighting / reframe enhancement (practice-clip pipeline).

Everything measured before/after, everything local:
  - audio: high-pass + FFT denoiser + presence EQ + speech compression
    (loudness stays with the A4 loudnorm master gate downstream)
  - lighting: normalize (linked-channel dynamic range stretch, temporally
    smoothed so it cannot pump) + mild saturation/gamma, parameters from
    measured frame luma percentiles
  - reframe: constant-size crop window that pans to keep the main
    speaker framed (headroom rule); track comes from BGMv2 person
    mattes at low res, smoothed and velocity-limited like a human op.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np


def measure_audio(path: str) -> dict:
    r = subprocess.run(
        ["ffmpeg", "-i", path, "-af", "astats=metadata=1", "-f", "null", "-"],
        capture_output=True, text=True)
    out = {}
    for line in r.stderr.splitlines():
        if "RMS level dB" in line:
            out["rms_db"] = round(float(line.rsplit(" ", 1)[-1]), 2)
        elif "Peak level dB" in line:
            out["peak_db"] = round(float(line.rsplit(" ", 1)[-1]), 2)
    return out


def audio_filter_chain() -> str:
    """Speech cleanup for a room-tone webcam mic. Conservative constants;
    the point is audibly cleaner voice, not a processed sound."""
    return ("highpass=f=70,"
            "afftdn=nr=12:nf=-28,"
            "equalizer=f=200:t=q:w=1:g=-2,"
            "equalizer=f=3200:t=q:w=1.2:g=2.5,"
            "acompressor=threshold=-20dB:ratio=2.5:attack=12:release=180:"
            "makeup=2")


def apply_audio_enhance(video_in: str, video_out: str) -> dict:
    before = measure_audio(video_in)
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", video_in,
         "-af", audio_filter_chain(), "-c:v", "copy", "-c:a", "aac",
         "-b:a", "192k", video_out], check=True)
    after = measure_audio(video_out)
    return {"chain": audio_filter_chain(), "before": before, "after": after}


def _sample_luma(video: str, duration: float) -> dict:
    from .chromax_hybrid import decode_frames
    vals = []
    n = 6
    for i in range(n):
        t = 0.5 + i * max(0.4, (duration - 1.0) / n)
        for fr in decode_frames(video, start=t, duration=0.06,
                                max_frames=1, scale=0.25):
            y = (0.2126 * fr[..., 0] + 0.7152 * fr[..., 1]
                 + 0.0722 * fr[..., 2])
            vals.append((float(np.mean(y)), float(np.percentile(y, 5)),
                         float(np.percentile(y, 95))))
    if not vals:
        return {"mean": 0.4, "p5": 0.05, "p95": 0.9}
    a = np.array(vals)
    return {"mean": float(a[:, 0].mean()), "p5": float(a[:, 1].mean()),
            "p95": float(a[:, 2].mean())}


def lighting_filter(video: str, duration: float) -> tuple[str, dict]:
    """Measured webcam-lighting improvement. Linked channels (no color
    cast on skin), temporal smoothing (no pumping), gentle gamma lift
    when the frame is dark, mild saturation for flat webcam color."""
    st = _sample_luma(video, duration)
    gamma = float(np.clip(0.5 / max(st["mean"], 0.1), 0.9, 1.25))
    gamma = round(gamma, 3)
    sat = 1.1 if st["mean"] < 0.5 else 1.05
    filt = (f"normalize=smoothing=60:independence=0.0,"
            f"eq=gamma={gamma}:saturation={sat}")
    st["gamma"] = gamma
    st["saturation"] = sat
    return filt, st


def main_subject_track(video: str, fps: float = 5.0, scale: float = 0.5,
                       smooth: int = 9) -> dict:
    """Per-sample main-speaker bbox (largest matte component), smoothed.

    Uses BGMv2 with a temporal-median plate at low res; returns the
    trajectory plus the plate validity. The largest connected component
    is the main speaker (a second person in the background is ignored).
    """
    from scipy import ndimage
    from .chromax_hybrid import (BGMv2, decode_frames,
                                 estimate_plate_from_video, temporal_smooth)
    from .media import probe
    info = probe(video)
    plate = estimate_plate_from_video(video, 0.0, min(47.0, info.duration))
    if plate is None:
        return {"ok": False, "reason": "no valid plate (subject static)"}
    model = BGMv2()
    src_fps = 30.0
    stride = max(1, round(src_fps / fps))
    boxes, prev_a, prev_f = [], None, None
    for fi, frame in enumerate(decode_frames(
            video, duration=info.duration,
            max_frames=int(info.duration * src_fps + 2), scale=scale)):
        if fi % stride:
            continue
        alpha, _ = model.matte(frame, plate)
        alpha = temporal_smooth(alpha, prev_a, frame, prev_f)
        prev_a, prev_f = alpha, frame
        hard = alpha > 0.5
        lab, n = ndimage.label(hard)
        if n == 0:
            boxes.append(None)
            continue
        sizes = ndimage.sum(hard, lab, range(1, n + 1))
        k = int(np.argmax(sizes)) + 1
        ys, xs = np.nonzero(lab == k)
        boxes.append((float(xs.min()) / scale, float(ys.min()) / scale,
                      float(xs.max()) / scale, float(ys.max()) / scale))
    # fill gaps with nearest valid, then median-smooth each coordinate
    valid = [b for b in boxes if b]
    if len(valid) < 3:
        return {"ok": False, "reason": "subject found in too few frames"}
    filled = []
    for i, b in enumerate(boxes):
        if b is not None:
            filled.append(b)
            continue
        prev = next((boxes[j] for j in range(i - 1, -1, -1) if boxes[j]),
                    None)
        filled.append(prev or valid[0])
    arr = np.array(filled)
    for c in range(4):
        arr[:, c] = ndimage.median_filter(arr[:, c], size=smooth)
    return {"ok": True, "fps": fps, "width": info.width,
            "height": info.height, "boxes": arr.tolist()}


def reframe_filter(track: dict, occupy: float = 0.62,
                   max_speed: float = 0.12) -> tuple[str, dict]:
    """Constant-size crop window panning with the speaker + scale back.
    x/y are piecewise-linear expressions of t (waypoints every second,
    velocity-limited), so a single ffmpeg pass renders it.

    Framing rules (measured on the practice clips): the crop must be big
    enough that even lean-in frames keep headroom (p90 of person height,
    not the median), the full bbox stays inside the crop with a side
    margin whenever it fits, and the head keeps 16% headroom on top."""
    W, H = track["width"], track["height"]
    boxes = np.array(track["boxes"])
    fps = track["fps"]
    heights = boxes[:, 3] - boxes[:, 1]
    hp = float(np.median(heights))
    hp90 = float(np.percentile(heights, 90))
    ch = float(np.clip(hp / occupy, 0.55 * H, H))
    # lean-in guard: even the tallest observed bbox keeps ~28% headroom
    ch = max(ch, min(H, hp90 / 0.72))
    cw = ch * W / H
    if cw > W:
        cw = float(W)
        ch = W * H / W
    cw, ch = int(cw) & ~1, int(ch) & ~1

    # waypoints every 1s, velocity-limited pan
    step = max(1, int(fps))
    t_max = (len(boxes) - 1) / fps
    wps = []
    last_x = last_y = None
    side_m = 0.04 * W
    for i in range(0, len(boxes), step):
        x0, y0, x1, y1 = boxes[i]
        cx = (x0 + x1) / 2
        top = y0
        if (x1 - x0) + 2 * side_m <= cw:
            # keep the whole bbox inside with a side margin when it fits
            x = float(np.clip(cx - cw / 2, x1 + side_m - cw, x0 - side_m))
        else:
            x = cx - cw / 2
        x = float(np.clip(x, 0, W - cw))
        y = float(np.clip(top - 0.16 * ch, 0, H - ch))
        t = i / fps
        if last_x is not None:
            dt = t - wps[-1][0]
            vx = max_speed * W * dt
            vy = max_speed * H * dt
            x = float(np.clip(x, last_x - vx, last_x + vx))
            y = float(np.clip(y, last_y - vy, last_y + vy))
        wps.append((t, x, y))
        last_x, last_y = x, y

    def _expr(vals):
        e = f"{vals[-1][1]:.1f}"
        for (t0, v0), (t1, v1) in zip(reversed(vals[:-1]),
                                      reversed(vals[1:])):
            slope = f"{v0:.1f}+({v1 - v0:.1f})*(t-{t0:.3f})/{t1 - t0:.3f}"
            e = f"if(lt(t,{t1:.3f}),{slope},{e})"
        return e

    x_expr = _expr([(t, x) for t, x, _ in wps])
    y_expr = _expr([(t, y) for t, _, y in wps])
    filt = (f"crop=w={cw}:h={ch}:x='{x_expr}':y='{y_expr}',"
            f"scale={W}:{H}")
    stats = {"crop": [cw, ch], "waypoints": len(wps),
             "person_median_height_px": hp, "person_p90_height_px": hp90,
             "occupy_target": occupy}
    return filt, stats
