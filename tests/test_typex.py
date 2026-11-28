"""TypeX tests: every claim is checked against the real files on disk."""
import json
import pytest
from pathlib import Path
from editmind import typex
from editmind.typex import FontLibrary, PRESETS, PAIRINGS, select_preset, \
    preset_to_ass_style, auto_discover

lib = FontLibrary()


def test_registry_matches_disk():
    # item 7 (30374046): originals kept pristine, patched copies separate;
    # every ttf on disk is referenced by the registry or the patch manifest
    referenced = set()
    for e in lib.entries:
        referenced.add(e["file"])
        if "original_file" in e:
            referenced.add(e["original_file"])
    manifest = json.loads(
        (typex.FONTS_DIR / "patched" / "manifest.json").read_text())
    for m in manifest:
        if m.get("patched"):
            p = Path(m["patched"])
            if not p.is_absolute():
                p = Path.cwd() / p          # manifest may store repo-relative
            referenced.add(str(p.resolve().relative_to(
                typex.FONTS_DIR.resolve())))
    on_disk = {str(p.relative_to(typex.FONTS_DIR))
               for p in typex.FONTS_DIR.rglob("*.ttf")}
    assert referenced == on_disk
    # active files never equal their originals when a patch was applied
    for e in lib.entries:
        p = e.get("patch", {})
        if p.get("aliases"):
            assert e["file"] != e["original_file"]
            assert e["sha256"] != e["original_sha256"]


def test_all_55_requested_families_present():
    requested_arabic = ["Cairo", "Tajawal", "Alexandria", "IBM Plex Sans Arabic",
                        "Changa", "Almarai", "Readex Pro", "Rubik", "El Messiri",
                        "Noto Kufi Arabic", "Reem Kufi", "Lemonada",
                        "Baloo Bhaijaan 2", "Noto Sans Arabic",
                        "Noto Naskh Arabic", "Aref Ruqaa", "Amiri", "Lateef",
                        "Marhey", "Mada", "Markazi Text", "Lalezar", "Rakkas",
                        "Noto Nastaliq Urdu", "Playpen Sans Arabic"]
    for fam in requested_arabic:
        assert lib.resolve(fam) is not None, f"missing Arabic family {fam}"
        assert lib.resolve(fam)["arabic_basic"], f"{fam} lacks Arabic glyphs"
    requested_english = ["Inter", "Montserrat", "Poppins", "Outfit", "Manrope",
                         "Bebas Neue", "Anton", "Oswald", "Space Grotesk",
                         "DM Sans", "Sora", "Plus Jakarta Sans", "Roboto",
                         "Barlow Condensed", "Archivo Black", "JetBrains Mono",
                         "Fira Code", "IBM Plex Mono", "Space Mono", "Rajdhani",
                         "Fredoka", "Playfair Display", "Urbanist", "Righteous",
                         "Syne", "Bungee", "Russo One", "Exo 2", "Michroma",
                         "Ubuntu Mono"]
    for fam in requested_english:
        assert lib.resolve(fam) is not None, f"missing English family {fam}"


def test_licenses_preserved():
    lic = list((typex.FONTS_DIR / "licenses").glob("*"))
    assert len(lic) >= 55


def test_thirty_presets_and_fonts_resolve():
    assert len(PRESETS) == 30
    cats = {p["category"] for p in PRESETS}
    assert len(cats) == 13
    for p in PRESETS:
        assert lib.resolve(p["arabic_font"], p["weight"]), p["name"]
        assert lib.resolve(p["english_font"], p["weight"]), p["name"]
        assert lib.resolve(p["arabic_font"])["arabic_basic"]


def test_pairings_resolve():
    assert len(PAIRINGS) == 9
    for ar, en in PAIRINGS:
        assert lib.resolve(ar)["arabic_basic"]
        assert lib.resolve(en)["latin"]


def test_variable_fonts_cover_weight_range():
    e = lib.resolve("Cairo", 800)
    assert e is not None
    axes = {a["tag"]: a for a in e["variable_axes"]}
    assert "wght" in axes and axes["wght"]["min"] <= 800 <= axes["wght"]["max"]


def test_selection_is_deterministic():
    a = select_preset("educational")
    b = select_preset("educational")
    assert a == b and a["category"] == "educational"


def test_preset_to_ass_style_uses_arabic_font():
    p = select_preset("technology")
    line = preset_to_ass_style(p, (1920, 1080))
    assert p["arabic_font"] in line and line.startswith("Style: TypeX,")


def test_auto_discover_matches_disk():
    assert set(auto_discover()) == {
        p.parent.name for p in typex.FONTS_DIR.rglob("*.ttf")}


def test_pair_dialogue_wraps_latin_runs():
    from editmind.typex import pair_dialogue
    out = pair_dialogue("الـ HashMap بتخزن البيانات Key و Value",
                        "JetBrains Mono")
    assert "{\\fnJetBrains Mono}HashMap{\\fn}" in out
    assert "{\\fnJetBrains Mono}Key{\\fn}" in out
    # Arabic untouched - never reversed, never double-wrapped
    assert "بتخزن البيانات" in out
    assert out.count("{\\fnJetBrains Mono}") == 3


def test_style_bold_only_for_heavy_weights():
    p = select_preset("educational")          # weight 600
    line = preset_to_ass_style(p, (1920, 1080))
    assert ",0,0,0,0,100,100," in line        # Bold=0
    p2 = dict(p); p2["weight"] = 800
    assert ",1,0,0,0,100,100," in preset_to_ass_style(p2, (1920, 1080))


def test_presets_only_use_engine_verified_fonts():
    """No preset may reference a font the validation engine rejected, and
    every preset font must resolve to a real file that passes
    textgate.validate_font (cmap incl. PF-B isolateds + lam-alef, GSUB)."""
    from editmind import typex
    from editmind.textgate import validate_font
    lib = typex.FontLibrary()
    for p in typex.PRESETS:
        for role in ("arabic_font", "english_font"):
            fam = p[role]
            assert fam not in typex.REJECTED_FONTS, (
                f"preset {p['name']!r} uses engine-rejected font {fam!r}: "
                f"{typex.REJECTED_FONTS.get(fam)}")
            entry = lib.resolve(fam, p["weight"])
            assert entry, f"preset {p['name']!r}: {fam!r} does not resolve"
            verdict = validate_font(typex.FONTS_ROOT / entry["file"])
            assert verdict.ok, (f"preset {p['name']!r}: {fam!r} fails "
                                f"font validation: {verdict.problems}")
