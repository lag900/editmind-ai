#!/usr/bin/env python3
"""Audit items 9-10: REAL renderer comparison, not just font comparison.

Renders the user's 4 test sentences through three text stacks at 1920x1080:

  1. libass-positioned  - the TypeX production path (patched font +
                          visual-order \\pos emitter, inactive karaoke state)
  2. Pillow + raqm      - HarfBuzz shaping + FriBidi bidi inside Pillow
  3. PangoCairo 1.50    - Pango layout (shaping + bidi + fontconfig fallback)

Every cell is verified with textgate.render_check (OCR ara_best+eng, reading
order, clipping) and the verified frames are tiled into one sheet per font
for visual review. A third sheet renders ORIGINAL (unpatched) Cairo through
libass vs Pango under an isolated fontconfig, proving the PF-B isolated-cmap
defect is specific to the libass/FriBidi stack: Pango/HarfBuzz render the
same original file correctly, which is why the patch targets libass only.

Outputs (NOT committed): /tmp/renderer_compare/{sheet_cairo,sheet_changa,sheet_original_cairo}.png
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from editmind import typex
from editmind.captions import to_ass_typex
from editmind.textgate import render_check

OUT = Path("/tmp/renderer_compare")
OUT.mkdir(exist_ok=True)

W, H = 1920, 1080
BG = (18, 18, 22)
SIZE = 64
BAND_TOP = H - 320  # caption region crop for the sheet

SENTENCES = [
    "الـ Function في Python بنكتبها باستخدام def.",
    "الـ Parameters هي البيانات اللي بنبعتها للـ Function.",
    "بنستخدم return عشان نرجع القيمة.",
    "عندنا 5000 طالب داخل الـ Database.",
]


def synth_cue(text: str, dur: float = 4.0) -> dict:
    words = text.split()
    per = dur / len(words)
    return {"text": text, "start": 0.0, "end": dur,
            "words": [{"word": w, "start": i * per, "end": (i + 1) * per}
                      for i, w in enumerate(words)]}


def burn_libass(ass_path: Path, out_png: Path, fontconfig: Path | None = None,
                fontsdir: str | None = "/home/sandbox/.fonts"):
    env = dict(os.environ)
    if fontconfig:
        env["FONTCONFIG_FILE"] = str(fontconfig)
    vf = f"subtitles='{ass_path}'" + (f":fontsdir={fontsdir}" if fontsdir else "")
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i",
         f"color=c=0x121216:s={W}x{H}:d=1",
         "-vf", vf, "-frames:v", "1", str(out_png)],
        check=True, capture_output=True, env=env)


def cell_libass(sentence: str, preset_name: str, tag: str,
                fontconfig: Path | None = None,
                fontsdir: str | None = "/home/sandbox/.fonts"
                ) -> tuple[Path, Path]:
    ass = OUT / f"{tag}.ass"
    ass.write_text(to_ass_typex([synth_cue(sentence)], (W, H),
                                preset=preset_name, animate_words=False))
    png = OUT / f"{tag}.png"
    burn_libass(ass, png, fontconfig, fontsdir)
    return png, ass


def wrap_words(draw, words, font, max_w, direction):
    lines, cur = [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=font, direction=direction) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def cell_raqm(sentence: str, font_file: Path, tag: str) -> Path:
    im = Image.new("RGB", (W, H), BG)
    dr = ImageDraw.Draw(im)
    font = ImageFont.truetype(str(font_file), SIZE,
                              layout_engine=ImageFont.Layout.RAQM)
    lines = wrap_words(dr, sentence.split(), font, int(W * 0.9), "rtl")
    cy = H - 150 - (len(lines) - 1) * int(SIZE * 0.85)
    for li, line in enumerate(lines):
        dr.text((W / 2, cy + li * int(SIZE * 1.7)), line, font=font,
                anchor="mm", direction="rtl", language="ar",
                fill=(235, 235, 235))
    png = OUT / f"{tag}.png"
    im.save(png)
    return png


def cell_pango(sentence: str, family: str, tag: str,
               fontconfig: Path | None = None) -> Path:
    # isolated process so FONTCONFIG_FILE applies to pango's font lookup
    code = f"""
import gi
gi.require_version('Pango', '1.0'); gi.require_version('PangoCairo', '1.0')
from gi.repository import Pango, PangoCairo
import cairo, json, sys
sentence = json.loads(sys.argv[1])
W, H, SIZE = {W}, {H}, {SIZE}
surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
ctx = cairo.Context(surf)
ctx.set_source_rgb(0.071, 0.071, 0.086); ctx.paint()
layout = PangoCairo.create_layout(ctx)
layout.set_width(int(W * 0.9) * Pango.SCALE)
layout.set_alignment(Pango.Alignment.CENTER)
layout.set_font_description(Pango.font_description_from_string(
    {family!r} + ' ' + str(SIZE)))
layout.set_text(sentence, -1)
lw, lh = layout.get_pixel_size()
ctx.set_source_rgb(0.92, 0.92, 0.92)
ctx.move_to((W - lw) / 2, H - 150 - lh / 2 - lh / 2)
PangoCairo.show_layout(ctx, layout)
surf.write_to_png(sys.argv[2])
"""
    png = OUT / f"{tag}.png"
    env = dict(os.environ)
    if fontconfig:
        env["FONTCONFIG_FILE"] = str(fontconfig)
    subprocess.run(["python3", "-c", code, json.dumps(sentence), str(png)],
                   check=True, capture_output=True, env=env)
    return png


def build_sheet(rows: list[tuple[str, Path, bool, str]], out: Path,
                title: str):
    """rows: (label, frame_png, gate_ok, gate_note). Tiles caption bands."""
    label_h, band_h = 30, 330
    sheet = Image.new("RGB", (W, 46 + len(rows) * (label_h + band_h)), (8, 8, 10))
    dr = ImageDraw.Draw(sheet)
    lab_font = ImageFont.truetype(
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 22)
    dr.text((20, 12), title, font=lab_font, fill=(255, 255, 255))
    y = 46
    for label, png, ok, note in rows:
        mark = "PASS" if ok else "FAIL"
        color = (120, 220, 120) if ok else (240, 110, 110)
        dr.text((20, y + 3), f"[{mark}] {label}  -  {note}", font=lab_font,
                fill=color)
        im = Image.open(png).crop((0, BAND_TOP, W, H))
        sheet.paste(im.resize((W, band_h)), (0, y + label_h))
        y += label_h + band_h
    sheet.save(out)


def gate(png: Path, sentence: str, ass: Path | None = None) -> tuple[bool, str]:
    """Dual-pass OCR verdict: ara_best+eng first, then an eng-only pass so
    the Arabic model cannot garble Latin terms (observed: Cairo's Latin
    glyphs read as '07'/'0021100' under ara_best). libass cells also get
    the per-word ink backstop from render_check. Reading order and clipping
    still enforced. A word passes if EITHER OCR pass reads it."""
    from editmind.textgate import _ocr_tsv, normalize_ar, _close
    v = render_check(png, sentence.split(), frame_size=(W, H), ass_path=ass)
    if v.ok:
        return True, "ocr+order+clipping ok"
    eng = _ocr_tsv(png, langs="eng")
    still = []
    for w in v.missing_words:
        e = normalize_ar(w)
        hit = any(e == normalize_ar(o["text"]) or _close(e, normalize_ar(o["text"]))
                  for o in eng)
        if not hit:
            still.append(w)
    ok = not still and v.order_ok and not v.clipped
    note = []
    if still:
        note.append("missing: " + ",".join(still[:4]))
    if not v.order_ok:
        note.append("ORDER WRONG")
    if v.clipped:
        note.append("CLIPPED")
    return ok, ("; ".join(note) if note else "ok via eng OCR pass")


def isolated_fontconfig(font_file: Path) -> Path:
    d = OUT / "orig_fc"
    d.mkdir(exist_ok=True)
    target = d / font_file.name
    if not target.exists():
        target.write_bytes(font_file.read_bytes())
    conf = d / "fonts.conf"
    conf.write_text(
        '<?xml version="1.0"?>\n<!DOCTYPE fontconfig SYSTEM "fonts.dtd">\n'
        f'<fontconfig><dir>{d}</dir>'
        f'<cachedir>{d}/cache</cachedir></fontconfig>\n')
    return conf


def main():
    lib = typex.FontLibrary()
    fonts = {  # family -> (registry font file, libass preset)
        "Cairo": ("Cairo", "edu_clear"),
        "Changa": ("Changa", "yt_punch"),
    }
    for fam, (reg_fam, preset) in fonts.items():
        entry = lib.resolve(reg_fam, 700)
        font_file = typex.FONTS_ROOT / entry["file"]
        rows = []
        for si, s in enumerate(SENTENCES, 1):
            png, ass = cell_libass(s, preset, f"{fam.lower()}_{si}_libass")
            ok, note = gate(png, s, ass)
            rows.append((f"S{si} libass-positioned (TypeX production, "
                         f"inactive state)", png, ok, note))
            png = cell_raqm(s, font_file, f"{fam.lower()}_{si}_raqm")
            ok, note = gate(png, s)
            rows.append((f"S{si} Pillow+raqm (single font)", png, ok, note))
            png = cell_pango(s, fam, f"{fam.lower()}_{si}_pango")
            ok, note = gate(png, s)
            rows.append((f"S{si} PangoCairo 1.50", png, ok, note))
            print(f"{fam} S{si}: " + " | ".join(
                f"{r[0].split(' ', 1)[1].split('(')[0].strip()}={ 'P' if r[2] else 'F'}"
                for r in rows[-3:]))
        build_sheet(rows, OUT / f"sheet_{fam.lower()}.png",
                    f"Renderer comparison - {fam} (patched) - "
                    f"his 4 test sentences, real renders, OCR-gated")

    # Original (unpatched) Cairo: libass vs Pango, isolated fontconfig.
    orig = typex.FONTS_ROOT / "originals/arabic/cairo/Cairo[slnt,wght].ttf"
    fc = isolated_fontconfig(orig)
    rows = []
    for si, s in enumerate(SENTENCES, 1):
        png, ass = cell_libass(s, "edu_clear", f"orig_{si}_libass",
                               fontconfig=fc, fontsdir=None)
        ok, note = gate(png, s, ass)
        rows.append((f"S{si} ORIGINAL Cairo via libass (unpatched, isolated "
                     f"fontconfig)", png, ok, note))
        png = cell_pango(s, "Cairo", f"orig_{si}_pango", fontconfig=fc)
        ok, note = gate(png, s)
        rows.append((f"S{si} ORIGINAL Cairo via PangoCairo (same file)",
                     png, ok, note))
        print(f"ORIG S{si}: libass={'P' if rows[-2][2] else 'F'} "
              f"pango={'P' if rows[-1][2] else 'F'}")
    build_sheet(rows, OUT / "sheet_original_cairo.png",
                "Original unpatched Cairo: libass drops isolated letters, "
                "Pango renders the same file correctly")


if __name__ == "__main__":
    main()
