"""TransitionX real GLSL execution on software GL (llvmpipe)."""

import subprocess
from pathlib import Path

import pytest

moderngl = pytest.importorskip("moderngl", reason="software GL not available")

from editmind.transitionx_render import render_transition

WIPE_GLSL = """// Author: EditMind Test
// License: MIT
uniform float progress;
uniform float ratio;
vec4 transition(vec2 uv) {
  return uv.x < progress ? getToColor(uv) : getFromColor(uv);
}
"""


@pytest.fixture(scope="module")
def sources(tmp_path_factory):
    d = tmp_path_factory.mktemp("txr")
    paths = []
    for name, lavfi in [("a", "color=red:size=160x90:rate=12:duration=1"),
                        ("b", "color=blue:size=160x90:rate=12:duration=1")]:
        p = str(d / f"{name}.mp4")
        subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                        "-f", "lavfi", "-i", lavfi, "-c:v", "libx264",
                        "-preset", "veryfast", "-pix_fmt", "yuv420p", p],
                       check=True)
        paths.append(p)
    glsl = d / "wipe.glsl"
    glsl.write_text(WIPE_GLSL)
    return paths[0], paths[1], str(glsl)


def _mean_rgb(path, t):
    out = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-ss", str(t),
         "-i", path, "-frames:v", "1", "-f", "rawvideo", "-pix_fmt",
         "rgb24", "-"], capture_output=True).stdout
    n = len(out) // 3
    return (sum(out[0::3]) / n, sum(out[1::3]) / n, sum(out[2::3]) / n)


def test_transition_really_wipes(sources):
    a, b, glsl = sources
    out = str(Path(a).parent / "wipe.mp4")
    r = render_transition(glsl, a, b, out, frames=12, size=(160, 90), fps=12)
    assert r["frames_rendered"] == 12
    start = _mean_rgb(out, 0.05)
    end = _mean_rgb(out, 0.9)
    # first frame is source A (red), last is source B (blue)
    assert start[0] > start[2]   # red dominant
    assert end[2] > end[0]       # blue dominant
    assert r["gpu_status"].startswith("GPU-unvalidated")


@pytest.fixture(scope="module")
def bars(tmp_path_factory):
    """Orientation-sensitive sources: red top half / blue bottom half."""
    import numpy as np
    d = tmp_path_factory.mktemp("txr_bars")
    paths = []
    for name, top in (("a", (255, 0, 0)), ("b", (0, 255, 0))):
        img = np.zeros((120, 160, 3), np.uint8)
        img[:60] = top
        img[60:] = (0, 0, 255)
        p = str(d / f"{name}.mp4")
        subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "160x120",
                        "-r", "10", "-i", "-", "-c:v", "libx264",
                        "-pix_fmt", "yuv420p", p],
                       input=np.tile(img, (30, 1, 1)).tobytes(), check=True)
        paths.append(p)
    return paths[0], paths[1]


def _top_bottom(path):
    out = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", path,
         "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True).stdout
    import numpy as np
    img = np.frombuffer(out, np.uint8).reshape(120, 160, 3)
    return img[5, 5], img[114, 5]


def test_transition_preserves_orientation(bars, tmp_path):
    """Regression: the rendered transition was vertically flipped (GL read
    assumed bottom-up; moderngl fbo.read is already top-to-bottom). Solid
    colour sources cannot detect a flip - bars can."""
    from editmind.executor import GLSL_DIR
    a, b = bars
    out = str(tmp_path / "bars_out.mp4")
    render_transition(str(GLSL_DIR / "BandWipe.glsl"), a, b, out,
                      frames=12, size=(160, 120), fps=10)
    top, bottom = _top_bottom(out)
    assert top[0] > top[2]      # red top preserved
    assert bottom[2] > bottom[0]  # blue bottom preserved
