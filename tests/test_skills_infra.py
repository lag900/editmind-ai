"""Infrastructure tests: registry, deps, router, engine, director, librarian."""

import pytest

from editmind.skills.engine import (execute_plan, execute_skill,
                                    validate_params)
from editmind.skills.deps import check_selection, find_conflicts, resolve_order
from editmind.skills.director import direct
from editmind.skills.registry import SkillError, SkillRegistry
from editmind.skills.router import RoutingContext, route


@pytest.fixture(scope="module")
def registry():
    return SkillRegistry()


def test_registry_loads_and_validates(registry):
    assert len(registry.skills) >= 60
    assert registry.get("SKILL_001")["name"] == "Silence Removal (Rough Cut)"
    assert registry.provenance  # catalog-absence note is recorded


def test_specified_skills_cannot_execute(registry):
    with pytest.raises(SkillError, match="SPECIFIED"):
        execute_skill(registry, "SKILL_035")  # Animated Diagram: SPECIFIED
    with pytest.raises(SkillError, match="SPECIFIED"):
        execute_skill(registry, "SKILL_064")  # NVENC: GPU-unvalidated


def test_dependency_order(registry):
    order = resolve_order(registry, ["SKILL_022"])  # needs 2 and 3
    assert order.index("SKILL_002") < order.index("SKILL_022")
    assert order.index("SKILL_003") < order.index("SKILL_022")


def test_conflict_detection(registry):
    conflicts = find_conflicts(registry, ["SKILL_013", "SKILL_014"])
    assert conflicts == [("SKILL_013", "SKILL_014")]
    with pytest.raises(SkillError, match="conflicting"):
        check_selection(registry, ["SKILL_013", "SKILL_014"])


def test_router_restraint_is_first_class(registry):
    ctx = RoutingContext(signals=set(), available_inputs={"video", "audio"})
    result = route(registry, ctx)
    assert result.selected == []
    assert "unchanged" in result.note


def test_router_selects_on_signals(registry):
    ctx = RoutingContext(
        signals={"silence_detected", "long_pause"},
        available_inputs={"video", "audio", "transcript", "timeline"})
    result = route(registry, ctx)
    assert "SKILL_001" in result.selected


def test_director_noop_when_nothing_justified(registry):
    plan = direct(registry, RoutingContext(signals=set(), available_inputs=set()))
    assert plan.edits == []
    assert "NO-OP" in plan.note


def test_director_plan_carries_justification(registry):
    ctx = RoutingContext(signals={"silence_detected"},
                         available_inputs={"video", "audio"})
    plan = direct(registry, ctx)
    assert plan.edits
    for edit in plan.edits:
        assert edit.justification, f"{edit.skill_id} lacks justification"


def test_param_validation(registry):
    entry = registry.get("SKILL_001")
    assert validate_params(entry, {}) == {"min_silence": 0.8, "padding": 0.12}
    assert validate_params(entry, {"min_silence": 1.5})["min_silence"] == 1.5
    with pytest.raises(SkillError, match="unknown"):
        validate_params(entry, {"bogus": 1})
    with pytest.raises(SkillError, match="above max"):
        validate_params(entry, {"min_silence": 99.0})


def test_execute_plan_runs_tested_skill(registry, tone_video_with_gaps, tmp_path):
    ctx = {"input": tone_video_with_gaps,
           "output": str(tmp_path / "x.mp4")}
    report = execute_plan(registry, ["SKILL_052"], context=ctx)
    assert report.ok
    assert report.records[0].output["check"] == "audio_clipping"


def test_librarian_import_dedupe_and_license(tmp_path, monkeypatch):
    monkeypatch.setenv("EDITMIND_ASSETS_ROOT", str(tmp_path / "assets"))
    from editmind.skills import librarian
    monkeypatch.setattr(librarian, "ASSETS_ROOT", tmp_path / "assets")
    monkeypatch.setattr(librarian, "DB_PATH", tmp_path / "assets" / "library.sqlite3")
    src = tmp_path / "beep.wav"
    src.write_bytes(b"RIFF" + b"\x00" * 100)
    first = librarian.import_file(
        str(src), "sound_effects", source="test", source_url="local://beep",
        license_name="CC0", commercial_use=True, attribution_required=False,
        description="short test beep", tags=["beep", "test"])
    second = librarian.import_file(
        str(src), "sound_effects", source="test", source_url="local://beep",
        license_name="CC0")
    assert not first["deduplicated"]
    assert second["deduplicated"]
    assert second["asset_id"] == first["asset_id"]
    hits = librarian.search("beep")
    assert any(h["asset_id"] == first["asset_id"] for h in hits)
    stats = librarian.stats()
    assert stats["by_license"].get("CC0", 0) >= 1
