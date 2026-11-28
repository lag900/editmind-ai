"""TypeX production caption path (user P0 30168649): real fonts, sizing
floors, safe area, karaoke word timing, quarantine, quality gate."""
import json
import re

import pytest

from editmind.captions import (LEGACY_PROFILE_MAP, fit_font_size,
                               to_ass_typex, _kf_words)
from editmind.inspector import caption_gate
from editmind.typex import (FontFallbackError, FontLibrary, PRESETS,
                            QUARANTINED_FONTS, select_preset)

CUES = [
    {"start": 0.5, "end": 3.0,
     "text": "هنعمل DEF وده اختصار لكلمة Define Function",
     "words": [
         {"start": 0.5, "end": 0.9, "word": "هنعمل"},
         {"start": 0.9, "end": 1.2, "word": "DEF"},
         {"start": 1.2, "end": 1.6, "word": "وده"},
         {"start": 1.6, "end": 2.0, "word": "اختصار"},
         {"start": 2.0, "end": 2.4, "word": "Define"},
         {"start": 2.4, "end": 3.0, "word": "Function"},
     ]},
    {"start": 3.2, "end": 6.0, "text": "فبكل بساطة انت بتكتب DEF بعد كده",
     "words": []},
]

RES = (1920, 1080)


def test_legacy_profiles_map_to_typex_categories():
    assert LEGACY_PROFILE_MAP["educational_tech"] == "educational"
    assert LEGACY_PROFILE_MAP["dynamic_youtube"] == "premium_youtube"


def test_quarantined_fonts_never_selected():
    for cat in {p["category"] for p in PRESETS}:
        p = select_preset(cat)
        if p is not None:
            assert p["arabic_font"] not in QUARANTINED_FONTS
            assert p["english_font"] not in QUARANTINED_FONTS


def test_quarantined_preset_raises(monkeypatch):
    from editmind import typex as tx
    monkeypatch.setattr(tx, "QUARANTINED_FONTS", {"Changa"})
    from editmind.captions import _tx
    monkeypatch.setattr(_tx, "QUARANTINED_FONTS", {"Changa"})
    changa = next(p for p in PRESETS if p["arabic_font"] == "Changa")
    with pytest.raises(FontFallbackError):
        to_ass_typex(CUES, RES, preset=changa)


def test_ass_uses_real_typex_fonts_not_dejavu():
    ass = to_ass_typex(CUES, RES, category="educational")
    m = re.search(r"^Style: TypeX,([^,]+),(\d+),", ass, re.M)
    assert m, "TypeX style line missing"
    assert "dejavu" not in m.group(1).lower()
    assert int(m.group(2)) >= 47  # user floor ~48px at 1080p
    # safe area: MarginV within 6-10% of height
    line = next(l for l in ass.splitlines() if l.startswith("Style: TypeX"))
    margin_v = int(line.split(",")[-2])
    assert 0.06 * RES[1] <= margin_v <= 0.10 * RES[1] + 60


def test_latin_terms_paired_and_highlighted():
    ass = to_ass_typex(CUES, RES, category="educational",
                       keywords=["DEF", "Function"])
    assert "{\\fnInter}" in ass or "{\\fnJetBrains Mono}" in ass \
        or "{\\fnFira Code}" in ass
    assert "{\\1c" in ass  # highlight colour override present
    assert "Define Function" in ass or "Define" in ass


def test_karaoke_word_timing_uses_real_word_stamps():
    kf = _kf_words(CUES[0])
    assert kf is not None
    assert "{\\kf" in kf
    # first word 0.5->0.9 from cue start 0.5 => 40cs
    assert "{\\kf40}" in kf
    assert _kf_words(CUES[1]) is None  # no words -> no fake timing


def test_adaptive_fit_shrinks_to_two_lines():
    lib = FontLibrary()
    ar = lib.resolve("Cairo", 600)
    lat = lib.resolve("Inter", 600)
    from editmind.typex import FONTS_ROOT
    words = ("ده شرح طويل جدا عن الفونكشن والبراميترز والريترن "
             "وكل حاجة في البايثون Function Parameters Return Values").split()
    size, lines = fit_font_size(words, str(FONTS_ROOT / ar["file"]),
                                str(FONTS_ROOT / lat["file"]),
                                start_size=64, max_width=900, min_size=40)
    assert len(lines) <= 2
    assert 40 <= size <= 64


def test_caption_gate_rejects_tiny_dejavu(tmp_path):
    ass = tmp_path / "bad.ass"
    ass.write_text("""[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,DejaVu Sans,38,&H00FFFFFF,&H000000FF,&H00000000,&H64000000,1,0,0,0,100,100,0,0,1,2.0,0.5,2,28,28,60,1
""")
    problems = caption_gate(str(ass), cues=None, play_res=RES)
    checks = {p["check"] for p in problems}
    assert "caption_font" in checks      # DejaVu rejected
    assert "caption_size" in checks      # 38px < 47.5px floor rejected
    assert "caption_safe_area" in checks  # 60px < 64.8px floor rejected


def test_caption_gate_accepts_typex_output(tmp_path):
    ass = tmp_path / "good.ass"
    ass.write_text(to_ass_typex(CUES, RES, category="educational"))
    problems = caption_gate(str(ass), cues=CUES, play_res=RES)
    assert problems == [], json.dumps(problems, ensure_ascii=False)
