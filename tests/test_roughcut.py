"""Rough-cut and timeline mapping tests."""

import pytest

from editmind.media import probe
from editmind.roughcut import build_rough_cut, removed_ranges
from editmind.silence import Silence, detect_silences
from editmind.timeline import Clip, Timeline


def test_rough_cut_removes_measured_gaps(tone_video_with_gaps):
    info = probe(tone_video_with_gaps)
    silences = detect_silences(tone_video_with_gaps, noise_db=-35.0, min_duration=1.0)
    timeline = build_rough_cut(tone_video_with_gaps, info.duration, silences,
                               min_silence=0.8)
    removed = removed_ranges(timeline, info.duration)
    # the two 3s gaps must be inside removed ranges
    for gap_mid in (4.5, 10.5):
        assert any(s <= gap_mid <= e for s, e in removed), f"gap {gap_mid}s not cut"
    # loud speech windows must survive
    for speech_mid in (1.5, 7.5, 13.5):
        assert timeline.source_to_output(speech_mid) is not None, \
            f"speech at {speech_mid}s was cut"
    # output is shorter than source by roughly the cut material
    assert timeline.output_duration < info.duration - 3.0


def test_short_pauses_are_never_cut(tone_video_with_gaps):
    info = probe(tone_video_with_gaps)
    silences = detect_silences(tone_video_with_gaps, noise_db=-35.0, min_duration=1.0)
    # min_silence above the gap length: nothing is cut (pause preservation)
    timeline = build_rough_cut(tone_video_with_gaps, info.duration, silences,
                               min_silence=10.0)
    assert timeline.output_duration == pytest.approx(info.duration, abs=0.01)
    assert removed_ranges(timeline, info.duration) == []


def test_cuts_land_inside_silence_not_in_speech(tone_video_with_gaps):
    """Padding must keep cut points inside the measured silent windows."""
    info = probe(tone_video_with_gaps)
    silences = detect_silences(tone_video_with_gaps, noise_db=-35.0, min_duration=1.0)
    timeline = build_rough_cut(tone_video_with_gaps, info.duration, silences,
                               min_silence=0.8, padding=0.12)
    for clip in timeline.clips:
        # clip boundaries must not fall inside the loud windows (tone at
        # 0-3, 6-9, 12-15): check against the measured silences instead
        for boundary in (clip.source_start, clip.source_end):
            in_loud = any(
                lo - 0.05 < boundary < hi + 0.05
                for lo, hi in ((0.0, 3.0), (6.0, 9.0), (12.0, 15.0))
                if not (lo <= boundary <= lo + 0.05 or hi - 0.05 <= boundary <= hi)
            )
            # a boundary strictly inside a loud window means we clipped audio
            assert not in_loud, f"cut at {boundary}s lands inside speech"


def test_timeline_interval_mapping_through_cuts():
    tl = Timeline("x", clips=[
        Clip(0.0, 5.0),
        Clip(10.0, 15.0),
    ])
    # source 0-5 -> output 0-5, source 10-15 -> output 5-10
    assert tl.source_to_output(2.5) == pytest.approx(2.5)
    assert tl.source_to_output(12.0) == pytest.approx(7.0)
    assert tl.source_to_output(7.0) is None  # inside the cut
    pieces = tl.map_interval(4.0, 12.0)
    assert pieces == [(pytest.approx(4.0), pytest.approx(5.0)),
                      (pytest.approx(5.0), pytest.approx(7.0))]
    assert tl.map_interval(6.0, 8.0) == []


def test_timeline_roundtrip_json(tmp_path):
    tl = Timeline("src.mp4", clips=[Clip(0.0, 4.2, justification="keep speech"),
                                    Clip(8.0, 12.0)])
    p = tmp_path / "tl.json"
    tl.save(p)
    loaded = Timeline.load(p)
    assert loaded.to_dict() == tl.to_dict()
