"""Silence detection tests against real rendered media."""

from editmind.media import probe
from editmind.silence import detect_silences


def test_detects_the_two_gap_windows(tone_video_with_gaps):
    silences = detect_silences(tone_video_with_gaps, noise_db=-35.0, min_duration=1.0)
    # fixture: loud 0-3, 6-9, 12-15; quiet 3-6, 9-12
    assert len(silences) == 2, f"expected 2 silences, got {silences}"
    first, second = silences
    assert abs(first.start - 3.0) < 0.25
    assert abs(first.end - 6.0) < 0.25
    assert abs(second.start - 9.0) < 0.25
    assert abs(second.end - 12.0) < 0.25
    for s in silences:
        assert 2.5 < s.duration < 3.5


def test_min_duration_filters_short_gaps(tone_video_with_gaps):
    # a 4s minimum exceeds the 3s gaps: nothing qualifies
    silences = detect_silences(tone_video_with_gaps, noise_db=-35.0, min_duration=4.0)
    assert silences == []


def test_fully_silent_audio_reports_one_long_silence(silent_video):
    info = probe(silent_video)
    silences = detect_silences(silent_video, noise_db=-35.0, min_duration=0.5)
    assert len(silences) == 1
    assert silences[0].duration > info.duration - 0.5
