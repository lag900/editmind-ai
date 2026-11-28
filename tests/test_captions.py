"""Caption remapping tests: SRT/VTT must follow the cut timeline."""

import pytest

from editmind.captions import remap_captions, to_srt, to_vtt
from editmind.timeline import Clip, Timeline
from editmind.transcribe import Segment, Transcript


def _transcript():
    return Transcript(language="en", language_probability=0.99, segments=[
        Segment(1.0, 4.0, "First sentence."),
        Segment(6.0, 8.0, "This part gets cut entirely."),
        Segment(9.0, 13.0, "Third sentence spans the boundary."),
        Segment(14.0, 15.0, "آخر جملة بالعربي."),  # Arabic passthrough
    ])


def _timeline():
    # keeps 0-5 and 9-15 in source; output = 0-5, 5-11
    return Timeline("src.mp4", clips=[Clip(0.0, 5.0), Clip(9.0, 15.0)])


def test_cut_segment_is_dropped():
    cues = remap_captions(_transcript(), _timeline())
    texts = [c["text"] for c in cues]
    assert "This part gets cut entirely." not in texts
    assert "First sentence." in texts


def test_spanning_segment_is_clipped_to_kept_ranges():
    cues = remap_captions(_transcript(), _timeline())
    spanning = [c for c in cues if c["text"] == "Third sentence spans the boundary."]
    # source 9-13 survives as output 5-9 (second clip starts at output 5)
    assert len(spanning) == 1
    assert spanning[0]["start"] == pytest.approx(5.0)
    assert spanning[0]["end"] == pytest.approx(9.0)


def test_timestamps_are_output_time():
    cues = remap_captions(_transcript(), _timeline())
    first = next(c for c in cues if c["text"] == "First sentence.")
    assert first["start"] == pytest.approx(1.0)
    assert first["end"] == pytest.approx(4.0)
    ar = next(c for c in cues if "جملة" in c["text"])
    assert ar["start"] == pytest.approx(10.0)  # source 14 -> output 10
    assert ar["end"] == pytest.approx(11.0)


def test_srt_and_vtt_formats():
    cues = remap_captions(_transcript(), _timeline())
    srt = to_srt(cues)
    assert "00:00:01,000 --> 00:00:04,000" in srt
    assert "First sentence." in srt
    vtt = to_vtt(cues)
    assert vtt.startswith("WEBVTT")
    assert "00:00:01.000 --> 00:00:04.000" in vtt
    # Arabic text passes through unmodified (shaping is libass's job at render)
    assert "آخر جملة بالعربي." in srt


def test_cue_count_matches_surviving_segments():
    cues = remap_captions(_transcript(), _timeline())
    assert len(cues) == 3
