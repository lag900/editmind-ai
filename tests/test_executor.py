import numpy as np
import pytest

from editmind import executor
from editmind.executor import ExecutionRecord, Executor, verified_transitions
from editmind.timeline import Clip, Timeline


def make_timeline(n=4, dur=5.0):
    clips = [Clip(source_start=i * (dur + 1), source_end=i * (dur + 1) + dur)
             for i in range(n)]
    return Timeline(source_path="/tmp/nonexistent.mp4", clips=clips)


def test_lifecycle_states_order():
    r = ExecutionRecord("transition", "cut 0 -> 1")
    assert r.state == "PROPOSED"
    r.set("VALIDATED").set("SCHEDULED").set("EXECUTING").set("EXECUTED").set("VERIFIED", "ok", frames=15)
    assert [h["state"] for h in r.history] == [
        "VALIDATED", "SCHEDULED", "EXECUTING", "EXECUTED", "VERIFIED"]
    assert r.evidence["frames"] == 15
    with pytest.raises(AssertionError):
        r.set("NOT_A_STATE")


def test_verified_transitions_exist_on_disk_and_not_flagged():
    names = verified_transitions()
    assert names, "no verified transitions available"
    flagged = {"Bounce", "Buffering", "CameraShake", "CircleIris", "CirclePacking"}
    assert not (set(names) & flagged)
    from editmind.executor import GLSL_DIR
    for n in names:
        assert (GLSL_DIR / f"{n}.glsl").exists()


def test_plan_transitions_skips_short_clips(monkeypatch):
    monkeypatch.setattr(executor, "scene_change_score", lambda p, a, b: 0.5)
    ex = Executor(transition_duration=0.6)
    tl = make_timeline(n=3, dur=1.0)  # 1s clips < 2*0.6s
    plans = ex.plan_transitions(tl)
    assert all(p is None for p in plans)
    assert all(r.state == "SKIPPED" for r in ex.records)
    assert "too short" in ex.records[0].history[-1]["note"]


def test_plan_transitions_skips_same_scene(monkeypatch):
    monkeypatch.setattr(executor, "scene_change_score", lambda p, a, b: 0.01)
    ex = Executor(transition_duration=0.6)
    plans = ex.plan_transitions(make_timeline(n=4, dur=6.0))
    assert all(p is None for p in plans)
    assert all("same scene" in r.history[-1]["note"] for r in ex.records)


def test_plan_transitions_min_gap(monkeypatch):
    monkeypatch.setattr(executor, "scene_change_score", lambda p, a, b: 0.5)
    ex = Executor(transition_duration=0.6, min_transition_gap=3.0)
    # 6s clips: cut outputs at 6, 12, 18 -> all >= 3s apart: all get transitions
    plans = ex.plan_transitions(make_timeline(n=4, dur=6.0))
    assert sum(p is not None for p in plans) == 3
    states = [r.state for r in ex.records]
    assert states == ["SCHEDULED"] * 3
    # tight gap: 2s clips spaced < 3s -> only some transitions
    ex2 = Executor(transition_duration=0.5, min_transition_gap=3.0)
    plans2 = ex2.plan_transitions(make_timeline(n=5, dur=2.2))
    got = sum(p is not None for p in plans2)
    assert 1 <= got < 4
    skipped = [r for r in ex2.records if r.state == "SKIPPED"]
    assert any("min gap" in r.history[-1]["note"] for r in skipped)


def test_report_applied_vs_skipped():
    ex = Executor()
    ExecutionRecord("transition", "a").set("VERIFIED", "done")
    r1 = ExecutionRecord("transition", "a"); r1.set("VERIFIED", "done")
    r2 = ExecutionRecord("transition", "b"); r2.set("SKIPPED", "why")
    r3 = ExecutionRecord("transition", "c"); r3.set("FAILED", "boom")
    ex.records = [r1, r2, r3]
    rep = ex.report()
    assert rep["summary"] == {"applied": 1, "skipped": 1, "failed": 1}
    assert rep["skipped"][0]["history"][-1]["note"] == "why"
