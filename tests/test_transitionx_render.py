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
  return uv.x < 1.0 - progress ? getToColor(uv) : getFromColor(uv);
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
