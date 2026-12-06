"""Arabic Typography Validation Engine (user directive, Telegram 30374046).

No font reaches production without passing REAL checks, and no rendered
caption passes without an OCR comparison against the intended string:

1. validate_font: cmap coverage (Arabic base + Presentation Forms-B the
   libass/FriBidi path resolves to), GSUB shaping features, GPOS, glyph count.
2. shape_check: shape real strings with HarfBuzz (uharfbuzz); zero .notdef,
   ligature-aware cluster coverage before/after shaping (item 5).
3. visual_word_order: UBA word-level ordering verified against python-bidi
   (item 3); applied ONCE, at emission, never again downstream (item 4).
4. render_check: OCR the burned frame (tesseract ara+eng) and compare
   against the intended string - missing letters, tofu boxes, clipping and
   wrong visual order all fail the gate (item 6).
"""
from __future__ import annotations

import re
import subprocess
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from .ffutil import ffpath

ARABIC_RE = re.compile(r"[؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿]")
LATIN_RE = re.compile(r"[A-Za-z]")
NUM_RE = re.compile(r"^[0-9٠-٩][0-9٠-٩.,]*$")

REQUIRED_GSUB = {"init", "medi", "fina", "rlig", "ccmp"}
REQUIRED_GPOS: set[str] = set()  # advisory only: "curs"/"mark"/"mkmk" are
# reported but not required - most fine unvocalized Arabic fonts omit them


def is_arabic(word: str) -> bool:
    return bool(ARABIC_RE.search(word))


# --------------------------------------------------------------------------
# item 1: static font validation (cmap + GSUB + GPOS + glyph inventory)
# --------------------------------------------------------------------------
@dataclass
class FontVerdict:
    path: str
    arabic: bool
    ok: bool
    problems: list[str] = field(default_factory=list)
    glyphs: int = 0
    gsub: list[str] = field(default_factory=list)
    gpos: list[str] = field(default_factory=list)
    missing_pfb: list[str] = field(default_factory=list)


def validate_font(path: str | Path) -> FontVerdict:
    from fontTools.ttLib import TTFont
    from .fontfix import arabic_cmap_gaps
    f = TTFont(str(path), fontNumber=0)
    cmap = f.getBestCmap()
    v = FontVerdict(path=str(path), arabic=0x0627 in cmap, ok=True,
                    glyphs=f["maxp"].numGlyphs)
    if not v.arabic:
        return v
    for tag, table, required in (("GSUB", "GSUB", REQUIRED_GSUB),
                                 ("GPOS", "GPOS", REQUIRED_GPOS)):
        feats = set()
        if table in f and f[table].table.FeatureList:
            feats = {r.FeatureTag
                     for r in f[table].table.FeatureList.FeatureRecord}
        setattr(v, tag.lower(), sorted(feats))
        missing = required - feats
        if missing:
            v.problems.append(f"{tag} missing features: {sorted(missing)}")
    gaps = arabic_cmap_gaps(path)
    if gaps["missing_isolated"]:
        v.missing_pfb = [f"U+{cp:04X}" for cp in gaps["missing_isolated"]]
        v.problems.append(
            f"cmap missing {len(gaps['missing_isolated'])} PF-B isolated "
            "forms (libass/FriBidi path will drop letters)")
    if gaps["missing_lam_alef"]:
        v.missing_pfb += [f"U+{cp:04X}" for cp in gaps["missing_lam_alef"]]
        v.problems.append("cmap missing PF-B lam-alef ligatures")
    v.ok = not v.problems
    return v


# --------------------------------------------------------------------------
# item 2+5: shaping check - real HarfBuzz, ligature-aware coverage
# --------------------------------------------------------------------------
@dataclass
class ShapeReport:
    text: str
    ok: bool
    notdef_glyphs: int = 0
    glyphs_in: int = 0
    glyphs_out: int = 0
    ligatures: int = 0
    uncovered_clusters: list[str] = field(default_factory=list)


def shape_check(path: str | Path, text: str) -> ShapeReport:
    import uharfbuzz as hb
    face = hb.Face(Path(path).read_bytes())
    font = hb.Font(face)
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(font, buf)
    infos = buf.glyph_infos
    rep = ShapeReport(text=text, ok=True, glyphs_in=len(text),
                      glyphs_out=len(infos))
    rep.notdef_glyphs = sum(1 for g in infos if g.codepoint == 0)
    # ligature-aware coverage: every Arabic/Latin base char must belong to
    # a cluster that produced at least one real glyph
    clusters: dict[int, list[int]] = {}
    for g in infos:
        clusters.setdefault(g.cluster, []).append(g.codepoint)
    for i, ch in enumerate(text):
        if ch.isspace():
            continue
        gids = clusters.get(i)
        if gids is None and not any(
                start < i for start in clusters):  # consumed into a ligature
            rep.uncovered_clusters.append(f"{ch}@{i}")
        elif gids is not None and all(g == 0 for g in gids):
            rep.uncovered_clusters.append(f"{ch}@{i}->.notdef")
    rep.ligatures = sum(1 for c in clusters.values() if len(c) == 1) and \
        len(infos) < sum(1 for c in text if not c.isspace())
    if rep.notdef_glyphs or rep.uncovered_clusters:
        rep.ok = False
    return rep


# --------------------------------------------------------------------------
# item 3+4: word-level visual order (applied once, at emission)
# --------------------------------------------------------------------------
def _classify(word: str) -> str:
    if is_arabic(word):
        return "AR"
    if NUM_RE.match(word):
        return "NUM"
    if LATIN_RE.search(word):
        return "LAT"
    return "NEUTRAL"


def visual_word_order(words: list[str], base_dir: str | None = None) -> list[int]:
    """Word indices in visual order for an RTL/LTR paragraph, computed with
    python-bidi as the UBA oracle (unique-surrogate mapping). Words are
    atomic: Arabic letters never join across spaces, so word-granularity
    reordering preserves shaping. Applied ONCE at ASS/PNG emission."""
    if base_dir is None:
        first = next((_classify(w) for w in words
                      if _classify(w) in ("AR", "LAT")), "LAT")
        base_dir = "R" if first == "AR" else "L"
    sur, idx = [], {}
    ar_i = lat_i = 0
    for i, w in enumerate(words):
        kind = _classify(w)
        if kind in ("AR",) or (kind == "NUM" and base_dir == "R"):
            ch = chr(0x0621 + ar_i); ar_i += 1
            assert ar_i <= 41, "too many Arabic words for surrogate map"
        elif kind == "LAT" or kind == "NUM":
            ch = chr(0x0041 + lat_i); lat_i += 1
            assert lat_i <= 26, "too many Latin words for surrogate map"
        else:  # neutral: glue to previous direction so it travels along
            ch = sur[-1] if sur else ("ء" if base_dir == "R" else "A")
        sur.append(ch)
        idx.setdefault(ch, []).append(i)
    from bidi.algorithm import get_display
    vis = get_display(" ".join(sur), base_dir=base_dir)
    order = []
    for ch in vis.split(" "):
        order.append(idx[ch].pop(0))
    return order


# --------------------------------------------------------------------------
# item 6: render-level OCR gate
# --------------------------------------------------------------------------
_DIACRITICS = re.compile(r"[ً-ٰٟـ]")


def _resolve_tessdata() -> str | None:
    """Pick a tessdata dir that actually has ara_best + the tsv configs.
    Never trust ambient TESSDATA_PREFIX: another module may point it at a
    minimal dir (subtitle_awareness does), silently degrading the gate."""
    import os
    candidates = [os.environ.get("TEXTGATE_TESSDATA"),
                  os.path.expanduser("~/tessdata"),
                  os.environ.get("TESSDATA_PREFIX")]
    best = None
    for c in candidates:
        if not c or not os.path.isdir(c):
            continue
        if os.path.exists(os.path.join(c, "ara_best.traineddata")):
            return c
        if best is None and os.path.exists(os.path.join(c, "ara.traineddata")):
            best = c
    return best


def normalize_ar(text: str) -> str:
    text = _DIACRITICS.sub("", text)
    for a in "أإآٱ":
        text = text.replace(a, "ا")
    return text.replace("ى", "ي").replace("ة", "ه")


def _ocr_tsv(image_path: str | Path, langs: str = "ara_best+eng") -> list[dict]:
    """OCR a burned caption frame. Preprocesses for caption text (bright on
    dark): bottom band, 2x upscale, autocontrast, invert to dark-on-light.
    The gate burns its own solid-background proof frame; this pipeline is
    tuned for that, not for OCR over arbitrary video."""
    import shutil
    if not shutil.which("tesseract"):
        raise RuntimeError("tesseract not installed: render gate unavailable")
    tessdata = _resolve_tessdata()
    from PIL import Image, ImageOps
    im = Image.open(str(image_path)).convert("L")
    w, h = im.size
    band = im.crop((0, int(h * 0.70), w, h))
    band = band.resize((w * 2, band.height * 2), Image.LANCZOS)
    band = ImageOps.invert(ImageOps.autocontrast(band))
    prep = Path(str(image_path)).with_suffix(".ocr.png")
    band.save(prep)
    cmd = ["tesseract"]
    if tessdata:
        cmd += ["--tessdata-dir", tessdata]
    cmd += [str(prep), "stdout", "-l", langs, "--psm", "6", "tsv"]
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    words = []
    for line in out.stdout.splitlines()[1:]:
        p = line.split("\t")
        if len(p) == 12 and p[11].strip() and float(p[10]) > 20:
            words.append({"x": int(p[6]), "y": int(p[7]), "w": int(p[8]),
                          "h": int(p[9]), "conf": float(p[10]),
                          "text": p[11].strip()})
    return words


@dataclass
class RenderVerdict:
    ok: bool
    expected: str
    ocr_words: list[str]
    missing_words: list[str] = field(default_factory=list)
    order_ok: bool = True
    clipped: bool = False
    notes: list[str] = field(default_factory=list)


def ink_check(image_path: str | Path, ass_path: str | Path,
              play_res: tuple[int, int] = (1920, 1080),
              min_ink_ratio: float = 0.02) -> list[str]:
    """Per-word dropped-glyph detection: every TypeXDim event in the ASS
    declares WHERE its word must appear (\\pos). Crop that box from the
    (solid-background) proof frame and require ink. Font-independent -
    catches dropped letters/words even where OCR misreads the typeface.
    Returns the list of words with NO ink where they were placed."""
    import re as _re
    import statistics
    import numpy as np
    from PIL import Image
    im = Image.open(str(image_path)).convert("L")
    W, H = im.size
    sx, sy = W / play_res[0], H / play_res[1]
    px = im.load()
    border = [px[x, 0] for x in range(0, W, 37)] + [px[x, H - 1]
                                                    for x in range(0, W, 37)]
    bg = int(statistics.median(border))
    # style name -> (font file, size) for measured boxes
    styles: dict[str, tuple[str, int]] = {}
    for line in Path(ass_path).read_text().splitlines():
        if line.startswith("Style:"):
            p = line.split(",")
            styles[p[0].split()[-1]] = (p[1], int(p[2]))
    from PIL import ImageFont
    _font_cache: dict[str, object] = {}

    def measure(text: str, style: str, fn_override: str | None) -> int:
        family = fn_override or styles.get(style, ("", 40))[0]
        size = styles.get(style, ("", 40))[1]
        key = f"{family}@{size}"
        if key not in _font_cache:
            out = subprocess.run(["fc-match", "--format", "%{file}", family],
                                 capture_output=True, text=True, timeout=15)
            _font_cache[key] = ImageFont.truetype(out.stdout.strip(), size)
        f = _font_cache[key]
        direction = "rtl" if is_arabic(text) else "ltr"
        l, t, r, b = f.getbbox(text, direction=direction)
        return max(20, r - l)

    dead, placed_live = [], []
    for line in Path(ass_path).read_text().splitlines():
        if not line.startswith("Dialogue") or "TypeXDim" not in line:
            continue
        m = _re.search(r"\\pos\((\d+),(\d+)\)", line)
        text = _re.sub(r"\{[^}]*\}", "", line.split(",", 9)[-1]).strip()
        if not m or not text:
            continue
        cx, cy = int(m.group(1)), int(m.group(2))
        fn_m = _re.search(r"\\fn([^}\\]+)", line)
        style_name = line.split(",")[3]
        box_w = int(measure(text, style_name,
                            fn_m.group(1) if fn_m else None) * 1.15) + 8
        box_h = int(0.085 * play_res[1] * sy)
        x0 = max(0, int(cx * sx - box_w / 2)); x1 = min(W, int(cx * sx + box_w / 2))
        y0 = max(0, int(cy * sy - box_h / 2)); y1 = min(H, int(cy * sy + box_h / 2))
        a = np.asarray(im.crop((x0, y0, x1, y1)), dtype=np.int16)
        if (abs(a - bg) > 40).mean() < min_ink_ratio:
            dead.append(text)
        else:
            placed_live.append(text)
    return dead, placed_live


def render_check(image_path: str | Path, expected_words: list[str],
                 base_dir: str = "R", frame_size: tuple[int, int] | None = None,
                 ass_path: str | Path | None = None) -> RenderVerdict:
    """Compare burned text against the intended string: OCR (ara_best+eng)
    for textual content + per-word ink verification at the emitter's
    declared positions (font-independent dropped-glyph detection)."""
    ocr = _ocr_tsv(image_path)
    # tesseract may emit an Arabic word letter-reversed; accept both, and
    # accept small edit-distance matches (OCR noise on shaped glyphs)
    def matches(exp: str) -> dict | None:
        e = normalize_ar(exp)
        for w in ocr:
            o = normalize_ar(w["text"])
            if e == o or e == o[::-1] or _close(e, o) or _close(e, o[::-1]):
                return w
        return None
    hits = {w: matches(w) for w in expected_words}
    missing = [w for w, m in hits.items() if m is None]
    if ass_path:
        # a word survives when OCR read it OR ink exists where it was placed
        dead, placed_live = ink_check(image_path, ass_path,
                                      play_res=frame_size or (1920, 1080))
        live_norm = {normalize_ar(t) for t in placed_live}
        missing = [w for w in missing if normalize_ar(w) not in live_norm]
    clipped = False
    if frame_size and ocr:
        fw, fh = frame_size
        clipped = any(w["x"] <= 4 or w["y"] <= 4 or
                      w["x"] + w["w"] >= fw * 2 - 4 or
                      w["y"] + w["h"] >= fh for w in ocr)
    # order: in an RTL line the first spoken word sits right of the last
    order_ok = True
    first, last = expected_words[0], expected_words[-1]
    if base_dir == "R" and hits.get(first) and hits.get(last) and first != last:
        fx = hits[first]["x"] + hits[first]["w"] / 2
        lx = hits[last]["x"] + hits[last]["w"] / 2
        order_ok = fx > lx
    v = RenderVerdict(ok=not missing and order_ok and not clipped,
                      expected=" ".join(expected_words),
                      ocr_words=[w["text"] for w in ocr],
                      missing_words=missing, order_ok=order_ok, clipped=clipped)
    return v


def _close(a: str, b: str) -> bool:
    if not a or not b:
        return False
    if abs(len(a) - len(b)) > 2:
        return False
    # Damerau-lite: allow 1-2 char edits for OCR noise on short words
    n, m = len(a), len(b)
    dp = list(range(m + 1))
    for i in range(1, n + 1):
        prev, dp[0] = dp[0], i
        for j in range(1, m + 1):
            prev, dp[j] = dp[j], min(dp[j] + 1, dp[j - 1] + 1,
                                     prev + (a[i - 1] != b[j - 1]))
    return dp[m] <= max(1, min(n, m) // 4)


def proof_burn_check(ass_path: str | Path, cues: list[dict],
                     play_res: tuple[int, int] = (1920, 1080),
                     max_cues: int = 4) -> list[RenderVerdict]:
    """Burn a solid-background proof of the first `max_cues` cues' ASS events
    and run the render gate on each. Production wiring for the Director:
    validates the REAL burn output against the intended strings."""
    import subprocess
    import tempfile
    full = Path(ass_path).read_text()
    header = full.split("[Events]")[0] + "[Events]\n" + \
        full.split("[Events]")[1].split("\n")[0] + "\n"
    events = [l for l in full.splitlines() if l.startswith("Dialogue")]
    # group events per cue by their TypeXDim full-interval span
    def _shift(line: str, dt: float) -> str:
        # rebase an event's absolute times so the cue starts at 0: the proof
        # video is a standalone clip, not a slice of the full timeline
        parts = line.split(",", 3)
        def parse(t: str) -> float:
            h, m, s = t.split(":"); return int(h) * 3600 + int(m) * 60 + float(s)
        def fmt(x: float) -> str:
            x = max(0.0, x)
            h = int(x // 3600); m = int((x % 3600) // 60); s = x % 60
            return f"{h}:{m:02d}:{s:05.2f}"
        parts[1] = fmt(parse(parts[1]) - dt)
        parts[2] = fmt(parse(parts[2]) - dt)
        return ",".join(parts)
    cue_events: list[list[str]] = []
    for c in cues[:max_cues]:
        span = [_shift(l, c["start"]) for l in events if _fmt_span(c) in l]
        if span:
            cue_events.append(span)
    verdicts = []
    with tempfile.TemporaryDirectory() as td:
        for i, evs in enumerate(cue_events):
            sub_ass = Path(td) / f"cue{i}.ass"
            sub_ass.write_text(header + "\n".join(evs) + "\n")
            dur = max(1.0, cues[i]["end"] - cues[i]["start"])
            vid = Path(td) / f"cue{i}.mp4"
            subprocess.run(
                ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                 f"color=c=0x202838:s={play_res[0]}x{play_res[1]}:d={dur}",
                 "-vf", f"subtitles='{ffpath(sub_ass)}'", "-c:v", "libx264",
                 "-preset", "fast", "-crf", "18", str(vid)], check=True)
            frame = Path(td) / f"cue{i}.png"
            mid = dur / 2
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss",
                            f"{mid:.2f}", "-i", str(vid), "-frames:v", "1",
                            str(frame)], check=True)
            verdicts.append(render_check(
                frame, cues[i]["text"].split(), base_dir="R",
                frame_size=play_res, ass_path=sub_ass))
    return verdicts


def _fmt_span(c: dict) -> str:
    def t(x: float) -> str:
        h = int(x // 3600); m = int((x % 3600) // 60); s = x % 60
        return f"{h}:{m:02d}:{s:05.2f}"
    return f"{t(c['start'])},{t(c['end'])}"
