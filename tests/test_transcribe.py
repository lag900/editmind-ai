"""Transcription tests - real model on real licensed speech audio.

Fixture: tests/fixtures/speech_sample.mp3 = "hello" (public domain,
https://commons.wikimedia.org/wiki/File:En-us-hello.ogg) + 1.5s silence +
"computer" (CC BY-SA 3.0, https://commons.wikimedia.org/wiki/File:En-us-computer.ogg),
concatenated with ffmpeg. Licenses recorded per spec section 30.
The Arabic/Egyptian test scenario (spec 29-B) needs a licensed Egyptian
Arabic sample - not yet sourced, tracked in the roadmap.
"""

import os

import pytest

fw = pytest.importorskip("faster_whisper", reason="faster-whisper not installed")

SAMPLE = os.path.join(os.path.dirname(__file__), "fixtures", "speech_sample.mp3")


@pytest.mark.skipif(not os.path.exists(SAMPLE),
                    reason="speech fixture missing")
def test_transcribe_recognizes_spoken_words():
    from editmind.transcribe import transcribe
    t = transcribe(SAMPLE, model_size="tiny", device="cpu", compute_type="int8")
    text = " ".join(s.text for s in t.segments).lower()
    assert "hello" in text, f"expected 'hello' in transcript: {text!r}"
    assert "computer" in text, f"expected 'computer' in transcript: {text!r}"
    assert t.language == "en"


def test_word_timestamps_are_monotonic():
    from editmind.transcribe import transcribe
    t = transcribe(SAMPLE, model_size="tiny", device="cpu", compute_type="int8")
    words = [w for s in t.segments for w in s.words]
    assert words, "no word-level timestamps returned"
    for w in words:
        assert w.end >= w.start
        assert w.start >= -0.01


def test_transcribe_missing_file_fails_loudly(tmp_path):
    """No silent fallbacks: a bad path must raise, not return empty text."""
    from editmind.transcribe import transcribe
    with pytest.raises(Exception):
        transcribe(str(tmp_path / "does-not-exist.wav"), model_size="tiny")
