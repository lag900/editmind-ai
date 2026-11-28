"""Shared fixtures: synthesize real media with FFmpeg for tests.

No fixture is a pre-baked answer: each test file is rendered by ffmpeg at
test time and every assertion re-measures the actual output.
"""

from __future__ import annotations

import subprocess

import pytest

SR = 16000


def _run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    assert proc.returncode == 0, f"ffmpeg fixture build failed:\n{proc.stderr[-800:]}"


@pytest.fixture(scope="session")
def tone_video_with_gaps(tmp_path_factory) -> str:
    """15s 640x360/30fps video; audio = 440Hz tone with 3 loud segments
    (0-3s, 6-9s, 12-15s) and near-silence in between (3-6s, 9-12s at -60dB).

    The 'silent' spans are 3 seconds each, long enough for silencedetect
    with the test thresholds, and short enough to keep tests fast.
    """
    out = tmp_path_factory.mktemp("media") / "tone_gaps.mp4"
    # volume=enable windows keep the tone loud 0-3,6-9,12-15; else -60dB
    vol = "volume='if(between(t,0,3)+between(t,6,9)+between(t,12,15),1,0.001)':eval=frame"
    _run([
        "ffmpeg", "-y", "-hide_banner",
        "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30:duration=15",
        "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate={SR}:duration=15",
        "-af", vol,
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28",
        "-c:a", "aac", "-shortest", str(out),
    ])
    return str(out)


@pytest.fixture(scope="session")
def silent_video(tmp_path_factory) -> str:
    """5s video with a silent audio track."""
    out = tmp_path_factory.mktemp("media") / "silent.mp4"
    _run([
        "ffmpeg", "-y", "-hide_banner",
        "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=30:duration=5",
        "-f", "lavfi", "-i", f"anullsrc=r={SR}:cl=mono:d=5",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28",
        "-c:a", "aac", "-shortest", str(out),
    ])
    return str(out)
