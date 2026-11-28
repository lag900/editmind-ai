"""SmartCut X tests (user spec 30209217 section 3). Synthetic waveform
fixtures are generated with numpy: detection logic is measured, never
asserted on vibes. Real-recording numbers live in the run report."""
import numpy as np
import pytest

from editmind.smartcutx import (PROFILES, Gap, detect_fillers, detect_gaps,
                                detect_repetitions, plan_cuts, SR)


def tone(dur, freq=180.0, amp=0.3):
    t = np.arange(int(dur * SR)) / SR
    return (amp * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def noise(dur, amp=0.02):
    rng = np.random.default_rng(7)
    return (amp * rng.standard_normal(int(dur * SR))).astype(np.float32)


def silence(dur):
    return np.zeros(int(dur * SR), dtype=np.float32)


def test_breath_detected_between_speech():
    pcm = np.concatenate([tone(1.0), noise(0.3, amp=0.006), tone(1.0)])
    gaps = detect_gaps(pcm)
    kinds = [g.kind for g in gaps]
    assert "breath" in kinds, kinds


def test_pure_silence_is_not_breath():
    pcm = np.concatenate([tone(1.0), silence(0.4), tone(1.0)])
    gaps = detect_gaps(pcm)
    assert all(g.kind != "breath" for g in gaps)
    assert any(g.kind in ("micropause", "silence") for g in gaps)


def test_voiced_gap_is_not_breath():
    # low flatness (tonal) gap must not classify as breath
    pcm = np.concatenate([tone(1.0), tone(0.25, freq=120.0, amp=0.005),
                          tone(1.0)])
    gaps = detect_gaps(pcm)
    assert all(g.kind != "breath" for g in gaps)


def test_fillers_exact_tokens_only():
    words = [{"start": 1.0, "end": 1.4, "word": "اممم"},
             {"start": 2.0, "end": 2.5, "word": "يعني"},
             {"start": 3.0, "end": 3.4, "word": "um,"}]
    found = detect_fillers(words)
    assert len(found) == 2            # اممم and um,
    assert all(f["word"] != "يعني" for f in found)  # meaningful word kept


def test_repetitions_first_occurrence_removed():
    words = [{"start": 1.0, "end": 1.3, "word": "الفونكشن"},
             {"start": 1.35, "end": 1.7, "word": "الفونكشن"},
             {"start": 2.0, "end": 2.4, "word": "مهمة"}]
    found = detect_repetitions(words)
    assert len(found) == 1
    assert found[0]["start"] == 1.0   # first occurrence is the false start


def test_natural_profile_keeps_breaths_and_fillers():
    gaps = [Gap(1.0, 1.3, -44.0, "breath", 0.5), Gap(2.0, 3.2, -60.0)]
    words = [{"start": 5.0, "end": 5.3, "word": "امم"}]
    plan = plan_cuts(10.0, gaps, words, "natural")
    kinds = {r["kind"] for r in plan["removals"]}
    assert kinds == {"silence"}


def test_speech_only_removes_everything_nonspeech():
    gaps = [Gap(1.0, 1.3, -44.0, "breath", 0.5),
            Gap(2.0, 2.3, -55.0, "micropause"),
            Gap(3.0, 3.6, -60.0)]
    words = [{"start": 5.0, "end": 5.3, "word": "اه"}]
    plan = plan_cuts(10.0, gaps, words, "speech_only")
    kinds = {r["kind"] for r in plan["removals"]}
    assert {"breath", "micropause", "silence", "filler"} <= kinds


def test_word_boundary_guard_protects_speech():
    # a gap overlapping a word edge must be shrunk, not cut through the word
    gaps = [Gap(1.0, 2.0, -60.0)]
    words = [{"start": 1.8, "end": 2.5, "word": "كلمة"}]
    plan = plan_cuts(10.0, gaps, words, "natural")
    for r in plan["removals"]:
        assert r["end"] <= 1.8 - 0.08 + 1e-9 or r["start"] >= 2.5 + 0.08 - 1e-9


def test_profiles_monotonic_removal():
    gaps = [Gap(1.0, 1.3, -44.0, "breath", 0.5),
            Gap(2.0, 2.3, -55.0, "micropause"),
            Gap(3.0, 4.0, -60.0),
            Gap(5.0, 5.6, -60.0)]
    words = [{"start": 7.0, "end": 7.3, "word": "امم"}]
    removed = {}
    for prof in PROFILES:
        removed[prof] = plan_cuts(10.0, gaps, words, prof)["removed_seconds"]
    assert removed["natural"] <= removed["professional"] \
        <= max(removed["aggressive"], removed["speech_only"])
    assert removed["natural"] > 0  # long silences still cut


def test_professional_trims_breaths_not_eliminates():
    from editmind.smartcutx import BREATH_KEEP
    gaps = [Gap(1.0, 1.5, -44.0, "breath", 0.5)]
    plan = plan_cuts(10.0, gaps, [], "professional")
    breath = [r for r in plan["removals"] if r["kind"] == "breath"]
    assert breath, "professional should trim breaths"
    assert breath[0]["end"] <= 1.5 - BREATH_KEEP + 1e-9  # remnant survives


def test_professional_keeps_comfort_pause():
    from editmind.smartcutx import COMFORT_PAUSE
    gaps = [Gap(1.0, 3.0, -60.0)]  # 2s silence
    plan = plan_cuts(10.0, gaps, [], "professional")
    sil = [r for r in plan["removals"] if r["kind"] == "silence"]
    assert sil
    kept = 2.0 - (sil[0]["end"] - sil[0]["start"])
    assert kept >= COMFORT_PAUSE - 1e-9


def test_pacing_gate_rejects_rushing_cut():
    from editmind.smartcutx import pacing_gate
    metrics = {"wps_before": 2.0, "wps_after": 2.4, "wps_delta_pct": 20.0,
               "boundary_pauses": {"after": {"n": 3, "median": 0.4}}}
    problem = pacing_gate(metrics, margin_pct=10.0)
    assert problem and problem["check"] == "pacing_too_fast"


def test_pacing_gate_accepts_balanced_cut():
    from editmind.smartcutx import pacing_gate
    metrics = {"wps_before": 2.0, "wps_after": 2.1, "wps_delta_pct": 5.0,
               "boundary_pauses": {"after": {"n": 3, "median": 0.4}}}
    assert pacing_gate(metrics) is None


def test_silence_inside_word_is_never_removed():
    words = [{"start": 0.5, "end": 2.5, "word": "speech"}]
    gap = Gap(start=1.0, end=2.0, kind="silence", mean_db=-60, flatness=0)
    plan = plan_cuts(3.0, [gap], words, "professional")
    assert not plan["removals"]
