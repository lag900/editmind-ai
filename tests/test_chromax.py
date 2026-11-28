"""ChromaX traditional keying: real rendered outputs, pixel-measured metrics."""

import json
import subprocess
from pathlib import Path

import pytest

from editmind import chromax
from editmind.skills.engine import execute_skill
from editmind.skills.registry import SkillRegistry

WORK = Path("/tmp/chromax-tests")


@pytest.fixture(scope="module")
def sources():
    WORK.mkdir(parents=True, exist_ok=True)
    green = str(WORK / "green.mp4")
    bg = str(WORK / "bg.mp4")
    if not Path(green).exists():
        chromax.generate_synthetic_green(green, duration=1.0, size="160x90")
        subprocess.run(
            ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
             "-f", "lavfi", "-i",
             "gradients=size=160x90:duration=1:rate=24:c0=0x304060:c1=0xA0C0E0",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
             "-pix_fmt", "yuv420p", bg], check=True)
    return {"green": green, "bg": bg}


def test_synthetic_source_is_probeable(sources):
    info = chromax.probe(sources["green"])
    assert info.width == 160 and info.height == 90
    assert 0.9 < info.duration < 1.2


def test_matte_separates_foreground_from_green(sources):
    matte = str(WORK / "matte.mp4")
    chromax.extract_matte(sources["green"], matte)
    stats = chromax.matte_stats(matte)
    # card occupies ~25% of the frame; green must key out transparent
    assert stats["transparent_frac"] > 0.5
    assert 0.1 < stats["opaque_frac"] < 0.4
    assert stats["soft_edge_frac"] < 0.05


def test_foreground_carries_real_alpha(sources):
    fg = str(WORK / "fg.mov")
    chromax.key_foreground(sources["green"], fg)
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=pix_fmt", "-of", "csv=p=0", fg],
        capture_output=True, text=True)
    assert out.stdout.strip() == "argb"


def test_composite_has_no_green_spill(sources):
    comp = str(WORK / "comp.mp4")
    chromax.composite_over(sources["green"], sources["bg"], comp)
    # worst-pixel green dominance stays low after despill
    assert chromax.residual_spill(comp) < 40.0


def test_despill_reduces_residual_green(sources):
    # the detail variant's half-transparent glass panel carries real spill
    detail = str(WORK / "green_detail_spill.mp4")
    chromax.generate_synthetic_green(detail, duration=1.0, size="160x90",
                                     detail=True)
    raw = str(WORK / "comp_raw.mp4")
    ds = str(WORK / "comp_ds.mp4")
    chromax.composite_over(detail, sources["bg"], raw, despill=False)
    chromax.composite_over(detail, sources["bg"], ds, despill=True)
    spill_raw, spill_ds = chromax.residual_spill(raw), chromax.residual_spill(ds)
    assert spill_ds < spill_raw


def test_temporal_stability_is_measured(sources):
    matte = str(WORK / "matte_ts.mp4")
    chromax.extract_matte(sources["green"], matte)
    ts = chromax.temporal_stability(matte)
    # the card moves, so diff is positive, but the keyed frame must be steady
    assert 0.0 < ts["mean_abs_diff"] < 20.0
    assert ts["frames"] >= 20


def test_detail_variant_keeps_edge_texture(sources):
    detail = str(WORK / "green_detail.mp4")
    chromax.generate_synthetic_green(detail, duration=1.0, size="160x90",
                                     detail=True)
    matte = str(WORK / "matte_detail.mp4")
    chromax.extract_matte(detail, matte)
    stats = chromax.matte_stats(matte)
    # grid lines + glass panel add kept content over the green area
    assert stats["opaque_frac"] > 0.3
    assert stats["transparent_frac"] > 0.1


def test_skills_registered_and_executable(sources):
    registry = SkillRegistry()
    for sid in ("SKILL_281", "SKILL_282"):
        assert registry.get(sid)["implementation_status"] == "UNIT_TESTED"
    r281 = execute_skill(registry, "SKILL_281",
                         context={"input": sources["green"],
                                  "output": str(WORK / "s281.mp4")})
    assert r281.status == "success" and "matte" in r281.output
    r282 = execute_skill(registry, "SKILL_282",
                         context={"input": sources["green"],
                                  "output": str(WORK / "s282.mov")})
    assert r282.status == "success"
    assert registry.get("SKILL_285")["implementation_status"] == "UNIT_TESTED"
    r285 = execute_skill(registry, "SKILL_285",
                         context={"input": sources["green"],
                                  "background": sources["bg"],
                                  "output": str(WORK / "s285.mp4")})
    assert r285.status == "success" and "residual_spill" in r285.output
