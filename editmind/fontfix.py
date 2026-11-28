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

ISOLATED = {  # PF-B isolated codepoint -> base Arabic codepoint
    0xFE80: 0x0621, 0xFE83: 0x0622, 0xFE85: 0x0623, 0xFE87: 0x0625,
    0xFE89: 0x0626, 0xFE8B: 0x0649, 0xFE8D: 0x0627, 0xFE8F: 0x0628,
    0xFE93: 0x0629, 0xFE95: 0x062A, 0xFE99: 0x062B, 0xFE9D: 0x062C,
    0xFEA1: 0x062D, 0xFEA5: 0x062E, 0xFEA9: 0x062F, 0xFEAB: 0x0630,
    0xFEAD: 0x0631, 0xFEAF: 0x0632, 0xFEB1: 0x0633, 0xFEB5: 0x0634,
    0xFEB9: 0x0635, 0xFEBD: 0x0636, 0xFEC1: 0x0637, 0xFEC5: 0x0638,
    0xFEC9: 0x0639, 0xFECD: 0x063A, 0xFED1: 0x0641, 0xFED5: 0x0642,
    0xFED9: 0x0643, 0xFEDD: 0x0644, 0xFEE1: 0x0645, 0xFEE5: 0x0646,
    0xFEE9: 0x0647, 0xFEED: 0x0648, 0xFEF1: 0x064A,
    0xFE70: 0x064B, 0xFE72: 0x064C, 0xFE74: 0x064D, 0xFE76: 0x064E,
    0xFE78: 0x064F, 0xFE7A: 0x0650, 0xFE7C: 0x0651, 0xFE7E: 0x0652,
}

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


PATCH_ID_V3 = "arabic-lam-alef-composite-v3"

# PF-B lam-alef codepoint -> (lam glyph candidates, alef glyph candidates),
# first existing glyph wins. Several gftools-era builds map these
# codepoints to hollow-rectangle placeholder glyphs (measured: Cairo's
# uniFEFB is an 11-point empty box); libass's FriBidi path resolves
# lam+alef to these codepoints, so لا prints as a box. A composite of the
# font's own lam-final + alef letterforms is the exact unligated rendering
# (these fonts have no GSUB ligature for plain lam+alef anyway).
_LAM_FINAL = ("uniFEE0", "uni0644")
_ALEF_FORMS = {
    0xFEF5: ("uniFE83", "uni0622"), 0xFEF6: ("uniFE84", "uni0622"),
    0xFEF7: ("uniFE85", "uni0623"), 0xFEF8: ("uniFE86", "uni0623"),
    0xFEF9: ("uniFE87", "uni0625"), 0xFEFA: ("uniFE88", "uni0625"),
    0xFEFB: ("uniFE8D", "uni0627"), 0xFEFC: ("uniFE8E", "uni0627"),
}


def _looks_like_box(glyf, name: str) -> bool:
    if name not in glyf:
        return False
    g = glyf[name]
    if g.isComposite():
        return False
    return g.numberOfContours <= 2 and len(g.coordinates) <= 14


def patch_lam_alef_composites(original, patched) -> dict:
    """v3: replace placeholder lam-alef PF-B glyphs with composites of the
    font's own letterforms. Originals are never modified."""
    from fontTools.ttLib.tables._g_l_y_f import Glyph, GlyphComponent
    original, patched = Path(original), Path(patched)
    f = TTFont(str(original), fontNumber=0)
    if "glyf" not in f:
        return {"patched": None, "rebuilt": [], "reason": "not a glyf font"}
    glyf, hmtx, cmap = f["glyf"], f["hmtx"], f.getBestCmap()
    order = set(f.getGlyphOrder())
    lam = next((g for g in _LAM_FINAL if g in order), None)
    if lam is None and 0x0644 in cmap:
        lam = cmap[0x0644]
    rebuilt = []
    if lam:
        lam_adv = hmtx[lam][0]
        for cp, (final_form, base) in _ALEF_FORMS.items():
            target = f"uni{cp:04X}"
            alef = next((g for g in (final_form, base) if g in order), None)
            if alef is None and base and int(base[3:], 16) in cmap:
                alef = cmap[int(base[3:], 16)]
            if not alef:
                continue
            existing = cmap.get(cp)
            if existing and not _looks_like_box(glyf, existing):
                continue  # a real ligature glyph: keep the font's own
            comp = Glyph()
            comp.numberOfContours = -1
            comp.components = []
            c1 = GlyphComponent()
            c1.glyphName, c1.flags, c1.x, c1.y = lam, 0x0001 | 0x0002 | 0x0020 | 0x0200, 0, 0
            c2 = GlyphComponent()
            c2.glyphName, c2.flags, c2.x, c2.y = alef, 0x0001 | 0x0002, lam_adv, 0
            comp.components = [c1, c2]
            name = target if target in order else (existing or target)
            glyf[name] = comp
            hmtx[name] = (lam_adv + hmtx[alef][0], 0)
            for table in f["cmap"].tables:
                if table.isUnicode():
                    table.cmap[cp] = name
            rebuilt.append(f"U+{cp:04X}={lam}+{alef}")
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
        patched.parent.mkdir(parents=True, exist_ok=True)
        f.save(str(patched))
        manifest["patched"] = str(patched)
        manifest["patched_sha256"] = _sha256(patched)
    return manifest
