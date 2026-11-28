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
    # cues carry a 0.15s read-time tail (clamped by the next cue's start)
    assert spanning[0]["end"] == pytest.approx(9.15)


def test_timestamps_are_output_time():
    cues = remap_captions(_transcript(), _timeline())
    first = next(c for c in cues if c["text"] == "First sentence.")
    assert first["start"] == pytest.approx(1.0)
    assert first["end"] == pytest.approx(4.15)  # 0.15s read-time tail
    ar = next(c for c in cues if "جملة" in c["text"])
    assert ar["start"] == pytest.approx(10.0)  # source 14 -> output 10
    assert ar["end"] == pytest.approx(11.15)  # read-time tail


def test_srt_and_vtt_formats():
    cues = remap_captions(_transcript(), _timeline())
    srt = to_srt(cues)
    assert "00:00:01,000 --> 00:00:04,150" in srt
    assert "First sentence." in srt
    vtt = to_vtt(cues)
    assert vtt.startswith("WEBVTT")
    assert "00:00:01.000 --> 00:00:04.150" in vtt
    # Arabic text passes through unmodified (shaping is libass's job at render)
    assert "آخر جملة بالعربي." in srt


def test_cue_count_matches_surviving_segments():
    cues = remap_captions(_transcript(), _timeline())
    assert len(cues) == 3


def test_burn_wrapping_only_for_mixed_arabic_latin():
    from editmind.captions import RLE, PDF, wrap_for_burn
    mixed = "الـ HashMap بتخزن البيانات"
    wrapped = wrap_for_burn(mixed)
    assert wrapped.startswith(RLE) and wrapped.endswith(PDF)
    assert mixed in wrapped  # original text preserved inside the wrap
    # pure Arabic and pure English are left untouched
    assert wrap_for_burn("أهلاً بكم في درس البرمجة") == "أهلاً بكم في درس البرمجة"
    assert wrap_for_burn("Hello world") == "Hello world"


def test_burn_srt_wraps_but_stored_srt_does_not():
    cues = remap_captions(_transcript(), _timeline())
    from editmind.captions import RLE, to_srt
    stored = to_srt(cues)
    burn = to_srt(cues, for_burn=True)
    assert RLE not in stored
    # the mixed cue is wrapped in the burn variant, pure Arabic is not
    mixed_cue = next(c for c in cues if "جملة" in c["text"])
    assert (RLE + mixed_cue["text"]) not in burn  # that cue is pure Arabic


def _worded_segment():
    from editmind.transcribe import Segment, Transcript, Word
    words = []
    t = 0.0
    for wtext in ("And we're gonna give a little overdraw most of that "
                  "I can tone it down you monster").split():
        words.append(Word(start=t, end=t + 0.3, word=wtext))
        t += 0.35
    return Transcript(language="en", language_probability=0.99,
                      segments=[Segment(start=0.0, end=t, text=" ".join(
                          w.word for w in words), words=words)])


def test_cues_are_chunked_to_readable_length():
    from editmind.captions import MAX_CUE_CHARS, remap_captions
    from editmind.timeline import Clip, Timeline
    tl = Timeline(source_path="x", clips=[Clip(source_start=0, source_end=8)])
    cues = remap_captions(_worded_segment(), tl)
    assert len(cues) >= 3                    # one whisper segment -> several cues
    for c in cues:
        assert len(c["text"]) <= MAX_CUE_CHARS + 10  # one word may overshoot
        assert c["end"] - c["start"] <= 4.5
    # timing follows the words, not an even split
    assert abs(cues[0]["start"] - 0.0) < 0.01


def test_validate_captions_catches_overlap_and_length():
    from editmind.captions import validate_captions
    bad = [{"start": 0.0, "end": 5.0, "text": "x" * 200},
           {"start": 4.0, "end": 6.0, "text": "ok"}]
    problems = validate_captions(bad)
    assert any("overlap" in p for p in problems)
    assert any("over-long" in p for p in problems)
    assert validate_captions([{"start": 0.0, "end": 2.0, "text": "fine"},
                              {"start": 2.0, "end": 3.0, "text": "ok"}]) == []


def test_remap_never_overlaps_cues():
    from editmind.captions import remap_captions, validate_captions
    from editmind.timeline import Clip, Timeline
    tl = Timeline(source_path="x", clips=[Clip(source_start=0, source_end=8)])
    cues = remap_captions(_worded_segment(), tl)
    assert not any("overlap" in p for p in validate_captions(cues))


def test_wrap_two_lines_balances_and_never_breaks_words():
    from editmind.captions import wrap_two_lines
    out = wrap_two_lines("the quick brown fox jumps over the lazy dog today",
                         max_line=21)
    lines = out.split("\n")
    assert len(lines) <= 2
    assert all(w in "the quick brown fox jumps over the lazy dog today".split()
               for w in " ".join(lines).split())
    assert abs(len(lines[0]) - len(lines[-1])) <= 14
    short = wrap_two_lines("short cue", max_line=21)
    assert short == "short cue"


def test_five_style_profiles_exist_and_render_ass():
    from editmind.captions import STYLE_PROFILES, to_ass
    assert set(STYLE_PROFILES) == {"premium_minimal", "educational_tech",
                                   "dynamic_youtube", "cinematic",
                                   "vertical_shorts"}
    cues = [{"start": 0.0, "end": 2.0,
             "text": "we use an API with 42 endpoints today"}]
    for name in STYLE_PROFILES:
        ass = to_ass(cues, profile=name)
        assert "[V4+ Styles]" in ass and "Dialogue:" in ass
        assert "Style: Cap," in ass


def test_ass_keyword_highlight_and_two_lines():
    from editmind.captions import to_ass
    cues = [{"start": 0.0, "end": 3.0,
             "text": "we use an API with 42 endpoints and JSON responses "
                     "everywhere today"}]
    ass = to_ass(cues, profile="educational_tech",
                 keywords=["API", "42", "JSON"])
    assert "{\\1c&H0000BFFF&}API" in ass
    assert "{\\1c&H0000BFFF&}42" in ass
    assert "\\N" in ass  # wrapped to two lines


def test_reading_speed_validation():
    from editmind.captions import validate_captions
    fast = [{"start": 0.0, "end": 1.0, "text": "x" * 40}]
    assert any("too fast" in p for p in validate_captions(fast))
