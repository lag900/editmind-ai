"""Scenario 29-B groundwork: Egyptian Arabic ASR, honest calibration.

Fixture: tests/fixtures/egyptian_arabic_sample.mp3 = three PUBLIC DOMAIN
Egyptian Arabic voice recordings from Wikimedia Commons (film-title
pronunciations), concatenated with 1.5s silences:
  1. أبو زيد الهلالي  https://commons.wikimedia.org/wiki/File:Abu_zayda_lhilaali.ogg
  2. دعاء الكروان     https://commons.wikimedia.org/wiki/File:Du3aa2a_lkarawaan.ogg
  3. كل بيت له راجل   https://commons.wikimedia.org/wiki/File:Kull_bayt_lahu_raajil.ogg
Licenses recorded per spec section 30.

Measured 2026-11-28 with whisper TINY on CPU int8:
  - language detection: ar (0.98)
  - seg 1: "أبوزيد الحلال"  (reference أبو زيد الهلالي - close, ح/ه confusion)
  - seg 2: "دعاء الكراوان"  (reference دعاء الكروان - near perfect)
  - seg 3: "فلبيت الأوراجل" (reference كل بيت له راجل - wrong)
This is the documented dialectal-Arabic accuracy risk (research_report.md
section 3), not a bug in our code. Assertions are calibrated to tiny;
the EDITMIND_TEST_MODEL env var re-runs the same test with a larger model.

A mixed Egyptian-Arabic + English-terminology sample (the full 29-B
scenario) still needs a licensed source; tracked in docs/ROADMAP.md.
"""

import os
import re
import unicodedata
from difflib import SequenceMatcher

import pytest

fw = pytest.importorskip("faster_whisper", reason="faster-whisper not installed")

SAMPLE = os.path.join(os.path.dirname(__file__), "fixtures",
                      "egyptian_arabic_sample.mp3")
MODEL = os.environ.get("EDITMIND_TEST_MODEL", "tiny")

REFERENCES = ["أبو زيد الهلالي", "دعاء الكروان", "كل بيت له راجل"]


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"[ـً-ْٰ\s]", "", text)  # tatweel, diacritics, spaces
    return text


def _ratio(a: str, b: str) -> float:
    return SequenceMatcher(None, _normalize(a), _normalize(b)).ratio()


@pytest.mark.skipif(not os.path.exists(SAMPLE), reason="Arabic fixture missing")
def test_egyptian_arabic_language_detected():
    from editmind.transcribe import transcribe
    t = transcribe(SAMPLE, model_size=MODEL, device="cpu", compute_type="int8")
    assert t.language == "ar"
    assert t.language_probability > 0.8


@pytest.mark.skipif(not os.path.exists(SAMPLE), reason="Arabic fixture missing")
def test_egyptian_arabic_partial_recognition():
    """Tiny model on dialectal Arabic: require at least one near match and
    Arabic-script output. This pins CURRENT measured capability; raise the
    bar when a larger model is validated on the target machine."""
    from editmind.transcribe import transcribe
    t = transcribe(SAMPLE, model_size=MODEL, device="cpu", compute_type="int8")
    assert t.segments, "no segments transcribed"
    arabic_re = re.compile(r"[؀-ۿ]")
    assert any(arabic_re.search(s.text) for s in t.segments), \
        "no Arabic-script output produced"
    best = max(
        (_ratio(seg.text, ref) for seg in t.segments for ref in REFERENCES),
        default=0.0,
    )
    assert best > 0.7, f"best reference similarity {best:.2f} below tiny-model bar"
