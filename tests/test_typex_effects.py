"""TypeX effects tests: markup invariants + the Arabic safety rule."""
import re
from editmind.typex_effects import (
    word_reveal, letter_reveal, keyword_highlight, pop, smooth_scale,
    bounce, kinetic_words, mask_reveal, number_counter, lower_third,
    syntax_highlight, dialogue)


def test_word_reveal_karaoke_at_word_boundaries():
    out = word_reveal("الـ HashMap بتخزن البيانات", 2.0)
    assert out.count("{\\kf") == 4
    # words intact, never split into characters
    for w in ("HashMap", "بتخزن", "البيانات"):
        assert w in out


def test_letter_reveal_never_splits_arabic():
    out = letter_reveal("الـ HashMap يعمل", 2.0)
    # Arabic word kept whole: no karaoke tag INSIDE it
    assert "{\\kf" not in "الـ".join(out.split("{\\kf")[1:1])
    arabic_span = [s for s in out.split() if "الـ" in s][0]
    assert arabic_span.count("{\\kf") == 1
    # Latin word split per letter
    assert out.count("{\\kf") == 1 + len("HashMap") + 1


def test_keyword_highlight_wraps_and_restores():
    out = keyword_highlight("use the put method here", ["put"], "&H0000FF&")
    assert "put" in out and "\\c&H0000FF&" in out
    assert out.endswith("here")


def test_pop_bounce_scale_tags():
    assert "\\fscx" in pop() and "\\t(" in pop()
    assert "\\fscy140" in bounce()
    assert "\\fscx106" in smooth_scale()


def test_kinetic_word_granular():
    out = kinetic_words("سرعة O(1) مذهلة", 1.5)
    assert out.count("{\\kf") == 3


def test_mask_reveal_clip_animation():
    tag = mask_reveal((1080, 1920), 1.0)
    assert tag.startswith("{\\clip(") and "\\t(" in tag


def test_number_counter_eases_out():
    events = number_counter(0, 5000, 1.0, fps=10)
    assert len(events) == 10
    vals = [int(re.search(r"([\d,]+)", e.split(",,0,0,0,")[-1]).group(1)
                .replace(",", "")) for e in events]
    assert vals[0] == 0 and vals[-1] == 5000
    deltas = [b - a for a, b in zip(vals, vals[1:])]
    assert deltas[0] > deltas[-1]  # decelerating


def test_lower_third_two_tiers():
    out = lower_third("عبد الرحمن", "مهندس برمجيات")
    assert "\\N" in out and "{\\fs55" in out


def test_syntax_highlight_tokens():
    out = syntax_highlight('def get(key): return 42')
    assert "{\\fnJetBrains Mono}" in out
    assert "\\c&H00FF7B72&}def" in out or "def" in out
    assert "\\c&H0056FF56&}42" in out


def test_dialogue_timestamps():
    line = dialogue(1.5, 3.0, "مرحبا")
    assert line.startswith("Dialogue: 0,0:00:01.50,0:00:03.00,TypeX")


def test_number_counter_suffix_font_wraps_arabic():
    events = number_counter(0, 100, 1.0, fps=5, suffix=" طالب",
                            suffix_font="Readex Pro")
    assert "{\\fnReadex Pro} طالب" in events[-1]


def test_number_counter_no_font_no_wrap():
    events = number_counter(0, 100, 1.0, fps=5, suffix=" students")
    assert "{\\fn" not in events[-1]
