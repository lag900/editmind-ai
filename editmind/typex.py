"""TypeX Professional Typography Engine (user spec: Telegram 30010477/30010479).

Shared typography system for CaptionX and MotionX. Local-first: every font
lives under assets/fonts/ (gitignored), verified against google/fonts with
license preserved in assets/fonts/licenses/. The registry
(editmind/typex_registry.json, committed) is built from REAL file
inspection (fontTools): family names, weight classes, variable axes,
Arabic/Latin coverage, sha256, byte size. No internet at render time.

Rendering: ASS/libass (ffmpeg subtitles filter) does Arabic shaping via
HarfBuzz + FriBidi internally; Pillow+raqm is the rasterizer for previews.
We never reverse Arabic strings by hand and never double-reshape.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FONTS_DIR = ROOT / "assets" / "fonts"
REGISTRY_PATH = Path(__file__).resolve().parent / "typex_registry.json"

# ---------------------------------------------------------------------------
# Typography Design Intelligence (Telegram 30048207): optical sizing, soft
# shadows instead of heavy outlines, fail-loud font resolution.
# ---------------------------------------------------------------------------
# Optical sizes as a fraction of frame height, per purpose (item 1).
# Measured against broadcast/streaming practice: subtitles ~3% of height,
# lower thirds ~2.6%, titles ~6-9%, counters ~9%.
OPTICAL_SIZE = {
    "subtitles": 0.032, "code": 0.026, "lower_third": 0.026,
    "title": 0.070, "section_heading": 0.048, "counter": 0.090,
    "keyword": 0.036, "callout": 0.030,
}
REF_HEIGHT = 1080  # preset "size" values are authored at this height
FONTS_ROOT = FONTS_DIR  # registry "file" paths are relative to this

# Fonts proven broken through the real libass burn path (user rule: keep
# quarantined until actual rendering succeeds). Changa was quarantined
# 2026-11-28 (google/fonts variable build = tofu via libass) and released
# the same day after the upstream etunni/Changa static TTFs rendered clean
# Arabic through the real burn path (frame-inspected).
QUARANTINED_FONTS: set[str] = set()  # changa released 2026-11-28 after the
# fontfix cmap patch + positioned emitter passed the textgate render check
# (OCR ara_best + per-word ink verification + order + clipping)

# Validation-engine rejections (textgate sweep over all 4 test sentences,
# 2026-11-28, /tmp/font_validation.json): these families can NEVER enter
# the production path. Quarantine covers both the registry family names
# and the base request names presets might use.
REJECTED_FONTS: dict[str, str] = {
    "IBM Plex Sans Arabic": "current original lacks 40 PF-B isolated forms; use validated Cairo until repaired and render-checked",
    "Aref Ruqaa": "GSUB missing rlig (required ligatures)",
    "Baloo Bhaijaan 2": "no lam-alef ligature glyph; PF-B isolated cmap unrepairable",
    "Lateef": "no lam-alef ligature glyph; PF-B isolated cmap unrepairable",
    "Lateef Medium": "no lam-alef ligature glyph; PF-B isolated cmap unrepairable",
    "Lateef SemiBold": "no lam-alef ligature glyph; PF-B isolated cmap unrepairable",
    "Lateef ExtraBold": "no lam-alef ligature glyph; PF-B isolated cmap unrepairable",
    "Mada": "no lam-alef ligature glyph; PF-B isolated cmap unrepairable",
    "Marhey": "no lam-alef ligature glyph; PF-B isolated cmap unrepairable",
    "Marhey Light": "no lam-alef ligature glyph; PF-B isolated cmap unrepairable",
    "Noto Nastaliq Urdu": "no lam-alef ligature glyph; PF-B isolated cmap unrepairable",
    "Readex Pro": "no lam-alef ligature glyph; PF-B isolated cmap unrepairable",
    "Reem Kufi": "no lam-alef ligature glyph; PF-B isolated cmap unrepairable",
}
QUARANTINED_FONTS |= REJECTED_FONTS.keys()


def optical_size(purpose: str, play_res: tuple[int, int],
                 scale: float = 1.0) -> int:
    """Font size in pixels for a purpose at a resolution (item 1)."""
    w, h = play_res
    frac = OPTICAL_SIZE.get(purpose, OPTICAL_SIZE["subtitles"])
    return max(24, int(round(h * frac * scale)))


class FontFallbackError(RuntimeError):
    """Raised when fontconfig cannot resolve a requested family - we never
    burn with a silent fallback (user rule, 30048207)."""


def _norm_family(name: str) -> str:
    return " ".join(name.lower().split())


def assert_font_resolves(family: str) -> str:
    """Return the font file fontconfig matched, or raise FontFallbackError."""
    import subprocess
    out = subprocess.run(["fc-match", "--format", "%{family}\n%{file}", family],
                         capture_output=True, text=True, timeout=15)
    lines = out.stdout.splitlines()
    # fc-match may answer "Family,Family Style": accept any listed alias
    matched_aliases = [_norm_family(a) for a in
                       (lines[0].split(",") if lines else [])]
    matched = lines[0].strip() if lines else ""
    if _norm_family(family) not in matched_aliases:
        raise FontFallbackError(
            f"requested {family!r} but fontconfig matched {matched!r} "
            f"({lines[1] if len(lines) > 1 else 'no file'})")
    return lines[1].strip()


def verify_fontselect(ffmpeg_stderr: str, expected: list[str]) -> None:
    """Parse libass fontselect lines from an ffmpeg burn log and require a
    real match for every expected family (item: font-resolution evidence)."""
    matched = set()
    for line in ffmpeg_stderr.splitlines():
        if "fontselect:" in line and "->" in line:
            rest = line.split("fontselect:", 1)[1]
            req = rest.split(",")[0].strip(" ()")
            target = rest.split("->", 1)[1]
            matched.add(_norm_family(req))
            # any silent DejaVu substitution is a hard failure (30048207)
            if "dejavu" in target.lower() and "dejavu" not in _norm_family(req):
                raise FontFallbackError(
                    f"libass fell back for {req!r}: {target.strip()[:100]}")
    missing = [f for f in expected if _norm_family(f) not in matched]
    if missing:
        raise FontFallbackError(
            f"libass never resolved {missing}; matched: {sorted(matched)}")


# Item 4: his initial pairing presets (Arabic + Latin partner)
PAIRINGS = [
    ("Cairo", "Space Grotesk"),
    ("Cairo", "Inter"),
    ("Alexandria", "Manrope"),
    ("Tajawal", "DM Sans"),
    ("Changa", "Anton"),
    ("Almarai", "Montserrat"),
    ("Alexandria", "Sora"),
    ("Playpen Sans Arabic", "Fredoka"),
    ("Cairo", "JetBrains Mono"),
]

MONO_FAMILIES = {"JetBrains Mono", "Fira Code", "IBM Plex Mono",
                 "Space Mono", "Ubuntu Mono"}


def load_registry() -> list[dict]:
    return json.loads(REGISTRY_PATH.read_text())


class FontLibrary:
    """Query layer over the real font files on disk."""

    def __init__(self, registry: list[dict] | None = None):
        self.entries = registry if registry is not None else load_registry()
        # family names in name table can carry weight suffixes
        # ("Poppins Black"); index by the requested base family too
        self.by_family: dict[str, list[dict]] = {}
        for e in self.entries:
            self.by_family.setdefault(e["family"], []).append(e)

    def families(self, arabic: bool | None = None) -> list[str]:
        out = []
        for fam, entries in self.by_family.items():
            if arabic is None or any(e["arabic_basic"] for e in entries) == arabic:
                out.append(fam)
        return sorted(out)

    def resolve(self, family: str, weight: int = 400) -> dict | None:
        """Best file for (family, weight): variable font with a wght axis
        covering the weight wins; otherwise nearest static weight class."""
        cands = self.by_family.get(family)
        if not cands:
            # base-name match for weight-suffixed families
            cands = [e for fam, es in self.by_family.items()
                     for e in es if fam.split(" ")[0] == family.split(" ")[0]
                     or fam.startswith(family)]
        if not cands:
            return None
        # never resolve a plain request to an Italic face when a roman exists
        roman = [e for e in cands if "italic" not in e["subfamily"].lower()]
        if roman:
            cands = roman
        for e in cands:
            axes = {a["tag"]: a for a in e["variable_axes"]}
            if "wght" in axes and axes["wght"]["min"] <= weight <= axes["wght"]["max"]:
                return e
        return min(cands, key=lambda e: abs(e["weight_class"] - weight))

    def pairing(self, index: int) -> tuple[str, str] | None:
        return PAIRINGS[index] if 0 <= index < len(PAIRINGS) else None

    def arabic_partner_for(self, latin: str) -> str | None:
        for ar, lat in PAIRINGS:
            if lat == latin:
                return ar
        return None


# ---------------------------------------------------------------------------
# Item 7: 30 typography presets across 13 categories.
# position: vertical anchor band; safe_area: margin fraction kept clear.
# animation names are TypeX effect ids (editmind/typex_effects.py).
# ---------------------------------------------------------------------------
def _p(cat, name, ar, en, weight, size, color, hi, anim, pos="bottom",
       outline=1.0, shadow=1.5, bg=None, line_height=1.25, easing="ease_out",
       safe=0.06):
    return {"category": cat, "name": name, "arabic_font": ar,
            "english_font": en, "weight": weight, "size": size,
            "line_height": line_height, "color": color, "highlight": hi,
            "background": bg, "outline": outline, "shadow": shadow,
            "position": pos, "animation": anim, "easing": easing,
            "safe_area": safe}


PRESETS = [
    # educational (3)
    _p("educational", "edu_clear", "Almarai", "Inter", 600, 40, "&H00FFFFFF",
       "&H0000D7FF", "keyword_highlight"),
    _p("educational", "edu_board", "Noto Naskh Arabic", "IBM Plex Mono", 500,
       38, "&H00FFFFFF", "&H0056FF56", "word_reveal", bg="&H80000000"),
    _p("educational", "edu_steps", "Tajawal", "Manrope", 700, 42,
       "&H00FFFFFF", "&H00FFB84D", "word_reveal"),
    # programming (3)
    _p("programming", "code_term", "Cairo", "JetBrains Mono",
       500, 36, "&H00E6EDF3", "&H00FF7B72", "code_highlight",
       bg="&HCC0D1117"),
    _p("programming", "code_talk", "Cairo", "Fira Code", 600, 38,
       "&H00FFFFFF", "&H00D2A8FF", "keyword_highlight"),
    _p("programming", "code_big", "Changa", "JetBrains Mono", 700, 46,
       "&H00FFFFFF", "&H0079C0FF", "pop"),
    # premium youtube (3)
    _p("premium_youtube", "yt_punch", "Changa", "Anton", 700, 52,
       "&H00FFFFFF", "&H0000CCFF", "pop", pos="lower_third"),
    _p("premium_youtube", "yt_smooth", "Alexandria", "Manrope", 600, 44,
       "&H00FFFFFF", "&H00FFE45E", "smooth_scale"),
    # minimal (2)
    _p("minimal", "min_thin", "Almarai", "Inter", 300, 36, "&H00F5F5F5",
       "&H00F5F5F5", "fade", outline=0.8, shadow=0.0),
    _p("minimal", "min_air", "Alexandria", "Outfit", 400, 38,
       "&H00FFFFFF", "&H00AAAAAA", "fade", outline=1.0, shadow=0.0),
    # cinematic (3)
    _p("cinematic", "cin_serif", "Amiri", "Playfair Display", 500, 44,
       "&H00F0E6D2", "&H00D4AF37", "fade", pos="lower_third", outline=1.2),
    _p("cinematic", "cin_wide", "Markazi Text", "Urbanist", 400, 42,
       "&H00EDEDED", "&H00C9A227", "mask_reveal"),
    _p("cinematic", "cin_title", "Rakkas", "Playfair Display", 700, 64,
       "&H00F5EFDF", "&H00D4AF37", "mask_reveal", pos="center"),
    # viral shorts (3)
    _p("viral_shorts", "vrl_blast", "Playpen Sans Arabic", "Fredoka", 700, 56,
       "&H00FFFFFF", "&H0000F0FF", "bounce", pos="center", outline=2.0, shadow=2.0),
    _p("viral_shorts", "vrl_pop", "Changa", "Bungee", 700, 54,
       "&H00FFFFFF", "&H00FF3DF2", "pop", pos="center", outline=1.8, shadow=2.0),
    _p("viral_shorts", "vrl_fast", "Lalezar", "Russo One", 400, 52,
       "&H00FFFFFF", "&H00FFE600", "kinetic", pos="center", outline=1.8, shadow=2.0),
    # documentary (2)
    _p("documentary", "doc_calm", "Noto Naskh Arabic", "Playfair Display",
       400, 40, "&H00E8E8E8", "&H00B8B8B8", "fade", outline=1.4),
    _p("documentary", "doc_lower", "Tajawal", "Roboto", 500, 38,
       "&H00FFFFFF", "&H00CCCCCC", "word_reveal", pos="lower_third"),
    # corporate (2)
    _p("corporate", "corp_clean", "Cairo", "Inter", 600, 40,
       "&H00FFFFFF", "&H003D7BFF", "word_reveal", bg="&H66000000"),
    _p("corporate", "corp_head", "Alexandria", "Montserrat", 700, 48,
       "&H00FFFFFF", "&H000055FF", "smooth_scale", pos="title"),
    # technology (2)
    _p("technology", "tech_grid", "Cairo", "Space Grotesk",
       600, 42, "&H00E6FFFA", "&H0000FFD1", "code_highlight"),
    _p("technology", "tech_mono", "Cairo", "JetBrains Mono", 500, 38,
       "&H00DDE6EE", "&H005EEAD4", "typewriter"),
    # kids (2)
    _p("kids", "kid_play", "Playpen Sans Arabic", "Fredoka", 600, 50,
       "&H00FFFFFF", "&H00FF9DE2", "bounce", outline=2.0, shadow=2.0),
    _p("kids", "kid_soft", "Playpen Sans Arabic", "Fredoka", 500, 48, "&H00FFFFFF",
       "&H00A0E9FF", "pop", outline=1.8, shadow=2.0),
    # gaming (2)
    _p("gaming", "game_hard", "Lalezar", "Russo One", 400, 52,
       "&H00FFFFFF", "&H0000FF9C", "kinetic", outline=1.8, shadow=2.0),
    _p("gaming", "game_neon", "Changa", "Michroma", 600, 46,
       "&H00FFFFFF", "&H0000E5FF", "glow", outline=1.5, shadow=2.0),
    # news (2)
    _p("news", "news_band", "Cairo", "Roboto", 700, 40, "&H00FFFFFF",
       "&H00FF3131", "word_reveal", pos="lower_third", bg="&HCC101010"),
    _p("news", "news_ticker", "Tajawal", "Barlow Condensed", 600, 36,
       "&H00FFFFFF", "&H00FFD02F", "mask_reveal", pos="bottom",
       bg="&HCC8A0000"),
    # data visualization (2)
    _p("data_visualization", "data_num", "Alexandria", "Space Grotesk", 700,
       56, "&H00FFFFFF", "&H007CFFB2", "number_counter", pos="center"),
    _p("data_visualization", "data_label", "Cairo",
       "IBM Plex Mono", 500, 34, "&H00E8EDF2", "&H008AB4FF", "fade"),
]
assert len(PRESETS) == 30


def select_preset(category: str, *, orientation: str = "16:9",
                  purpose: str = "subtitles") -> dict | None:
    """Item 3: deterministic selection - same context always yields the
    same preset (no random font switching, consistent identity)."""
    cands = [p for p in PRESETS if p["category"] == category
             and p["arabic_font"] not in QUARANTINED_FONTS
             and p["english_font"] not in QUARANTINED_FONTS]
    if not cands:
        return None
    if orientation == "9:16":
        # vertical: prefer presets already sized for shorts, else scale down
        for p in cands:
            if p["category"] == "viral_shorts":
                return p
        p = dict(cands[0])
        p["size"] = int(p["size"] * 0.9)
        return p
    return cands[0]


def preset_to_ass_style(p: dict, play_res: tuple[int, int],
                        min_size: int | None = None) -> str:
    """Render a TypeX preset as an ASS V4+ style line (libass does the
    shaping; Arabic font listed first, Latin fallback via fontconfig)."""
    w, h = play_res
    align = {"bottom": 2, "center": 5, "title": 8, "lower_third": 2,
             "top": 8}[p["position"]]
    margin_v = int(h * p["safe_area"]) + (60 if p["position"] in
                                          ("lower_third",) else 0)
    back = p["background"] or "&H64000000"
    bold = 1 if p["weight"] >= 700 else 0
    floor = optical_size("subtitles", play_res) if min_size is None else min_size
    size = max(floor, int(round(p["size"] * h / REF_HEIGHT)))
    return (f"Style: TypeX,{p['arabic_font']},{size},{p['color']},"
            f"&H000000FF,&H00000000,{back},{bold},0,0,0,100,100,0,0,1,"
            f"{p['outline']},{p['shadow']},{align},28,28,{margin_v},1")


_LATIN_RUN = re.compile(r"[A-Za-z][A-Za-z0-9_+()#./-]*(?: [A-Za-z0-9_+()#./-]+)*")


def pair_dialogue(text: str, latin_font: str) -> str:
    """Item 4: mixed-language dialogue - wrap Latin runs (technical terms)
    in an ASS \\fn override for the paired Latin font; Arabic keeps the
    style's font and libass shapes it. Never reverses Arabic."""
    return _LATIN_RUN.sub(lambda m: "{\\fn" + latin_font + "}" + m.group(0)
                          + "{\\fn}", text)


def auto_discover() -> list[str]:
    """Item 10: the Director discovers installed families from the files on
    disk - installing a new family + rebuilding the registry is enough."""
    return sorted({ttf.parent.name for ttf in FONTS_DIR.rglob("*.ttf")})
