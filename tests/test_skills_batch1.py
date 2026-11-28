"""Batch-1 skill tests: every implemented skill renders real, probed output."""

import pytest

from editmind.media import probe
from editmind.skills.impl_basic import (clipping_report, convert_9_16,
                                        freeze_frame, loudness_normalize,
                                        punch_in, speed_ramp)
from editmind.skills.inspector import inspect


def test_punch_in_produces_valid_video(tone_video_with_gaps, tmp_path):
    out = str(tmp_path / "punch.mp4")
    facts = punch_in({"input": tone_video_with_gaps, "output": out},
                     start=6.5, end=8.5, zoom=1.5)
    src = probe(tone_video_with_gaps)
    assert facts["duration"] == pytest.approx(src.duration, abs=0.4)
    assert facts["has_audio"]


def test_freeze_frame_extends_duration(tone_video_with_gaps, tmp_path):
    out = str(tmp_path / "freeze.mp4")
    facts = freeze_frame({"input": tone_video_with_gaps, "output": out},
                         at=7.0, hold=1.5)
    src = probe(tone_video_with_gaps)
    assert facts["duration"] >= src.duration + 1.0


def test_speed_ramp_halves_duration(tone_video_with_gaps, tmp_path):
    out = str(tmp_path / "fast.mp4")
    facts = speed_ramp({"input": tone_video_with_gaps, "output": out},
                       factor=2.0)
    src = probe(tone_video_with_gaps)
    assert facts["duration"] == pytest.approx(src.duration / 2, abs=0.4)


def test_loudness_normalize_valid_output(tone_video_with_gaps, tmp_path):
    out = str(tmp_path / "loud.mp4")
    facts = loudness_normalize({"input": tone_video_with_gaps, "output": out})
    assert facts["has_audio"]
    assert facts["duration"] == pytest.approx(probe(tone_video_with_gaps).duration,
                                              abs=0.4)


def test_convert_9_16_dimensions(tone_video_with_gaps, tmp_path):
    out = str(tmp_path / "vert.mp4")
    facts = convert_9_16({"input": tone_video_with_gaps, "output": out})
    assert facts["width"] == 1080 and facts["height"] == 1920


def test_clipping_report_measures(tone_video_with_gaps):
    result = clipping_report({"input": tone_video_with_gaps})
    assert "dBFS" in result["measured"]


def test_quality_inspector_on_real_render(tone_video_with_gaps, tmp_path):
    out = str(tmp_path / "qa.mp4")
    speed_ramp({"input": tone_video_with_gaps, "output": out}, factor=1.5)
    report = inspect(out)
    assert report.passed, [c.__dict__ for c in report.checks if not c.passed]
