"""Timeline renderer. FFmpeg is the media foundation (spec section 26).

Strategy: decode -> trim/select per clip -> concat -> single re-encode.
We re-encode because cuts are rarely keyframe-aligned and frame accuracy
matters more than speed here; stream-copy is a documented future
optimization for keyframe-aligned cuts, not a silent default.

GPU-unvalidated: NVENC (h264_nvenc) is offered via --encoder nvenc but has
NOT been benchmarked on the target RTX 4050 yet. Default is libx264 CPU,
which is the tested path.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from .ffutil import ffpath
from .media import MediaError, probe, require_tool
from .timeline import Timeline


def render(
    timeline: Timeline,
    output_path: str,
    encoder: str = "libx264",
    crf: int = 20,
    preset: str = "veryfast",
    captions_srt: str | None = None,
    width: int | None = None,
    height: int | None = None,
) -> dict:
    """Render a timeline to an MP4. Returns the probed output facts."""
    require_tool("ffmpeg")
    if not timeline.clips:
        raise MediaError("timeline has no clips - nothing to render")
    src = timeline.source_path
    if not Path(src).exists():
        raise MediaError(f"source not found: {src}")

    info = probe(src)
    n = len(timeline.clips)

    # filter_complex: trim each clip on both streams, then concat.
    parts: list[str] = []
    concat_inputs = ""
    for i, clip in enumerate(timeline.clips):
        v_label = f"v{i}"
        a_label = f"a{i}"
        parts.append(
            f"[0:v]trim=start={clip.source_start:.6f}:end={clip.source_end:.6f},"
            f"setpts=PTS-STARTPTS[{v_label}]"
        )
        if info.has_audio:
            parts.append(
                f"[0:a]atrim=start={clip.source_start:.6f}:end={clip.source_end:.6f},"
                f"asetpts=PTS-STARTPTS[{a_label}]"
            )
        concat_inputs += f"[{v_label}]" + (f"[{a_label}]" if info.has_audio else "")

    streams = "v" + ("a" if info.has_audio else "")
    parts.append(f"{concat_inputs}concat=n={n}:v=1:a={1 if info.has_audio else 0}[vcat]{'[acat]' if info.has_audio else ''}")

    final_v = "vcat"
    filters: list[str] = []
    if width and height:
        filters.append(f"scale={width}:{height}")
    if captions_srt:
        # libass handles Arabic shaping/RTL. ffpath keeps separators as
        # forward slashes and escapes a Windows drive colon, which the
        # filter parser would otherwise read as the end of the option name.
        filters.append(f"subtitles='{ffpath(captions_srt)}'")
    if filters:
        parts.append(f"[vcat]{','.join(filters)}[vout]")
        final_v = "vout"

    cmd = ["ffmpeg", "-y", "-hide_banner", "-i", src, "-filter_complex", ";".join(parts)]
    cmd += ["-map", f"[{final_v}]"]
    if info.has_audio:
        cmd += ["-map", "[acat]"]
    venc = "h264_nvenc" if encoder == "nvenc" else "libx264"
    cmd += ["-c:v", venc]
    if venc == "libx264":
        cmd += ["-crf", str(crf), "-preset", preset]
    else:
        cmd += ["-cq", str(crf), "-preset", "p4"]  # GPU-unvalidated defaults
    if info.has_audio:
        cmd += ["-c:a", "aac", "-b:a", "160k"]
    cmd += ["-movflags", "+faststart", output_path]

    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise MediaError(f"ffmpeg render failed:\n{proc.stderr[-1500:]}")

    out_info = probe(output_path)
    expected = timeline.output_duration
    drift = abs(out_info.duration - expected)
    if drift > 0.35:
        raise MediaError(
            f"render validation failed: output duration {out_info.duration:.3f}s "
            f"vs expected {expected:.3f}s (drift {drift:.3f}s)"
        )
    return {
        "output": output_path,
        "duration": out_info.duration,
        "expected_duration": expected,
        "drift": drift,
        "has_audio": out_info.has_audio,
        "has_video": out_info.has_video,
        "width": out_info.width,
        "height": out_info.height,
    }
