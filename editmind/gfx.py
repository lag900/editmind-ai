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


def make_term_chip(term: str, arabic_hint: str, out: str | Path,
                   size: tuple[int, int] = (1920, 1080),
                   side: str = "right",
                   scale: float = 1.0) -> dict:
    """Kinetic term chip (Phase 5B): a small pill with ONLY the verified
    Latin term + optional short Arabic gloss - never an ASR paragraph.
    `scale` renders the pop animation states (0.82 -> 0.94 -> 1.0)."""
    W, H = size
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    lat = _font_file("Inter", 700)
    ar_b = _font_file("Cairo", 700)
    f_t = ImageFont.truetype(lat, int(84 * scale))
    tw = dr.textlength(term, font=f_t)
    f_a = ImageFont.truetype(ar_b, int(44 * scale))
    aw = dr.textlength(arabic_hint, font=f_a) if arabic_hint else 0
    pad = int(44 * scale)
    bw = int(max(tw, aw) + pad * 2)
    bh = int(150 * scale + (66 * scale if arabic_hint else 0))
    cx = int(W * 0.24) if side == "left" else int(W * 0.76)
    cy = int(H * 0.30)
    x0, y0 = cx - bw // 2, cy - bh // 2
    dr.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=int(28 * scale),
                         fill=(18, 22, 30, 232))
    dr.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=int(28 * scale),
                         outline=(94, 234, 212), width=max(2, int(3 * scale)))
    ty = y0 + int(70 * scale)
    dr.text((cx, ty), term, font=f_t, anchor="mm", fill=(94, 234, 212))
    if arabic_hint:
        dr.text((cx, y0 + int(140 * scale)), arabic_hint, font=f_a,
                anchor="mm", direction="rtl", fill=(235, 235, 235))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    return {"path": str(out), "kind": "term_chip", "center": [cx, cy],
            "scale": scale, "fonts": {"latin": lat, "arabic": ar_b}}


def make_flow_diagram(nodes: list[str], out: str | Path,
                      size: tuple[int, int] = (1920, 1080),
                      side: str = "right",
                      arrows_up_to: int | None = None) -> dict:
    """Concept flow diagram (Phase 5B): rounded nodes with flowing arrows
    (input -> process -> output). `arrows_up_to` renders the reveal
    animation states: arrows drawn only up to that index. All labels are
    caller-supplied from verified content detection, never raw ASR."""
    W, H = size
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    lat = _font_file("Inter", 700)
    f_n = ImageFont.truetype(lat, 52)
    n = len(nodes)
    bw, bh, gap = 240, 120, 90
    total = n * bw + (n - 1) * gap
    cx = int(W * 0.25) if side == "left" else int(W * 0.75)
    x = cx - total // 2
    cy = int(H * 0.32)
    colors = [(94, 234, 212), (147, 197, 253), (252, 211, 77)]
    for i, label in enumerate(nodes):
        x0 = x + i * (bw + gap)
        dr.rounded_rectangle([x0, cy - bh // 2, x0 + bw, cy + bh // 2],
                             radius=24, fill=(18, 22, 30, 235),
                             outline=colors[i % 3], width=3)
        dr.text((x0 + bw / 2, cy), label, font=f_n, anchor="mm",
                fill=colors[i % 3])
        if i < n - 1 and (arrows_up_to is None or i < arrows_up_to):
            ax0 = x0 + bw + 18
            ax1 = x0 + bw + gap - 18
            ay = cy
            dr.line([ax0, ay, ax1, ay], fill=(200, 205, 215), width=8)
            dr.polygon([(ax1, ay - 18), (ax1 + 26, ay), (ax1, ay + 18)],
                       fill=(200, 205, 215))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    return {"path": str(out), "kind": "flow_diagram", "nodes": nodes,
            "arrows_up_to": arrows_up_to,
            "fonts": {"latin": lat}}

# Generic CS keyword set for syntax colouring of the code-assembly card.
# Terms the SPEAKER said accumulate as tokens; colour is the only thing
# the card adds, never unspoken words.
CODE_KEYWORDS = {"def", "return", "if", "else", "elif", "for", "while",
                 "in", "import", "from", "class", "lambda", "print",
                 "function", "define", "const", "let", "var", "int",
                 "float", "string", "true", "false", "none", "null"}


def make_code_tokens(tokens: list[str], out: str | Path,
                     size: tuple[int, int] = (1920, 1080),
                     side: str = "right",
                     fresh: int = -1) -> dict:
    """Animated code-assembly card (Phase 5B creative scenes): an editor
    panel where each spoken technical term appears as a code token when
    the voice names it (anchored to word timings by the caller, each
    element <= 0.6 s after its word per the adopted graphics-anchoring
    rule). `fresh` is the index of the token that just arrived (accent).
    Only the spoken terms are drawn; no unspoken code is invented."""
    W, H = size
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    mono = _font_file("JetBrains Mono", 700)
    f_t = ImageFont.truetype(mono, 64)
    pad_x, pad_y = 56, 44
    gap = 26
    widths = [dr.textlength(t, font=f_t) for t in tokens]
    bw = int(sum(widths) + gap * max(0, len(tokens) - 1) + pad_x * 2)
    bw = max(bw, 320)
    bh = 64 + pad_y * 2
    cx = int(W * 0.27) if side == "left" else int(W * 0.73)
    cy = int(H * 0.30)
    x0, y0 = cx - bw // 2, cy - bh // 2
    dr.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=22,
                         fill=(13, 17, 23, 235))
    dr.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=22,
                         outline=(63, 63, 70), width=2)
    # editor dots
    for i, c in enumerate(((255, 95, 86), (255, 189, 46), (39, 201, 63))):
        dr.ellipse([x0 + 22 + i * 26, y0 + 16, x0 + 34 + i * 26, y0 + 28],
                   fill=c + (255,))
    tx = x0 + pad_x
    ty = y0 + pad_y + 32
    for i, t in enumerate(tokens):
        if i == fresh:
            fill = (94, 234, 212)          # just-named token: accent
        elif t.lower() in CODE_KEYWORDS:
            fill = (198, 120, 221)         # settled keyword
        else:
            fill = (235, 235, 235)         # settled identifier/literal
        dr.text((tx, ty), t, font=f_t, fill=fill)
        tx += widths[i] + gap
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    return {"path": str(out), "kind": "code_assembly",
            "center": [cx, cy], "fonts": {"mono": mono}}



def _scene_bg(size: tuple[int, int]) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    """Opaque full-frame scene background: deep slate + a faint grid so
    holds are never a flat void (micro-texture, adopted motion doctrine)."""
    W, H = size
    im = Image.new("RGBA", (W, H), (10, 12, 18, 255))
    dr = ImageDraw.Draw(im)
    # solid low-contrast lines: alpha-blended ones would let the footage
    # bleed through, the scene must stay fully opaque
    for gx in range(0, W, 64):
        dr.line([(gx, 0), (gx, H)], fill=(21, 25, 34, 255))
    for gy in range(0, H, 64):
        dr.line([(0, gy), (W, gy)], fill=(21, 25, 34, 255))
    return im, dr


def make_code_editor_scene(tokens: list[str], out: str | Path,
                           size: tuple[int, int] = (1920, 1080),
                           fresh: int = -1) -> dict:
    """FULL-SCREEN animated code editor scene (Phase 7): replaces the
    footage for a segment. Same anchoring contract as make_code_tokens -
    only spoken terms appear, each when the voice names it; the scene
    adds a cursor block on the just-named token and window chrome."""
    W, H = size
    im, dr = _scene_bg(size)
    mono = _font_file("JetBrains Mono", 700)
    lat = _font_file("Inter", 700)
    pw, ph = int(W * 0.74), int(H * 0.64)
    x0, y0 = (W - pw) // 2, int(H * 0.15)
    dr.rounded_rectangle([x0, y0, x0 + pw, y0 + ph], radius=26,
                         fill=(13, 17, 23, 255), outline=(63, 63, 70, 255),
                         width=3)
    for i, c in enumerate(((255, 95, 86), (255, 189, 46), (39, 201, 63))):
        dr.ellipse([x0 + 30 + i * 36, y0 + 26, x0 + 48 + i * 36, y0 + 44],
                   fill=c + (255,))
    f_cap = ImageFont.truetype(lat, 34)
    dr.text((x0 + pw / 2, y0 + 36), "editor", font=f_cap, anchor="mm",
            fill=(120, 126, 138))
    dr.line([(x0, y0 + 66), (x0 + pw, y0 + 66)], fill=(63, 63, 70, 255),
            width=2)
    f_t = ImageFont.truetype(mono, 96)
    gap, pad, line_h = 36, 72, 140
    tx, ty = x0 + pad, y0 + 66 + 70
    max_x = x0 + pw - pad
    for i, t in enumerate(tokens):
        w = dr.textlength(t, font=f_t)
        if tx + w > max_x:
            tx = x0 + pad
            ty += line_h
        if i == fresh:
            fill = (94, 234, 212)
        elif t.lower() in CODE_KEYWORDS:
            fill = (198, 120, 221)
        else:
            fill = (235, 235, 235)
        dr.text((tx, ty), t, font=f_t, fill=fill)
        if i == fresh:
            dr.rectangle([tx + w + 16, ty + 10, tx + w + 16 + 48, ty + 104],
                         outline=(94, 234, 212, 255), width=4)
        tx += w + gap
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    return {"path": str(out), "kind": "code_editor_scene",
            "fonts": {"mono": mono, "latin": lat}}


def make_term_scene(term: str, gloss: str, out: str | Path,
                    size: tuple[int, int] = (1920, 1080),
                    scale: float = 1.0) -> dict:
    """FULL-SCREEN kinetic term scene (Phase 7): the spoken term huge in
    the center with its Arabic gloss and an accent underline; `scale`
    renders the entrance states (0.90 -> 0.96 -> 1.0)."""
    W, H = size
    im, dr = _scene_bg(size)
    lat = _font_file("Inter", 800)
    ar_b = _font_file("Cairo", 700)
    f_t = ImageFont.truetype(lat, int(200 * scale))
    tw = dr.textlength(term, font=f_t)
    cx, cy = W // 2, int(H * 0.44)
    dr.text((cx, cy), term, font=f_t, anchor="mm", fill=(94, 234, 212))
    uw = int(tw * 1.08)
    dr.rounded_rectangle([cx - uw // 2, cy + int(120 * scale),
                          cx + uw // 2, cy + int(120 * scale) + 14],
                         radius=7, fill=(94, 234, 212, 255))
    if gloss:
        f_a = ImageFont.truetype(ar_b, int(96 * scale))
        dr.text((cx, cy + int(220 * scale)), gloss, font=f_a, anchor="mm",
                direction="rtl", fill=(235, 235, 235))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    return {"path": str(out), "kind": "term_scene", "scale": scale,
            "fonts": {"latin": lat, "arabic": ar_b}}


def zoom_variant(src: str | Path, out: str | Path,
                 factor: float = 1.03) -> str:
    """Slow-zoom variant of a full-frame scene: resize by `factor` and
    center-crop back to the original size. Used for hold micro-life (an
    adopted rule: a hold needs subtle motion, never a frozen frame)."""
    im = Image.open(src)
    W, H = im.size
    zw, zh = int(W * factor), int(H * factor)
    im = im.resize((zw, zh), Image.LANCZOS)
    x0, y0 = (zw - W) // 2, (zh - H) // 2
    im.crop((x0, y0, x0 + W, y0 + H)).save(out)
    return str(out)
