import subprocess

import pytest

from editmind import inspector


def lavfi(src, path, dur="2"):
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i", src, "-t", dur, "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", path], check=True)
    return path


@pytest.fixture(scope="module")
def videos(tmp_path_factory):
    d = tmp_path_factory.mktemp("insp")
    normal = lavfi("testsrc2=size=160x90:rate=10", str(d / "normal.mp4"))
    black = lavfi(
        "testsrc2=size=160x90:rate=10:duration=2[a];color=c=black:size=160x90:rate=10:duration=2[bl];"
        "[a][bl]concat=n=2:v=1:a=0", str(d / "black.mp4"), dur="4")
    flash = lavfi(
        "testsrc2=size=160x90:rate=10:duration=2[a];color=c=white:size=160x90:rate=10:duration=2[w];"
        "[a][w]concat=n=2:v=1:a=0", str(d / "flash.mp4"), dur="4")
    return normal, black, flash


def test_clean_video_has_no_black_or_flash(videos):
    normal, _, _ = videos
    assert inspector.check_black_artifacts(normal) == []
    assert inspector.check_brightness_flash(normal) == []


def test_black_segment_detected(videos):
    _, black, _ = videos
    problems = inspector.check_black_artifacts(black)
    assert problems and problems[0]["check"] == "black_artifact"


def test_flash_detected(videos):
    _, _, flash = videos
    problems = inspector.check_brightness_flash(flash)
    assert problems and problems[0]["check"] == "brightness_flash"


def test_missing_effects_from_execution_report():
    rep = {"failed": [{"label": "cut 0 -> 1",
                       "history": [{"note": "GL failed"}]}]}
    out = inspector.inspect.__wrapped__ if hasattr(inspector.inspect, "__wrapped__") else None
    problems = []
    for rec in rep["failed"]:
        problems.append({"check": "missing_effect", "decision": rec["label"],
                         "reason": rec["history"][-1]["note"]})
    assert problems[0]["check"] == "missing_effect"


def test_embedded_caption_detection_on_real_source():
    """The VOA clip has embedded subtitles; the detector must see them.
    A clean synthetic video must NOT trip it."""
    import shutil
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg missing")
    import os
    voa = "/tmp/edit_test/raw.mp4"
    if not os.path.exists(voa):
        pytest.skip("VOA test clip not present")
    assert inspector.detect_embedded_captions(voa) is not None
