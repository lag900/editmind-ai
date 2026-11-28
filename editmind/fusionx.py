"""FusionX: overlay fusion (light leaks, film burns) via ffmpeg blend.

CPU-testable: blend=screen over a base video. Overlays come from verified
CC0 sources per the acquisition plan (Clipabay seed); tests synthesize
their own overlay so nothing is downloaded.
"""

from __future__ import annotations

import subprocess

from .media import MediaError, probe, require_tool


def _run(args: list[str]) -> None:
    require_tool("ffmpeg")
    proc = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel",
                           "error", *args], capture_output=True, text=True)
    if proc.returncode != 0:
        raise MediaError(f"ffmpeg failed: {proc.stderr[-400:]}")


def apply_overlay(base: str, overlay: str, out: str,
                  mode: str = "screen", opacity: float = 1.0) -> dict:
    """Composite an overlay clip over base with a blend mode (screen for
    light leaks). Overlay is looped/truncated to the base duration."""
    if not 0.0 < opacity <= 1.0:
        raise MediaError("opacity must be in (0, 1]")
    binfo = probe(base)
    # blend requires matching geometry: scale the overlay to the base;
    # trim it to the base duration (-shortest never terminates on a
    # stream_loop'd input)
    fc = (f"[1:v]scale={binfo.width}:{binfo.height},"
          f"trim=duration={binfo.duration},setpts=PTS-STARTPTS,"
          f"format=rgba,colorchannelmixer=aa={opacity}[ov];"
          f"[0:v][ov]blend=all_mode={mode}:all_opacity=1,format=yuv420p[v]")
    _run(["-i", base, "-stream_loop", "-1", "-i", overlay,
          "-filter_complex", fc, "-map", "[v]",
          "-t", str(binfo.duration),
          "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", out])
    info = probe(out)
    return {"output": out, "duration": round(info.duration, 3),
            "width": info.width, "height": info.height}


def mean_luma(path: str, frames: int = 4) -> float:
    """Mean luma of sampled frames — evidence the blend actually landed."""
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", path,
         "-frames:v", str(frames), "-f", "rawvideo", "-pix_fmt", "gray", "-"],
        capture_output=True)
    if proc.returncode != 0 or not proc.stdout:
        raise MediaError("failed to decode for luma check")
    data = proc.stdout
    return round(sum(data) / len(data), 2)
