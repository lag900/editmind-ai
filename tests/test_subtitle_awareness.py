"""Subtitle Awareness tests (user steering 29952477).

Synthetic overlay clips are generated with PIL (DejaVuSans for Latin,
NotoNaskhArabic for Arabic via raqm shaping). The real VOA clip test is
skipped when the clip is absent - it is local evidence, not CI data.
"""
import os
import subprocess

import pytest
from PIL import Image, ImageDraw, ImageFont

from editmind.subtitle_awareness import (
    tesseract_available, detect_text_overlays, transcript_agreement,
    decide_caption_strategy)

LATIN_FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
ARABIC_FONT = "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf"
VOA = "/tmp/edit_test/raw.mp4"

pytestmark = pytest.mark.skipif(not tesseract_available(),
                                reason="tesseract not installed")


def _overlay_clip(path, lines, size=(640, 360)):
    """A clip whose bottom band shows `lines`, one per ~1s segment."""
    frames = []
    font = ImageFont.truetype(LATIN_FONT, 30)
    for line in lines:
        img = Image.new("RGB", size, (40, 40, 60))
        d = ImageDraw.Draw(img)
        d.text((size[0] // 2, int(size[1] * 0.85)), line, font=font,
               fill=(255, 255, 255), anchor="mm")
        frames.append(img)
    concat = []
    for i, img in enumerate(frames):
        p = f"/tmp/sa_frame_{i}.png"
        img.save(p)
        concat.append(f"file '{p}'\nduration 1.0")
    lst = "/tmp/sa_concat.txt"
    open(lst, "w").write("\n".join(concat))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat",
                    "-safe", "0", "-i", lst, "-f", "lavfi", "-i",
                    "anullsrc=r=44100:cl=mono", "-t", str(len(lines)),
                    "-pix_fmt", "yuv420p", path], check=True)
    return path


def test_changing_bottom_text_is_embedded_subtitles(tmp_path):
    clip = _overlay_clip(str(tmp_path / "subs.mp4"),
                         ["First subtitle line here", "then a second line",
                          "and finally a third"])
    res = detect_text_overlays(clip, samples=3, lang="eng")
    assert res["embedded_subtitles"] is True
    lower = [t for t in res["tracks"] if t["band"] == "lower"]
    assert lower and any(t["text_changes"] for t in lower)


def test_static_overlay_is_not_subtitles(tmp_path):
    clip = _overlay_clip(str(tmp_path / "static.mp4"),
                         ["CHANNEL LOGO TEXT"] * 3)
    res = detect_text_overlays(clip, samples=3, lang="eng")
    assert res["embedded_subtitles"] is False
    assert res["tracks"], "static text should still be tracked as an overlay"


def test_arabic_overlay_ocr(tmp_path):
    if "ara" not in subprocess.run(
            ["tesseract", "--list-langs"], capture_output=True,
            text=True).stdout:
        pytest.skip("ara.traineddata not installed")
    img = Image.new("RGB", (800, 300), (30, 30, 30))
    d = ImageDraw.Draw(img)
    font = ImageFont.truetype(ARABIC_FONT, 48)
    d.text((400, 150), "بتخزن البيانات", font=font, fill=(255, 255, 255),
           anchor="mm", direction="rtl", language="ar")
    png = str(tmp_path / "ara.png")
    img.save(png)
    clip = str(tmp_path / "ara.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1",
                    "-i", png, "-t", "3", "-pix_fmt", "yuv420p", clip],
                   check=True)
    res = detect_text_overlays(clip, samples=3, lang="ara")
    assert res["tracks"], "Arabic overlay text should be detected"
    # static text, middle band -> an overlay, not embedded subtitles
    assert res["embedded_subtitles"] is False


def test_clean_video_no_overlays(tmp_path):
    clip = str(tmp_path / "clean.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
                    "-i", "color=c=red:size=320x180:duration=2:rate=10",
                    "-pix_fmt", "yuv420p", clip], check=True)
    res = detect_text_overlays(clip, samples=3, lang="eng")
    assert res["embedded_subtitles"] is False
    assert res["tracks"] == []


@pytest.mark.skipif(not os.path.exists(VOA), reason="local VOA clip absent")
def test_real_voa_clip_embedded_subtitles():
    res = detect_text_overlays(VOA, samples=4, lang="eng")
    assert res["embedded_subtitles"] is True


# -- pure decision logic ----------------------------------------------------

def test_transcript_agreement():
    cues = [{"text": "the hash map stores key value pairs"}]
    assert transcript_agreement("hash map stores key value", cues) == 1.0
    assert transcript_agreement("completely different words spoken", cues) == 0.0


def test_decide_strategy_normal():
    s = decide_caption_strategy({"embedded_subtitles": False, "tracks": []},
                                [{"text": "hello"}])
    assert s["strategy"] == "normal" and s["placement"] == "bottom"


def test_decide_strategy_preserve():
    awareness = {"embedded_subtitles": True,
                 "tracks": [{"band": "lower",
                             "sample_text": "hash map stores key value"}]}
    s = decide_caption_strategy(awareness,
                                [{"text": "the hash map stores key value"}])
    assert s["strategy"] == "preserve" and s["placement"] == "none"


def test_decide_strategy_relocate():
    awareness = {"embedded_subtitles": True,
                 "tracks": [{"band": "lower",
                             "sample_text": "unrelated broadcaster text"}]}
    s = decide_caption_strategy(awareness,
                                [{"text": "the hash map stores key value"}])
    assert s["strategy"] == "relocate" and s["placement"] == "top"
