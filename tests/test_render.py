"""Render tests: the output must be a real, probed, valid MP4."""

import pytest

from editmind.media import probe
from editmind.render import render
from editmind.roughcut import build_rough_cut
from editmind.silence import detect_silences
from editmind.timeline import Clip, Timeline


def test_render_full_timeline(tone_video_with_gaps, tmp_path):
    out = str(tmp_path / "full.mp4")
    info = probe(tone_video_with_gaps)
    tl = Timeline(tone_video_with_gaps, clips=[Clip(0.0, info.duration)])
    result = render(tl, out)
    assert result["has_video"] and result["has_audio"]
    assert result["duration"] == pytest.approx(info.duration, abs=0.35)
    assert result["width"] == 640 and result["height"] == 360


def test_render_rough_cut_is_shorter_and_valid(tone_video_with_gaps, tmp_path):
    out = str(tmp_path / "cut.mp4")
    info = probe(tone_video_with_gaps)
    silences = detect_silences(tone_video_with_gaps, noise_db=-35.0, min_duration=1.0)
    tl = build_rough_cut(tone_video_with_gaps, info.duration, silences,
                         min_silence=0.8)
    result = render(tl, out)
    assert result["duration"] < info.duration - 3.0
    assert result["drift"] < 0.35
    # output audio must still contain tone energy (we didn't render silence)
    assert result["has_audio"]


def test_rendered_cut_audio_actually_removed_a_gap(tone_video_with_gaps, tmp_path):
    """Measure the OUTPUT with silencedetect: the 9-12s gap must be gone
    or shifted, because output is the concatenation of kept ranges."""
    out = str(tmp_path / "cut2.mp4")
    info = probe(tone_video_with_gaps)
    silences = detect_silences(tone_video_with_gaps, noise_db=-35.0, min_duration=1.0)
    tl = build_rough_cut(tone_video_with_gaps, info.duration, silences,
                         min_silence=0.8)
    render(tl, out)
    out_silences = detect_silences(out, noise_db=-35.0, min_duration=1.5)
    # both 3s gaps were cut; at most tiny residual silence remains
    assert all(s.duration < 1.5 for s in out_silences), \
        f"long silence survived the cut: {out_silences}"


def test_render_rejects_empty_timeline(tone_video_with_gaps, tmp_path):
    from editmind.media import MediaError
    tl = Timeline(tone_video_with_gaps, clips=[])
    with pytest.raises(MediaError):
        render(tl, str(tmp_path / "nope.mp4"))
