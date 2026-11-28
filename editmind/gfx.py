"""GFX: original locally generated graphic cards (Phase 5 item 3).

No external assets: cards are drawn with Pillow using verified production
fonts (validation-engine passed) and laid out for a 1920x1080 frame.
Arabic text is shaped and bidi-ordered by raqm (HarfBuzz + FriBidi inside
Pillow) - the same stack proven in the renderer comparison.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import typex

ACCENTS = {"term_card": (94, 234, 212), "code_card": (147, 197, 253),
           "stat_card": (253, 224, 71)}
PANEL = (16, 20, 30, 232)


def _font_file(family: str, weight: int = 400) -> str:
    lib = typex.FontLibrary()
    e = lib.resolve(family, weight)
    if not e:
        raise typex.FontFallbackError(f"no registry font for {family!r}")
    return str(typex.FONTS_ROOT / e["file"])


def _wrap_ar(draw: ImageDraw.ImageDraw, text: str, font, max_w: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=font, direction="rtl") <= max_w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines[:6]


def make_card(kind: str, title: str, body: str, out: str | Path,
              size: tuple[int, int] = (1920, 1080),
              side: str = "right") -> dict:
    """Draw one content-driven card PNG (transparent canvas, right panel).
    Returns the geometry + font evidence for the manifest."""
    W, H = size
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    accent = ACCENTS.get(kind, (200, 200, 200))
    pw, ph = int(W * 0.40), int(H * 0.44)
    px = W - pw - 72 if side == "right" else 72
    py = int(H * 0.20)
    dr.rounded_rectangle([px, py, px + pw, py + ph], radius=28, fill=PANEL)
    dr.rounded_rectangle([px, py, px + 10, py + ph], radius=5, fill=accent)

    lat = _font_file("Inter", 700)
    ar = _font_file("Cairo", 400)
    ar_b = _font_file("Cairo", 700)
    y = py + 44
    body = body.strip()
    if len(body) > 110:  # cards carry a glance, not the whole transcript
        body = body[:110].rsplit(" ", 1)[0] + " …"
    if kind == "stat_card":
        f_num = ImageFont.truetype(lat, 150)
        dr.text((px + pw / 2, y + 70), title, font=f_num, anchor="mm",
                fill=accent)
        y += 190
        f_body = ImageFont.truetype(ar, 40)
    elif kind == "code_card":
        chip = ImageFont.truetype(lat, 40)
        for kw in title.split(" / "):
            tw = dr.textlength(kw, font=chip) + 36
            dr.rounded_rectangle([px + pw - 44 - tw, y, px + pw - 44, y + 58],
                                 radius=12, outline=accent, width=2)
            dr.text((px + pw - 44 - tw / 2, y + 29), kw, font=chip,
                    anchor="mm", fill=(235, 235, 235))
            y += 76
        y += 8
        f_body = ImageFont.truetype(ar, 36)
    else:
        f_t = ImageFont.truetype(ar_b if any("\u0600" <= c <= "\u06ff"
                                             for c in title) else lat, 56)
        dr.text((px + pw - 44, y), title, font=f_t, anchor="ra",
                direction="rtl" if f_t is not lat else None, fill=accent)
        y += 96
        f_body = ImageFont.truetype(ar, 36)
    for line in _wrap_ar(dr, body, f_body, pw - 96):
        dr.text((px + pw - 52, y), line, font=f_body, anchor="ra",
                direction="rtl", fill=(232, 232, 236))
        y += int(f_body.size * 1.55)
        if y > py + ph - 40:
            break
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    return {"path": str(out), "kind": kind, "panel": [px, py, pw, ph],
            "side": side, "fonts": {"latin": lat, "arabic": ar}}


def lib_has(family: str) -> bool:
    return typex.FontLibrary().resolve(family, 400) is not None
