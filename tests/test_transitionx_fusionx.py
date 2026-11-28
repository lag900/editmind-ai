"""TransitionX parser + FusionX overlay adapter (clean-room fixtures)."""

import subprocess
from pathlib import Path

import pytest

from editmind import fusionx, transitionx

# clean-room GLSL in the gl-transitions header FORMAT (not copied content)
SAMPLE_GLSL = """// Author: EditMind Test
// License: MIT
// Description: clean-room test crossfade

uniform float progress; // transition progress
uniform float ratio; // viewport ratio

vec4 transition(vec2 uv) {
  return mix(getFromColor(uv), getToColor(uv), progress);
}
"""

NO_HEADER_GLSL = """uniform float progress;
vec4 transition(vec2 uv) {
  return mix(getFromColor(uv), getToColor(uv), progress);
}
"""


def test_parse_transition_headers_and_uniforms():
    meta = transitionx.parse_transition(SAMPLE_GLSL, name="TestFade")
    assert meta["author"] == "EditMind Test"
    assert meta["license"] == "MIT"
    assert meta["has_transition_fn"]
    names = [u["name"] for u in meta["uniforms"]]
    assert "progress" in names and "ratio" in names


def test_missing_license_header_defaults_to_mit_per_repo_rule():
    meta = transitionx.parse_transition(NO_HEADER_GLSL)
    assert meta["license"] == "MIT"


def test_licence_report_counts_real_entries(tmp_path):
    (tmp_path / "a.glsl").write_text(SAMPLE_GLSL)
    (tmp_path / "b.glsl").write_text(NO_HEADER_GLSL)
    entries = transitionx.load_collection(str(tmp_path))
    rep = transitionx.licence_report(entries)
    assert rep["MIT"]["count"] == 2


def test_render_command_is_constructed_not_executed():
    cmd = transitionx.render_command("t.glsl", "a.mp4", "b.mp4", "o.mp4")
    assert "gltransition" in " ".join(cmd)
    # GPU-unvalidated: this is a command builder, no execution claim


@pytest.fixture(scope="module")
def overlay_pair(tmp_path_factory):
    d = tmp_path_factory.mktemp("fusionx")
    base, ov = str(d / "base.mp4"), str(d / "leak.mp4")
    fusionx._run(["-f", "lavfi", "-i",
                  "testsrc2=size=320x180:rate=24:duration=2",
                  "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt",
                  "yuv420p", base])
    # synthetic "light leak": bright radial blob sweeping across black
    fusionx._run(["-f", "lavfi", "-i",
                  "gradients=size=160x180:rate=24:duration=1:c0=white:c1=white",
                  "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt",
                  "yuv420p", ov])
    return base, ov


def test_screen_blend_brightens(overlay_pair, tmp_path):
    base, ov = overlay_pair
    out = str(tmp_path / "fused.mp4")
    facts = fusionx.apply_overlay(base, ov, out, mode="screen")
    assert facts["width"] == 320 and facts["height"] == 180
    assert 1.8 < facts["duration"] < 2.2
    # screen blend can only brighten: mean luma must not drop
    assert fusionx.mean_luma(out) >= fusionx.mean_luma(base)


def test_opacity_validation(overlay_pair, tmp_path):
    base, ov = overlay_pair
    with pytest.raises(Exception):
        fusionx.apply_overlay(base, ov, str(tmp_path / "x.mp4"), opacity=0)
