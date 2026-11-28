"""textgate engine tests (user 30374046): font validation, shaping, bidi
order, and the render-level gate against REAL burned frames."""
import subprocess
from pathlib import Path

import pytest

from editmind import textgate as tg
from editmind import typex as tx

AR_FONT = "assets/fonts/patched/arabic/cairo/Cairo[slnt,wght].ttf"
CHANGA = "assets/fonts/patched/arabic/changa/Changa-SemiBold.ttf"

S1 = "الـ Function في Python بنكتبها باستخدام def."
S4 = "عندنا 5000 طالب داخل الـ Database."


def test_validate_font_patched_passes():
    v = tg.validate_font(AR_FONT)
    assert v.arabic and v.ok, v.problems


def test_validate_font_original_cairo_fails():
    v = tg.validate_font("assets/fonts/originals/arabic/cairo/Cairo[slnt,wght].ttf")
    assert not v.ok
    assert any("PF-B" in p for p in v.problems)


def test_validate_font_unrepairable_rejected():
    v = tg.validate_font("assets/fonts/originals/arabic/lateef/Lateef-Regular.ttf")
    assert not v.ok


def test_shape_check_full_coverage():
    for f in (AR_FONT, CHANGA):
        for s in (S1, S4):
            r = tg.shape_check(f, s)
            assert r.ok, (f, s, r.notdef_glyphs, r.uncovered_clusters)
            assert r.glyphs_out > 0


def test_visual_order_rtl_mixed():
    words = S1.split()
    order = tg.visual_word_order(words)
    visual = [words[i] for i in order]
    # first spoken word must be LAST in the visual L->R list (rightmost)
    assert visual[-1] == "الـ"
    assert visual[0] == "def."
    # spoken-later words sit further left in the visual L->R list
    assert visual.index("Python") > visual.index("بنكتبها")
    assert visual.index("def.") == 0  # spoken last -> leftmost


def test_visual_order_pure_arabic():
    words = "وده اختصار لكلمة تعريف الدالة".split()
    visual = [words[i] for i in tg.visual_word_order(words)]
    assert visual == ["الدالة", "تعريف", "لكلمة", "اختصار", "وده"]


def test_visual_order_digits_stay_in_flow():
    words = S4.split()
    visual = [words[i] for i in tg.visual_word_order(words)]
    # 5000 sits between عندنا and طالب in spoken order; in RTL visual it
    # must remain between them (right of عندنا, left of طالب)
    assert visual.index("5000") == visual.index("عندنا") - 1
    assert visual[-1] == "عندنا"


def _burn(ass_text, workdir, dur=3.2):
    ass = Path(workdir) / "g.ass"
    ass.write_text(ass_text)
    out = Path(workdir) / "g.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    f"color=c=0x202838:s=1920x1080:d={dur}", "-vf",
                    f"subtitles={ass}", "-c:v", "libx264", "-preset", "fast",
                    "-crf", "18", str(out)], check=True)
    frame = Path(workdir) / "f.png"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "1.0",
                    "-i", str(out), "-frames:v", "1", str(frame)], check=True)
    return ass, frame


@pytest.mark.slow
def test_render_gate_passes_positioned_emitter(tmp_path):
    from editmind.captions import to_ass_typex
    cue = {"start": 0.0, "end": 3.0, "text": S1,
           "words": [{"word": w, "start": i * 0.42, "end": i * 0.42 + 0.4}
                     for i, w in enumerate(S1.split())]}
    ass, frame = _burn(to_ass_typex([cue], (1920, 1080),
                                    category="educational",
                                    keywords=["Function", "Python", "def"]),
                       tmp_path)
    v = tg.render_check(frame, S1.split(), base_dir="R",
                        frame_size=(1920, 1080), ass_path=ass)
    assert v.ok, (v.missing_words, v.order_ok, v.clipped)


@pytest.mark.slow
def test_render_gate_catches_dropped_word(tmp_path):
    # an ASS that declares a word it never draws must fail the ink check
    from editmind.captions import to_ass_typex
    cue = {"start": 0.0, "end": 3.0, "text": S1,
           "words": [{"word": w, "start": i * 0.42, "end": i * 0.42 + 0.4}
                     for i, w in enumerate(S1.split())]}
    ass_text = to_ass_typex([cue], (1920, 1080), category="educational")
    # corrupt: remove the باستخدام events -> declared nowhere now, so instead
    # flip the test: replace the WORD with different text in the ASS
    ass_text_bad = ass_text.replace("باستخدام", "")
    ass, frame = _burn(ass_text_bad, tmp_path)
    dead, live = tg.ink_check(frame, ass)
    assert live  # other words still drawn
    v = tg.render_check(frame, S1.split(), base_dir="R",
                        frame_size=(1920, 1080), ass_path=ass)
    assert not v.ok and "باستخدام" in v.missing_words
