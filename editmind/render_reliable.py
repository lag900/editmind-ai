"""Reliable chunked rendering (Phase 5B, section 10).

Failure modes this guards against, all observed in production:
  * ffmpeg killed mid-write by the sandbox wall clock -> mdat without moov
    (file exists, looks plausible, is unplayable).
  * filter graphs with infinite -stream_loop inputs never terminate
    without an explicit -t on the output.
  * a partial encode finalized by SIGTERM -> valid mp4, silently short.

Rules: a chunk is valid only when its container probes, its video
duration matches the requested span within tolerance, its frame count
matches fps*span within tolerance, and (when audio is expected) its
audio stream duration matches too. The final file is the concat of
valid chunks, re-validated end to end, and only then moved into place.
A render is never reported successful from a file that merely exists.
"""
from __future__ import annotations

import json
import math
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from .ffutil import concat_line


class RenderIntegrityError(RuntimeError):
    """A chunk or the final output failed validation."""


@dataclass
class ChunkResult:
    index: int
    start: float
    end: float
    path: str
    video_duration: float
    audio_duration: float | None
    frame_count: int
    reused: bool = False


@dataclass
class RenderReport:
    output: str
    expected_duration: float
    actual_duration: float
    audio_duration: float | None
    frame_count: int
    chunks: list[ChunkResult] = field(default_factory=list)
    ok: bool = False


def probe_streams(path: str) -> dict:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json",
         "-show_format", "-show_streams", path],
        capture_output=True, text=True)
    if r.returncode != 0:
        raise RenderIntegrityError(f"ffprobe failed on {path}: {r.stderr[:200]}")
    d = json.loads(r.stdout)
    out = {"video": None, "audio": None}
    for s in d.get("streams", []):
        if s.get("codec_type") == "video" and out["video"] is None:
            out["video"] = s
        elif s.get("codec_type") == "audio" and out["audio"] is None:
            out["audio"] = s
    out["format"] = d.get("format", {})
    if out["video"] is None:
        raise RenderIntegrityError(f"no video stream in {path}")
    return out


def count_frames(path: str) -> int:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0",
         "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", path],
        capture_output=True, text=True)
    if r.returncode != 0 or not r.stdout.strip().isdigit():
        raise RenderIntegrityError(f"frame count failed on {path}")
    return int(r.stdout.strip())


def _stream_duration(stream: dict | None) -> float | None:
    if stream is None:
        return None
    try:
        return float(stream["duration"])
    except (KeyError, ValueError):
        return None


def validate_chunk(path: str, start: float, end: float, fps: float,
                   expect_audio: bool, tol: float = 0.15) -> ChunkResult:
    """Raise unless the chunk truly covers [start, end)."""
    st = probe_streams(path)
    vdur = _stream_duration(st["video"])
    if vdur is None:
        vdur = float(st["format"].get("duration", 0))
    want = end - start
    if abs(vdur - want) > tol:
        raise RenderIntegrityError(
            f"chunk {path} duration {vdur:.3f}s != requested {want:.3f}s")
    frames = count_frames(path)
    want_frames = int(round(want * fps))
    if abs(frames - want_frames) > max(1, 0.05 * want_frames):
        raise RenderIntegrityError(
            f"chunk {path} frames {frames} != expected {want_frames}")
    adur = _stream_duration(st["audio"])
    if expect_audio:
        if adur is None:
            raise RenderIntegrityError(f"chunk {path} missing audio stream")
        if abs(adur - want) > tol + 0.2:  # aac priming slack
            raise RenderIntegrityError(
                f"chunk {path} audio {adur:.3f}s != video {vdur:.3f}s")
    return ChunkResult(index=-1, start=start, end=end, path=path,
                       video_duration=vdur, audio_duration=adur,
                       frame_count=frames)


def render_chunked(build_cmd, output: str, total_duration: float, fps: float,
                   workdir: str, expect_audio: bool = True,
                   chunk_seconds: float = 12.0,
                   max_chunk_wall: float = 110.0) -> RenderReport:
    """Render [0, total_duration) in validated chunks, concat, re-validate.

    build_cmd(start, end, chunk_path) -> argv list for one chunk. It MUST
    bound the output (an explicit -t): graphs with infinite inputs do not
    terminate on their own (observed hang). Chunks are rendered to
    workdir and reused on re-run only if they still validate (resume).
    """
    wd = Path(workdir)
    wd.mkdir(parents=True, exist_ok=True)
    chunks: list[ChunkResult] = []
    spans = []
    t = 0.0
    while t < total_duration - 1e-6:
        spans.append((t, min(total_duration, t + chunk_seconds)))
        t += chunk_seconds
    for i, (s, e) in enumerate(spans):
        cp = str(wd / f"chunk_{i:03d}.mp4")
        if Path(cp).exists():
            try:
                res = validate_chunk(cp, s, e, fps, expect_audio)
                res.index = i
                res.reused = True
                chunks.append(res)
                continue
            except RenderIntegrityError:
                Path(cp).unlink()  # stale or partial: re-render
        cmd = build_cmd(s, e, cp)
        r = subprocess.run(cmd, capture_output=True, text=True,
                           timeout=max_chunk_wall)
        if r.returncode != 0:
            raise RenderIntegrityError(
                f"chunk {i} ffmpeg rc={r.returncode}: {r.stderr[-300:]}")
        res = validate_chunk(cp, s, e, fps, expect_audio)
        res.index = i
        chunks.append(res)
    lst = wd / "concat.txt"
    lst.write_text("".join(concat_line(c.path) for c in chunks))
    tmp_out = str(wd / "final.tmp.mp4")
    r = subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
         "-i", str(lst), "-c", "copy", "-movflags", "+faststart", tmp_out],
        capture_output=True, text=True)
    if r.returncode != 0:
        raise RenderIntegrityError(f"concat failed: {r.stderr[-300:]}")
    fin = validate_chunk(tmp_out, 0.0, total_duration, fps, expect_audio,
                         tol=0.25)
    shutil.move(tmp_out, output)
    return RenderReport(
        output=output, expected_duration=total_duration,
        actual_duration=fin.video_duration, audio_duration=fin.audio_duration,
        frame_count=fin.frame_count, chunks=chunks, ok=True)
