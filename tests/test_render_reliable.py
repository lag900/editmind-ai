"""Render-integrity: chunked render validates, truncation is caught,
good chunks are reused on resume."""
import subprocess

import pytest

from editmind.render_reliable import (RenderIntegrityError, render_chunked,
                                      validate_chunk)


def _build(s, e, out):
    return ["ffmpeg", "-y", "-loglevel", "error",
            "-f", "lavfi", "-i", "color=red:s=320x240:r=10",
            "-f", "lavfi", "-i", "sine=frequency=440",
            "-t", f"{e - s:.3f}", "-c:v", "libx264", "-preset", "ultrafast",
            "-c:a", "aac", "-shortest", out]


def test_chunked_render_validates(tmp_path):
    rep = render_chunked(_build, str(tmp_path / "out.mp4"), 2.0, 10,
                         str(tmp_path / "w"), chunk_seconds=1.0)
    assert rep.ok and abs(rep.actual_duration - 2.0) < 0.25
    assert rep.frame_count == 20 and len(rep.chunks) == 2


def test_truncated_chunk_rejected(tmp_path):
    rep = render_chunked(_build, str(tmp_path / "out.mp4"), 2.0, 10,
                         str(tmp_path / "w"), chunk_seconds=1.0)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", rep.output,
                    "-t", "0.5", "-c", "copy",
                    str(tmp_path / "w" / "chunk_000.mp4")], check=True)
    with pytest.raises(RenderIntegrityError):
        validate_chunk(str(tmp_path / "w" / "chunk_000.mp4"), 0.0, 1.0, 10,
                       True)
    rep2 = render_chunked(_build, str(tmp_path / "out2.mp4"), 2.0, 10,
                          str(tmp_path / "w"), chunk_seconds=1.0)
    assert rep2.ok and rep2.chunks[0].reused is False
    assert rep2.chunks[1].reused is True
