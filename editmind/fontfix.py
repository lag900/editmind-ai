"""fontfix: documented repair of gftools-stripped Arabic PF-B cmap entries.

User directive (Telegram 30374046, item 7): originals are NEVER modified.
patch_font() reads an original and writes a SEPARATE patched file; every
patch is recorded in a manifest (original sha256, patched sha256, patch id,
reason). Why the patch exists: libass's FriBidi joining path resolves
isolated-context Arabic letters to Presentation Forms-B codepoints; fonts
built with gftools strip those cmap entries, so the glyphs render as
.notdef (dropped letters / tofu). The isolated form of these letters is
glyph-identical to the base letter, so aliasing is exact. Lam-alef PF-B
ligatures are aliased to the font's own ligature glyph when one exists
(named uniFEFx or discoverable via GSUB rlig); fonts without one cannot be
repaired this way and must fail the textgate font check instead.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from fontTools.ttLib import TTFont

PATCH_ID = "arabic-pfb-isolated-cmap-alias-v2"

def _pfb_forms() -> dict[int, tuple[str, int]]:
    """All PF-B codepoints with a single-char decomposition:
    cp -> (form, base_cp). unicodedata is authoritative; a hand-written
    map previously shipped with shifted entries (FE83->0622 etc.)."""
    import unicodedata
    out = {}
    for cp in range(0xFB50, 0xFF00):
        d = unicodedata.decomposition(chr(cp)).split()
        if len(d) == 2 and d[0] in ("<isolated>", "<final>",
                                    "<initial>", "<medial>"):
            out[cp] = (d[0][1:-1], int(d[1], 16))
    return out


ISOLATED = {cp: base for cp, (form, base) in _pfb_forms().items()
            if form == "isolated"}

# lam-alef PF-B ligatures -> (lam, alef-variant) base codepoints
LAM_ALEF = {
    0xFEF5: (0x0644, 0x0622), 0xFEF6: (0x0644, 0x0622),
    0xFEF7: (0x0644, 0x0623), 0xFEF8: (0x0644, 0x0623),
    0xFEF9: (0x0644, 0x0625), 0xFEFA: (0x0644, 0x0625),
    0xFEFB: (0x0644, 0x0627), 0xFEFC: (0x0644, 0x0627),
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _ligature_glyph(font: TTFont, first: str, second: str) -> str | None:
    """Find the rlig/liga ligature glyph for (first, second) via GSUB."""
    if "GSUB" not in font:
        return None
    glyph_order = font.getGlyphOrder()
    try:
        for rec in font["GSUB"].table.FeatureList.FeatureRecord:
            if rec.FeatureTag not in ("rlig", "liga", "ccmp"):
                continue
            for idx in rec.Feature.LookupListIndex:
                lookup = font["GSUB"].table.LookupList.Lookup[idx]
                for st in lookup.SubTable:
                    if st.LookupType != 4:  # LigatureSubst
                        continue
                    for gname, ligs in st.ligatures.items():
                        if gname != first:
                            continue
                        for lig in ligs:
                            if lig.Component == [second]:
                                return lig.LigGlyph
    except Exception:
        return None
    return None


def arabic_cmap_gaps(path: str | Path) -> dict:
    """What the libass/FriBidi path needs but the cmap lacks. Pure read."""
    f = TTFont(str(path), fontNumber=0)
    cmap = f.getBestCmap()
    if 0x0627 not in cmap:
        return {"arabic": False, "missing_isolated": [], "missing_lam_alef": []}
    miss_iso = {cp: b for cp, b in ISOLATED.items()
                if cp not in cmap and b in cmap}
    miss_la = [cp for cp in LAM_ALEF if cp not in cmap]
    return {"arabic": True, "missing_isolated": miss_iso,
            "missing_lam_alef": miss_la}


def patch_font(original: str | Path, patched: str | Path) -> dict:
    """Write a documented patched copy; the original is never touched."""
    original, patched = Path(original), Path(patched)
    f = TTFont(str(original), fontNumber=0)
    cmap = f.getBestCmap()
    order = set(f.getGlyphOrder())
    aliases: dict[str, str] = {}
    la_unrepairable: list[str] = []

    def add(cp: int, glyph: str) -> None:
        for table in f["cmap"].tables:
            if table.isUnicode():
                table.cmap.setdefault(cp, glyph)
        aliases[f"U+{cp:04X}"] = glyph

    for pf, base in ISOLATED.items():
        if pf not in cmap and base in cmap:
            add(pf, cmap[base])
    for pf, (lam, alef) in LAM_ALEF.items():
        if pf in cmap:
            continue
        named = f"uni{pf:04X}"
        if named in order:
            add(pf, named)
        elif lam in cmap and alef in cmap:
            lig = _ligature_glyph(f, cmap[lam], cmap[alef])
            if lig:
                add(pf, lig)
            else:
                la_unrepairable.append(f"U+{pf:04X}")
    if aliases:
        patched.parent.mkdir(parents=True, exist_ok=True)
        f.save(str(patched))
    manifest = {
        "patch_id": PATCH_ID,
        "applied_at": datetime.now(timezone.utc).isoformat(),
        "original": str(original), "original_sha256": _sha256(original),
        "patched": str(patched) if aliases else None,
        "patched_sha256": _sha256(patched) if aliases else None,
        "aliases_added": aliases,
        "lam_alef_unrepairable": la_unrepairable,
        "reason": "gftools-stripped Arabic PF-B cmap entries break the "
                  "libass/FriBidi render path (dropped isolated letters)",
    }
    return manifest


PATCH_ID_V3 = "arabic-lam-alef-composite-v3.2"

# Lam-alef PF-B ligature -> alef glyph candidates, first existing wins.
# Several gftools-era builds map these codepoints to hollow-rectangle
# placeholder glyphs (measured: Cairo's uniFEFB = an 11-point empty box);
# libass's FriBidi path resolves lam+alef to these codepoints, so لا
# prints as a box. Measured libass/FriBidi behaviour (burn tests):
#   - ISOLATED forms (word-initial لا): FriBidi consumes BOTH chars into
#     the ligature codepoint -> glyph must contain lam + alef.
#   - FINAL forms (lam joined from the left, e.g. ويلا): FriBidi KEEPS
#     the lam glyph and replaces only the alef -> glyph must contain the
#     ALEF ONLY, or the lam doubles (measured: ويلا rendered ويللا).
_ISOLATED_LA = {0xFEF5: ("uniFE81", "uni0622"), 0xFEF7: ("uniFE83", "uni0623"),
                0xFEF9: ("uniFE87", "uni0625"), 0xFEFB: ("uniFE8D", "uni0627")}
_FINAL_LA = {0xFEF6: ("uniFE82", "uni0622"), 0xFEF8: ("uniFE84", "uni0623"),
             0xFEFA: ("uniFE88", "uni0625"), 0xFEFC: ("uniFE8E", "uni0627")}


def _looks_like_box(glyf, name: str) -> bool:
    """Placeholder-rectangle test. A hollow rectangle has exactly two
    axis-aligned rectangular contours (measured: Cairo's uniFEFB = an
    11-point box, x/y at <= 4 distinct positions each). A plain alef
    stroke is one tapered contour with many distinct coordinates, and a
    square dot mark is one 4-point contour: neither is a box."""
    if name not in glyf:
        return False
    g = glyf[name]
    if g.isComposite():
        return False
    if g.numberOfContours == 0:
        return True  # empty glyph: a letter that prints nothing
    if g.numberOfContours != 2 or len(g.coordinates) > 16:
        return False
    xs = {round(x, 1) for x, _ in g.coordinates}
    ys = {round(y, 1) for _, y in g.coordinates}
    return len(xs) <= 4 and len(ys) <= 4


PATCH_ID_V4 = "arabic-pfb-placeholder-alias-v4"

# Right-joining-only letters: their FINAL presentation form is
# glyph-identical to the isolated/base glyph (the join is drawn by the
# preceding letter's exit stroke), so aliasing is exact.
_RJOIN_BASES = {0x0621, 0x0622, 0x0623, 0x0624, 0x0625, 0x0627, 0x0629,
                0x062F, 0x0630, 0x0631, 0x0632, 0x0648, 0x0649}


def patch_pfb_placeholders(original, patched) -> dict:
    """v4: gftools builds either strip PF-B cmap entries (v2's case) or
    map them to hollow-rectangle placeholder glyphs (measured: Cairo's
    uniFEFB pre-v3; أ/إ isolated forms FE85/FE87 missing entirely while
    their finals exist). libass/FriBidi resolves letters in
    isolated/final position to these codepoints, so stripped-or-box
    entries print as rectangles. For isolated forms of any letter and
    final forms of right-joining-only letters the base glyph is exact,
    so repoint the cmap entry to it. Remaining placeholder boxes
    (initial/medial forms, dual-joining finals) are reported, not
    guessed. Originals are never modified."""
    original, patched = Path(original), Path(patched)
    f = TTFont(str(original), fontNumber=0)
    if "glyf" not in f:
        return {"patch_id": PATCH_ID_V4, "patched": None,
                "repointed": [], "unrepairable_boxes": [],
                "reason": "not a glyf font"}
    glyf, cmap = f["glyf"], f.getBestCmap()
    repointed, boxes_left = [], []
    for cp, (form, base) in _pfb_forms().items():
        if base not in cmap:
            continue
        name = cmap.get(cp)
        is_box = name is not None and _looks_like_box(glyf, name)
        exact = form == "isolated" or (form == "final"
                                       and base in _RJOIN_BASES)
        if not exact:
            if is_box:
                boxes_left.append(f"U+{cp:04X}")
            continue
        # isolated forms are glyph-identical to the base letter by
        # definition: always repoint (also repairs wrong legacy aliases
        # from the old hand-written map). Finals: only missing/box.
        if form == "isolated":
            if name == cmap[base]:
                continue
        elif name is not None and not is_box:
            continue
        for table in f["cmap"].tables:
            if table.isUnicode():
                table.cmap[cp] = cmap[base]
        repointed.append(f"U+{cp:04X}->U+{base:04X}")
    manifest = {
        "patch_id": PATCH_ID_V4,
        "applied_at": datetime.now(timezone.utc).isoformat(),
        "original": str(original), "original_sha256": _sha256(original),
        "patched": None, "repointed": repointed,
        "unrepairable_boxes": boxes_left,
        "reason": "PF-B entries stripped or mapped to placeholder boxes "
                  "print as rectangles on the libass/FriBidi path "
                  "(measured on hamza-alef letters in rendered captions)",
    }
    if repointed:
        patched.parent.mkdir(parents=True, exist_ok=True)
        f.save(str(patched))
        manifest["patched"] = str(patched)
        manifest["patched_sha256"] = _sha256(patched)
    return manifest


def patch_lam_alef_composites(original, patched) -> dict:
    """v3.2: rebuild lam-alef PF-B glyphs per the measured libass/FriBidi
    contract: isolated forms = lam+alef composite (both chars consumed),
    final forms = alef-only composite (the shaper keeps the lam glyph).
    Originals are never modified."""
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    from fontTools.pens.transformPen import TransformPen
    from fontTools.misc.transform import Transform
    from fontTools.ttLib.tables._g_l_y_f import Glyph, GlyphComponent
    original, patched = Path(original), Path(patched)
    f = TTFont(str(original), fontNumber=0)
    if "glyf" not in f:
        return {"patched": None, "rebuilt": [], "reason": "not a glyf font"}
    glyf, hmtx, cmap = f["glyf"], f["hmtx"], f.getBestCmap()
    order = set(f.getGlyphOrder())
    lam = next((g for g in ("uniFEE0", "uni0644") if g in order), None)
    if lam is None and 0x0644 in cmap:
        lam = cmap[0x0644]
    rebuilt = []

    def _alef(cands):
        g = next((a for a in cands if a in order), None)
        if g is None and int(cands[-1][3:], 16) in cmap:
            g = cmap[int(cands[-1][3:], 16)]
        return g

    def _put(cp, comps, adv):
        target = f"uni{cp:04X}"
        existing = cmap.get(cp)
        if existing and not _looks_like_box(glyf, existing):
            eg = glyf[existing]
            if not eg.isComposite():
                return None  # real drawn glyph: keep the font's own
            # flatten into a SIMPLE glyph: FreeType/libass renders our
            # hand-built composites as hollow boxes (flag/nesting
            # sensitivity), so no composite output survives here
        pen = TTGlyphPen(f.getGlyphSet())
        gs = f.getGlyphSet()
        for gname, x in comps:
            tp = TransformPen(pen, Transform(1, 0, 0, 1, x, 0))
            gs[gname].draw(tp)
        name = target if target in order else (existing or target)
        glyf[name] = pen.glyph()
        hmtx[name] = (adv, 0)
        for table in f["cmap"].tables:
            if table.isUnicode():
                table.cmap[cp] = name
        return f"U+{cp:04X}=" + "+".join(c[0] for c in comps)

    if lam:
        lam_adv = hmtx[lam][0]
        for cp, cands in _ISOLATED_LA.items():
            alef = _alef(cands)
            if alef:
                r = _put(cp, [(lam, 0), (alef, lam_adv)],
                         lam_adv + hmtx[alef][0])
                if r:
                    rebuilt.append(r)
    for cp, cands in _FINAL_LA.items():
        alef = _alef(cands)
        if alef:
            r = _put(cp, [(alef, 0)], hmtx[alef][0])
            if r:
                rebuilt.append(r)
    manifest = {
        "patch_id": PATCH_ID_V3,
        "applied_at": datetime.now(timezone.utc).isoformat(),
        "original": str(original), "original_sha256": _sha256(original),
        "patched": None, "rebuilt": rebuilt,
        "reason": "lam-alef PF-B cmap entries point to placeholder box "
                  "glyphs; libass/FriBidi resolves لا to them (tofu-like "
                  "rectangles in captions)",
    }
    if rebuilt:
        # variable fonts: our flattened glyphs invalidate gvar deltas;
        # drop variation records for the names we replaced (font stays
        # variable for everything else)
        if "gvar" in f:
            for cp in list(_ISOLATED_LA) + list(_FINAL_LA):
                name = cmap.get(cp)
                if name and name in f["gvar"].variations:
                    del f["gvar"].variations[name]
        try:
            patched.parent.mkdir(parents=True, exist_ok=True)
            f.save(str(patched))
        except Exception:
            # gvar data beyond our glyphs is corrupt: fall back to a
            # static font rather than a broken one (documented)
            for tag in ("gvar", "fvar", "avar", "STAT"):
                if tag in f:
                    del f[tag]
            f.save(str(patched))
            manifest["static_fallback"] = True
        manifest["patched"] = str(patched)
        manifest["patched_sha256"] = _sha256(patched)
    return manifest
