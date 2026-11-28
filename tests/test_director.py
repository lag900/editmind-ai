"""Director tests: decision recording and plan structure.

Uses synthetic media where possible; heavy execution paths (render,
transcribe, music mix) are exercised separately in real E2E runs.
"""
import json
import subprocess
from pathlib import Path

from editmind.director import VERIFIED_TRANSITIONS, Director


def make_clip(path: Path, seconds: float = 6.0) -> Path:
    """Real clip: speech-like tone bursts separated by silence."""
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "lavfi", "-i", f"testsrc2=duration={seconds}:size=320x240:rate=15",
        "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
        "-af", f"volume='if(lt(t,{seconds/3}),1,0)':eval=frame",
        "-map", "0:v", "-map", "1:a", "-shortest",
        "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


def test_verified_transitions_exclude_known_defects():
    for bad in ("CircleIris", "Bounce", "Buffering", "CameraShake", "CirclePacking"):
        assert bad not in VERIFIED_TRANSITIONS


def test_plan_records_decisions_with_evidence(tmp_path):
    clip = make_clip(tmp_path / "in.mp4")
    d = Director(style={"cut_silence": 0.8, "transcribe": False})
    plan = d.plan(str(clip))
    cats = {dec["category"] for dec in d.decisions}
    assert {"cuts", "transitions", "music", "chroma_key", "captions"} <= cats
    for dec in d.decisions:
        assert dec["rationale"] and isinstance(dec["evidence"], dict)
    assert plan["stats"]["duration"] > 5


def test_chroma_detection_is_measured(tmp_path):
    clip = make_clip(tmp_path / "in.mp4")
    d = Director()
    stats = d.analyze(str(clip))
    # testsrc2 has no dominant green screen
    assert stats["chroma_detected"] is False
    assert len(stats["chroma_coverage_samples"]) >= 1


def test_markdown_report_lists_every_decision(tmp_path):
    clip = make_clip(tmp_path / "in.mp4")
    d = Director()
    d.plan(str(clip))
    md = d._markdown({"input": "x", "output": "y", "wall_seconds": 1,
                      "timing_label": "test"})
    for dec in d.decisions:
        assert f"### {dec['category']}" in md
