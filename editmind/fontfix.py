"""Add Arabic Presentation Forms-B ISOLATED cmap aliases.

libass's FriBidi joining path resolves isolated Arabic letters to PF-B
codepoints (FE8D etc). gftools-built fonts strip those cmap entries, so the
glyphs render as .notdef (dropped). The isolated form of these letters is
glyph-identical to the base letter, so alias PF-B -> base glyph id.
"""
from fontTools.ttLib import TTFont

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

def patch(path, out=None):
    f = TTFont(path, fontNumber=0)
    cmap = f.getBestCmap()
    added = []
    for pf, base in ISOLATED.items():
        if pf not in cmap and base in cmap:
            glyph = cmap[base]
            for table in f["cmap"].tables:
                if table.isUnicode() and pf not in table.cmap:
                    table.cmap[pf] = glyph
            added.append(hex(pf))
    if added:
        f.save(out or path)
    return added

if __name__ == "__main__":
    import sys
    for p in sys.argv[1:]:
        print(p, "added:", patch(p))
