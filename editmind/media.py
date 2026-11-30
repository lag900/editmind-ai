"""FFmpeg/FFprobe helpers. All media facts come from probing real files."""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path


class MediaError(RuntimeError):
    pass


def require_tool(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise MediaError(
            f"{name} not found on PATH. Install FFmpeg (apt install ffmpeg)."
        )
    return path


@dataclass
class MediaInfo:
    path: str
    duration: float
    width: int | None
    height: int | None
    fps: float | None
    has_video: bool
    has_audio: bool
    video_codec: str | None = None
    audio_codec: str | None = None
    raw: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "path": self.path,
            "duration": self.duration,
            "width": self.width,
            "height": self.height,
            "fps": self.fps,
            "has_video": self.has_video,
            "has_audio": self.has_audio,
            "video_codec": self.video_codec,
            "audio_codec": self.audio_codec,
        }


def _parse_fps(rate: str | None) -> float | None:
    if not rate:
        return None
    try:
        num, den = rate.split("/")
        den = float(den)
        return float(num) / den if den else None
    except (ValueError, ZeroDivisionError):
        return None


def probe(path: str | Path) -> MediaInfo:
    """Probe a media file with ffprobe. Raises MediaError on failure."""
    require_tool("ffprobe")
    path = str(path)
    proc = subprocess.run(
        [
            "ffprobe", "-v", "error", "-print_format", "json",
            "-show_format", "-show_streams", path,
        ],
        capture_output=True, text=True, encoding='utf-8', errors='replace',
    )
    if proc.returncode != 0:
        raise MediaError(f"ffprobe failed for {path}: {proc.stderr.strip()}")
    data = json.loads(proc.stdout)
    streams = data.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    duration = data.get("format", {}).get("duration")
    if duration is None and v:
        duration = v.get("duration")
    if duration is None:
        raise MediaError(f"could not determine duration of {path}")
    return MediaInfo(
        path=path,
        duration=float(duration),
        width=v.get("width") if v else None,
        height=v.get("height") if v else None,
        fps=_parse_fps(v.get("avg_frame_rate")) if v else None,
        has_video=v is not None,
        has_audio=a is not None,
        video_codec=v.get("codec_name") if v else None,
        audio_codec=a.get("codec_name") if a else None,
        raw=data,
    )


def ffmpeg_version() -> str:
    require_tool("ffmpeg")
    out = subprocess.run(
        ["ffmpeg", "-version"], capture_output=True, text=True, encoding="utf-8", errors="replace"
    ).stdout
    return out.splitlines()[0] if out else "unknown"


def has_nvenc() -> bool:
    """True if this FFmpeg build lists an NVENC encoder.

    This only proves the *build* supports NVENC, not that a GPU is
    present - see hardware.doctor() for device detection.
    """
    require_tool("ffmpeg")
    out = subprocess.run(
        ["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True, encoding="utf-8", errors="replace"
    ).stdout
    return "nvenc" in out
