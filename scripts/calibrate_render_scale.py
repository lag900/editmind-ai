#!/usr/bin/env python3
"""Calibrate libass render scale per registry font (MEASURED, not theory).

Observed: libass renders some fonts smaller than the declared ASS size
(Cairo renders at 0.488x, DejaVu at 1.0x) - probably a metrics quirk in
how this libass build sizes certain sfnt outlines. Instead of guessing
from tables, we MEASURE: burn one Arabic and one Latin reference word at
declared size 100 through the exact production burn path, compare ink
widths against PIL's render of the same file, and store the ratio as
render_scale on the registry entry. The TypeX emitter then declares
wanted_size / render_scale and measures widths at wanted_size *
render_scale, so rendered reality matches the layout math.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

AR_WORD = "التعليم"
LAT_WORD = "Function"
DECLARED = 100


def ink_width(png: Path, y0: int) -> int:
    im = np.asarray(Image.open(png).convert("L"), dtype=np.int16)
    band = im[y0 - 80:y0 + 80, :]
    col = (band > 100).sum(0)
    xs = np.nonzero(col > 0)[0]
    return int(xs.max() - xs.min() + 1) if len(xs) else 0


def pil_ink(font_file: str, word: str, size: int) -> int:
    f = ImageFont.truetype(font_file, size)
    im = Image.new("L", (1200, 300))
    d = ImageDraw.Draw(im)
    d.text((40, 60), word, font=f, fill=255,
           direction="rtl" if any("\u0600" <= c <= "\u06ff" for c in word)
           else "ltr")
    a = np.asarray(im)
    ys, xs = np.nonzero(a > 100)
    return int(xs.max() - xs.min() + 1) if len(xs) else 0


def main():
    import sys
    sys.path.insert(0, "/home/sandbox/editmind-ai")
    from editmind import typex

    reg = json.loads(typex.REGISTRY_PATH.read_text())
    files = sorted({e["file"] for e in reg})
    ass = Path("/tmp/cal_scale.ass")
    out = Path("/tmp/cal_scale.png")
    results = {}
    for rel in files:
        font_file = typex.FONTS_ROOT / rel
        if not font_file.exists():
            continue
        fam = TTFont_name(font_file)
        ass.write_text(f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: T,{fam},{DECLARED},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,1.0,0,2,28,28,65,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,0:00:02.00,T,,0,0,0,,{{\\an5\\pos(600,400)}}{AR_WORD}
Dialogue: 0,0:00:00.00,0:00:02.00,T,,0,0,0,,{{\\an5\\pos(600,700)}}{LAT_WORD}
""")
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
             "color=c=0x101018:s=1920x1080:d=1", "-vf",
             f"subtitles='{ass}':fontsdir=/home/sandbox/.fonts",
             "-frames:v", "1", str(out)], check=True)
        la = ink_width(out, 400)
        ll = ink_width(out, 700)
        pa = pil_ink(str(font_file), AR_WORD, DECLARED)
        pl = pil_ink(str(font_file), LAT_WORD, DECLARED)
        scale_ar = la / pa if pa else 0.0
        scale_lat = ll / pl if pl else 0.0
        # Latin glyphs often come from the same file; when the font has no
        # Latin the render fell back - fall back to the Arabic scale then.
        scale = scale_ar if scale_ar > 0.1 else (scale_lat or 1.0)
        results[rel] = {"render_scale": round(scale, 4),
                        "render_scale_ar": round(scale_ar, 4),
                        "render_scale_lat": round(scale_lat, 4)}
        print(f"{rel}: ar={scale_ar:.3f} lat={scale_lat:.3f}")

    for e in reg:
        if e["file"] in results:
            e.update(results[e["file"]])
    typex.REGISTRY_PATH.write_text(json.dumps(reg, ensure_ascii=False,
                                              indent=1))
    print("registry updated:", sum(1 for e in reg if "render_scale" in e))


def TTFont_name(path: Path) -> str:
    from fontTools.ttLib import TTFont
    names = TTFont(path)["name"]
    for nid in (16, 1):
        n = names.getDebugName(nid)
        if n:
            return n
    return path.stem


if __name__ == "__main__":
    main()
