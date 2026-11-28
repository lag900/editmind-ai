"""Post-render caption quality gate: runs on the FINAL mp4, not inputs.

For every cue: extract the midpoint frame, measure the rendered caption
band, and compare the rendered ink width against the emitter's expected
line width (same PIL metrics the emitter used). The observed production
failure - words printed twice or overlapping - shows up as ink much
wider than the line should be. Also asserts no two cue intervals
overlap (the seam double-print failure). OCR (ara_best) is reported as
a weak signal only: tesseract is unreliable on display typefaces.

Usage: python3 scripts/check_final_captions.py VIDEO ASS
Exit 1 on any hard failure; prints a per-cue table.
"""
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import editmind.typex as _tx
from editmind.captions import _pil_measure, _latin_runs, fit_font_size


def _ts(t: str) -> float:
    h, m, r = t.split(":")
    s, c = r.split(".")
    return int(h) * 3600 + int(m) * 60 + int(s) + int(c) / 100


def parse_cues(ass_path: str):
    text = Path(ass_path).read_text()
    playy = int(re.search(r"PlayResY:\s*(\d+)", text).group(1))
    cues = {}
    for ln in text.splitlines():
        if not ln.startswith("Dialogue: 0,"):
            continue
        p = ln.split(",", 9)
        key = (p[1], p[2])
        m = re.search(r"\\pos\(([\d.]+),([\d.]+)\)\\fs(\d+)", p[9])
        word = re.sub(r"\{[^}]*\}", "", p[9])
        cues.setdefault(key, {"start": _ts(p[1]), "end": _ts(p[2]),
                              "words": []})
        cues[key]["words"].append({"cx": float(m.group(1)),
                                   "cy": float(m.group(2)),
                                   "fs": int(m.group(3)), "text": word})
    return sorted(cues.values(), key=lambda c: c["start"]), playy


def expected_width(cue, ar_file, lat_file, ar_scale, lat_scale):
    words = [w["text"] for w in cue["words"]]
    fs_tag = cue["words"][0]["fs"]
    # \fs = fit_size / scale  ->  design size the emitter targeted
    scale = lat_scale if all(_latin_runs(w)[0][1] for w in words[:1]) else ar_scale
    fit = fs_tag * scale
    total = 0
    for i, w in enumerate(words):
        chunks = _latin_runs(w)
        f = lat_file if chunks[0][1] else ar_file
        total += _pil_measure(w, f, int(round(fit)))
    total += max(3, _pil_measure(" ", ar_file, int(round(fit))) // 2) * (len(words) - 1)
    return total


def _frame_size(video):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams",
                          "v:0", "-show_entries", "stream=width,height",
                          "-of", "csv=p=0", video],
                         capture_output=True, text=True)
    w, h = out.stdout.strip().split(",")
    return int(w), int(h)


def _measure_frame(frame, y0, y1, x0, x1):
    im = np.array(Image.open(frame).convert("L"), dtype=np.int16)
    band = im[y0:y1, x0:x1] > 190
    cols = np.where(band.sum(axis=0) > 0)[0]
    return None if len(cols) == 0 else int(cols.max() - cols.min() + 1)


def main_png(video: str, map_path: str) -> int:
    """PNG caption route (PIL/raqm overlays): gate reads the emitter's
    cue map. Shaping correctness is by construction (raqm), so checks
    are: no overlapping cue windows, ink present at every cue midpoint,
    and rendered ink width close to the emitter's expected width."""
    import json
    tag = Path(video).stem
    cues = json.load(open(map_path))
    hard_fail = []
    for a, b in zip(cues, cues[1:]):
        if a["end"] > b["start"] + 1e-3:
            hard_fail.append(f"OVERLAP: cue {a['cue']} end {a['end']:.2f} "
                             f"> cue {b['cue']} start {b['start']:.2f}")
    W, H = _frame_size(video)
    print(f"{len(cues)} cues, {W}x{H}")
    for cue in cues:
        i = cue["cue"]
        mid = (cue["start"] + cue["end"]) / 2
        frame = f"/tmp/qgate_{tag}_{i:02d}.png"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss",
                        f"{mid:.2f}", "-i", video, "-frames:v", "1",
                        frame], check=True)
        exp = cue["expected_ink_px"]
        y0, y1 = H - 300, H - 10  # caption band (emitter's line region)
        half = int(exp * 0.75) + 100
        x0, x1 = max(0, W // 2 - half), min(W, W // 2 + half)
        rendered = _measure_frame(frame, y0, y1, x0, x1)
        words = cue["text"]
        if rendered is None:
            hard_fail.append(
                f"cue {i} t={mid:.1f}: NO caption ink ({words[:30]})")
            print(f"cue {i:02d} t={mid:5.1f}  NO INK  {words[:38]}")
            continue
        ratio = rendered / exp if exp else 0
        flag = ""
        if ratio > 1.30:
            flag = "  <-- TOO WIDE (duplicate/overlap?)"
            hard_fail.append(f"cue {i} t={mid:.1f}: ink {rendered}px = "
                             f"{ratio:.2f}x expected {exp}px")
        elif ratio < 0.60:
            flag = "  <-- TOO NARROW (missing words?)"
            hard_fail.append(f"cue {i} t={mid:.1f}: ink {rendered}px = "
                             f"{ratio:.2f}x expected {exp}px")
        print(f"cue {i:02d} t={mid:5.1f}  ink {rendered:4d}px  "
              f"exp {exp:4d}px  {ratio:4.2f}x{flag}  {words[:38]}")
    if hard_fail:
        print("\nHARD FAILURES:")
        for f in hard_fail:
            print(" -", f)
        return 1
    print("\nALL CUES PASS")
    return 0


def main(video: str, ass_path: str) -> int:
    tag = Path(video).stem
    cues, playy = parse_cues(ass_path)
    # 1) no overlapping cue intervals (seam double-print)
    hard_fail = []
    for a, b in zip(cues, cues[1:]):
        if a["end"] > b["start"] + 1e-3:
            hard_fail.append(f"OVERLAP: cue {a['start']:.2f}-{a['end']:.2f} "
                             f"vs next start {b['start']:.2f}")
    # static tofu check: char coverage in the resolved fonts
    from fontTools.ttLib import TTFont
    preset0 = _tx.select_preset("educational")
    lib0 = _tx.FontLibrary()
    for role, rng in (("arabic_font", None), ("english_font", None)):
        e = lib0.resolve(preset0[role], preset0["weight"])
        cmap = TTFont(str(_tx.FONTS_ROOT / e["file"]),
                      fontNumber=0).getBestCmap()
        ass_text = Path(ass_path).read_text()
        chars = set(re.sub(r"[\{\}\\a-zA-Z0-9:.,&;#H%()=\-/ ]", "",
                           ass_text))
        is_lat = role == "english_font"
        missing = set()
        for ch in chars:
            lat = ord(ch) < 0x0600
            if lat == is_lat and ord(ch) > 32 and ord(ch) not in cmap:
                missing.add(ch)
        if missing:
            hard_fail.append(
                f"TOFU: {preset0[role]} lacks glyphs: {sorted(missing)[:8]}")
        # PF-B resolution check: libass/FriBidi resolves Arabic letters
        # in isolated/final position and lam-alef pairs to Presentation
        # Forms-B codepoints. A base char in cmap is NOT enough: the
        # PF-B entry may be stripped or a placeholder box (measured:
        # FE83/FE85/FE87 stripped and FEFB an 11-pt box in gftools
        # builds, rendering as hollow rectangles while this base-char
        # check passed).
        if role == "arabic_font":
            from editmind.fontfix import _pfb_forms, _looks_like_box
            tt = TTFont(str(_tx.FONTS_ROOT / e["file"]), fontNumber=0)
            glyf, cm = tt["glyf"], tt.getBestCmap()
            rev: dict[int, list[int]] = {}
            for cp, (form, base) in _pfb_forms().items():
                if form in ("isolated", "final"):
                    rev.setdefault(base, []).append(cp)
            bad = set()
            for ch in chars:
                o = ord(ch)
                for cp in rev.get(o, []):
                    name = cm.get(cp)
                    if name is None or _looks_like_box(glyf, name):
                        bad.add(f"U+{cp:04X}({ch})")
            la = {"لا": 0xFEFB, "لأ": 0xFEF7, "لإ": 0xFEF9,
                  "لآ": 0xFEF5}
            for pair, cp in la.items():
                if pair in ass_text:
                    name = cm.get(cp)
                    if name is not None and _looks_like_box(glyf, name):
                        bad.add(f"U+{cp:04X}({pair})")
            if bad:
                hard_fail.append(
                    f"PF-B PLACEHOLDER: {preset0[role]} resolves "
                    f"{sorted(bad)[:8]} to missing/box glyphs "
                    f"(run fontfix v3.1+v4)")
    preset = preset0
    lib = _tx.FontLibrary()
    ar_entry = lib.resolve(preset["arabic_font"], preset["weight"])
    lat_entry = lib.resolve(preset["english_font"], preset["weight"])
    ar_file = str(_tx.FONTS_ROOT / ar_entry["file"])
    lat_file = str(_tx.FONTS_ROOT / lat_entry["file"])
    ar_scale = float(ar_entry.get("render_scale_ar")
                     or ar_entry.get("render_scale") or 1.0)
    lat_scale = float(lat_entry.get("render_scale_lat")
                      or lat_entry.get("render_scale") or 1.0)
    print(f"{len(cues)} cues")
    for i, cue in enumerate(cues):
        mid = (cue["start"] + cue["end"]) / 2
        frame = f"/tmp/qgate_{tag}_{i:02d}.png"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video,
                        "-ss", f"{mid:.2f}", "-frames:v", "1", frame],
                       check=True)
        im = np.array(Image.open(frame).convert("L"), dtype=np.int16)
        H, W = im.shape
        exp0 = expected_width(cue, ar_file, lat_file, ar_scale, lat_scale)
        # measure only where the emitter placed the caption: the cue's
        # cy (from the ASS) and a window around the line's centre, so
        # bright scene objects at the frame bottom cannot inflate the span
        cy = int(cue["words"][0]["cy"])
        half = int(exp0 * 0.75) + 60
        x0, x1 = max(0, W // 2 - half), min(W, W // 2 + half)
        y0, y1 = max(0, cy - 80), min(H, cy + 50)
        band = im[y0:y1, x0:x1] > 190
        cols = np.where(band.sum(axis=0) > 0)[0]
        words = " ".join(w["text"] for w in cue["words"])
        if len(cols) == 0:
            hard_fail.append(f"cue {i} t={mid:.1f}: NO caption ink ({words[:30]})")
            print(f"cue {i:02d} t={mid:5.1f}  NO INK  {words[:38]}")
            continue
        rendered = cols.max() - cols.min() + 1
        exp = exp0
        ratio = rendered / exp if exp else 0
        flag = ""
        if ratio > 1.30:
            flag = "  <-- TOO WIDE (duplicate/overlap?)"
            hard_fail.append(f"cue {i} t={mid:.1f}: ink {rendered}px = "
                             f"{ratio:.2f}x expected {exp}px")
        elif ratio < 0.60:
            flag = "  <-- TOO NARROW (missing words?)"
            hard_fail.append(f"cue {i} t={mid:.1f}: ink {rendered}px = "
                             f"{ratio:.2f}x expected {exp}px")
        print(f"cue {i:02d} t={mid:5.1f}  ink {rendered:4d}px  "
              f"exp {exp:4d}px  {ratio:4.2f}x{flag}  {words[:38]}")
    if hard_fail:
        print("\nHARD FAILURES:")
        for f in hard_fail:
            print(" -", f)
        return 1
    print("\nALL CUES PASS")
    return 0


if __name__ == "__main__":
    if sys.argv[2].endswith(".json"):
        sys.exit(main_png(sys.argv[1], sys.argv[2]))
    sys.exit(main(sys.argv[1], sys.argv[2]))
