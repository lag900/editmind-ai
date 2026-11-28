"""Auto-discovery, preview gallery and the Effect Capability Matrix."""

import json

from editmind.skills import adapters
from editmind.skills.registry import SkillRegistry


def test_discovery_returns_executable_skills_only():
    found = adapters.discover_effects(SkillRegistry())
    ids = [e["skill_id"] for e in found]
    assert "SKILL_281" in ids and "SKILL_901" in ids
    # SPECIFIED skills are not discoverable as effects
    assert "SKILL_283" not in ids
    assert all(e["implementation_ref"] for e in found)


def test_discovery_is_automatic_for_new_executable_skills(tmp_path):
    """A skill becomes discoverable by registry status alone, with no
    code or prompt edits: add one to a temp registry and it appears."""
    import json as j
    reg = j.load(open("skills/registry.json"))
    extra = dict(reg["skills"][0])
    extra["skill_id"] = "SKILL_999"
    extra["name"] = "Auto Discovery Probe"
    extra["implementation_status"] = "UNIT_TESTED"
    extra["implementation_ref"] = "editmind.skills.impl_basic:punch_in"
    reg["extensions"].append(extra)
    p = tmp_path / "reg.json"
    p.write_text(j.dumps(reg))
    found = adapters.discover_effects(SkillRegistry(str(p)))
    assert "SKILL_999" in [e["skill_id"] for e in found]


def test_capability_matrix_uses_his_labels():
    matrix = adapters.capability_matrix(SkillRegistry())
    for label in ("Render tested", "Specified"):
        assert label in matrix
    # registry-internal wording must not leak into his matrix
    assert "UNIT_TESTED" not in matrix
    assert "SKILL_282 Chroma Key — Render tested" in matrix


def test_visual_preview_renders_real_file(tmp_path):
    reg = SkillRegistry()
    p = adapters.render_preview(reg, "SKILL_281", str(tmp_path))
    assert p["visual"]
    for a in p["artifacts"]:
        info = adapters.probe(a)
        assert info.width > 0 and info.duration > 0


def test_nonvisual_preview_returns_measured_report(tmp_path):
    reg = SkillRegistry()
    p = adapters.render_preview(reg, "SKILL_905", str(tmp_path))
    assert not p["visual"]
    report = json.loads(open(p["artifacts"][0]).read())
    assert report  # real measurement, not an empty stub
