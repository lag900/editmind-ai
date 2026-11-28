"""ChromaX: traditional chroma-key stage (Phase 3 primary priority).

CPU-only traditional keying built on ffmpeg chromakey/colorkey + despill.
Every stage renders a REAL video file a human can inspect:
original, alpha matte, foreground (RGBA), spill-suppression comparison,
and final composite. Temporal stability and residual spill are measured
numerically from decoded pixels, never asserted without evidence.

GPU paths (OpenCL colorkey, AI matting) are out of scope here and remain
GPU-unvalidated until benchmarked on the user's RTX 4050.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from .media import MediaError, probe, require_tool

DEFAULT_KEY = "0x00FF00"


def _run(args: list[str]) -> None:
    require_tool("ffmpeg")
    proc = subprocess.run(["ffmpeg", "-y", "-hide_banner", *args],
                          capture_output=True, text=True)
    if proc.returncode != 0:
        raise MediaError(f"ffmpeg failed: {proc.stderr[-800:]}")


def _facts(path: str) -> dict:
    info = probe(path)
    return {"output": path, "duration": round(info.duration, 3),
            "width": info.width, "height": info.height,
            "has_audio": info.has_audio}


def generate_synthetic_green(out: str, duration: float = 2.0,
                             size: str = "320x180", fps: int = 24,
                             detail: bool = False) -> dict:
    """Synthetic green-screen source. `detail` adds thin lines and a
    semi-transparent panel so edge and spill behaviour are exercised."""
    w, h = size.split("x")
    fg = f"testsrc2=size={int(w)//2}x{int(h)//2}:rate={fps}:duration={duration}"
    filters = (
        f"color={DEFAULT_KEY}:size={size}:rate={fps}:duration={duration}[bg];"
        f"{fg}[card];"
        f"[bg][card]overlay=x='40+30*sin(2*PI*t/{duration})':y=30")
    if detail:
        # fine hair-like lines (1px grid) + a half-transparent white panel
        filters = (
            filters + "[base];"
            f"color=white@0.5:size={int(w)//3}x{int(h)//2}:rate={fps}:"
            f"duration={duration},format=rgba[glass];"
            f"[base][glass]overlay=x={int(w)//2}:y=20,"
            f"drawgrid=width=8:height=8:thickness=1:color=black@0.6")
    _run(["-f", "lavfi", "-i", filters,
          "-c:v", "libx264", "-preset", "veryfast",
          "-crf", "18", "-pix_fmt", "yuv420p", out])
    return _facts(out)


def extract_matte(src: str, out: str, key_color: str = DEFAULT_KEY,
                  similarity: float = 0.10, blend: float = 0.05) -> dict:
    """Alpha matte as a grayscale video (white = keep, black = drop)."""
    _run(["-i", src, "-vf",
          f"chromakey={key_color}:{similarity}:{blend},format=yuva420p,alphaextract,format=gray",
          "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
          "-pix_fmt", "yuv420p", out])
    return _facts(out)


def key_foreground(src: str, out: str, key_color: str = DEFAULT_KEY,
                   similarity: float = 0.10, blend: float = 0.05,
                   despill: bool = True) -> dict:
    """Keyed foreground with a real alpha channel (qtrle .mov, argb)."""
    vf = f"chromakey={key_color}:{similarity}:{blend}"
    if despill:
        vf += ",despill=type=green"
    _run(["-i", src, "-vf", vf + ",format=argb", "-c:v", "qtrle", out])
    return _facts(out)


def composite_over(src: str, background: str, out: str,
                   key_color: str = DEFAULT_KEY, similarity: float = 0.10,
                   blend: float = 0.05, despill: bool = True) -> dict:
    """Final composite of the keyed foreground over a background video."""
    vf = (f"[0:v]chromakey={key_color}:{similarity}:{blend}"
          f"{',despill=type=green' if despill else ''}[fg];"
          f"[1:v][fg]overlay=0:0:format=yuv420[v]")
    _run(["-i", src, "-i", background, "-filter_complex", vf,
          "-map", "[v]", "-c:v", "libx264", "-preset", "veryfast",
          "-crf", "18", out])
    return _facts(out)


def spill_comparison(src: str, background: str, out: str,
                     key_color: str = DEFAULT_KEY, similarity: float = 0.10,
                     blend: float = 0.05) -> dict:
    """Side-by-side composite: left without despill, right with despill."""
    fc = (
        f"[0:v]split[a][b];"
        f"[a]chromakey={key_color}:{similarity}:{blend}[raw];"
        f"[b]chromakey={key_color}:{similarity}:{blend},despill=type=green[ds];"
        f"[1:v]split[bga][bgb];"
        f"[bga][raw]overlay=0:0:format=yuv420[left];"
        f"[bgb][ds]overlay=0:0:format=yuv420[right];"
        f"[left][right]hstack[v]")
    _run(["-i", src, "-i", background, "-filter_complex", fc,
          "-map", "[v]", "-c:v", "libx264", "-preset", "veryfast",
          "-crf", "18", out])
    return _facts(out)


def _gray_frames(path: str) -> tuple[list[bytes], int, int]:
    info = probe(path)
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", path,
         "-f", "rawvideo", "-pix_fmt", "gray", "-"],
        capture_output=True)
    if proc.returncode != 0:
        raise MediaError("failed to decode grayscale frames")
    frame_bytes = info.width * info.height
    data = proc.stdout
    frames = [data[i:i + frame_bytes]
              for i in range(0, len(data) - frame_bytes + 1, frame_bytes)]
    return frames, info.width, info.height


def matte_stats(matte_path: str) -> dict:
    """Numeric matte quality: fraction transparent / opaque / soft-edge."""
    frames, w, h = _gray_frames(matte_path)
    if not frames:
        raise MediaError("matte has no frames")
    total = len(frames) * w * h
    transparent = sum(b < 16 for f in frames for b in f)
    opaque = sum(b > 240 for f in frames for b in f)
    soft = total - transparent - opaque
    return {"frames": len(frames),
            "transparent_frac": round(transparent / total, 4),
            "opaque_frac": round(opaque / total, 4),
            "soft_edge_frac": round(soft / total, 4)}


def temporal_stability(matte_path: str) -> dict:
    """Mean absolute frame-to-frame matte difference. Lower is steadier;
    a keyed static region should sit near zero except at real motion."""
    frames, w, h = _gray_frames(matte_path)
    if len(frames) < 2:
        return {"frames": len(frames), "mean_abs_diff": 0.0}
    diffs = []
    for prev, cur in zip(frames, frames[1:]):
        diffs.append(sum(abs(a - b) for a, b in zip(prev, cur)) / len(prev))
    return {"frames": len(frames),
            "mean_abs_diff": round(sum(diffs) / len(diffs), 3)}


def residual_spill(composite_path: str, frames: int = 8,
                   top_fraction: float = 0.05) -> float:
    """Green spill at the keyed subject: mean of the top `top_fraction`
    green-dominance values (G - max(R,B)) across sampled frames. Averaging
    all pixels would drown the thin edge band in clean background, so the
    metric reports the worst spill pixels, where spill actually lives."""
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", composite_path,
         "-frames:v", str(frames), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True)
    if proc.returncode != 0 or not proc.stdout:
        raise MediaError("failed to decode composite for spill metric")
    data = proc.stdout
    vals = sorted((data[i + 1] - max(data[i], data[i + 2])
                   for i in range(0, len(data) - 2, 3)), reverse=True)
    keep = max(int(len(vals) * top_fraction), 1)
    return round(sum(vals[:keep]) / keep, 3)


def full_stage(src: str, background: str, workdir: str,
               key_color: str = DEFAULT_KEY) -> dict:
    """Run the whole ChromaX stage and return every artifact + metric."""
    wd = Path(workdir)
    wd.mkdir(parents=True, exist_ok=True)
    paths = {k: str(wd / f"{k}.{ext}") for k, ext in {
        "matte": "mp4", "foreground": "mov", "composite": "mp4",
        "spill_comparison": "mp4"}.items()}
    result = {
        "matte": extract_matte(src, paths["matte"], key_color),
        "foreground": key_foreground(src, paths["foreground"], key_color),
        "composite": composite_over(src, background, paths["composite"],
                                    key_color),
        "spill_comparison": spill_comparison(src, background,
                                             paths["spill_comparison"],
                                             key_color),
    }
    result["metrics"] = {
        "matte": matte_stats(paths["matte"]),
        "temporal_stability": temporal_stability(paths["matte"]),
        "residual_spill_despilled": residual_spill(paths["composite"]),
    }
    (wd / "chromax_report.json").write_text(json.dumps(result, indent=1))
    return result
