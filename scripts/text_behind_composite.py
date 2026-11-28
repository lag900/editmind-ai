#!/usr/bin/env python3
"""Text-behind-subject composite (Phase 7 top priority).

A term title rises out from BEHIND the speaker: the person is cut out
with a refined BGMv2 matte sequence and re-composited over the footage,
and the text layer slides up between footage and person, so the person
occludes it until it clears his silhouette. Classic pro-editor move.

Honesty contract:
  - matte stats (coverage, dropouts, bbox) go into the output manifest;
  - a composite frame must be eyeballed before the cut is called good.

Usage:
  text_behind_composite.py VIDEO MATTE_DIR MATTE_FPS T0 T1
      --term TERM [--gloss GLOSS] --emerge-start S --emerge-end E
      --hold-until H --out OUT.mp4 [--manifest M.json] [--sfx WAV]
"""
import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from editmind import gfx
from editmind.media import probe

ACCENT = (255, 196, 0)      # same warm accent as the term cards
WHITE = (245, 245, 242)
SHADOW = (0, 0, 0, 160)


def render_text_canvas(w: int, h: int, term: str, gloss: str,
                       bbox, margin=40) -> tuple[Image.Image, dict]:
    """Full-frame RGBA canvas with the text block at its FINAL position.

    Placement rule: with enough headroom the block rests above the head
    (classic title-behind-head, emerge = vertical rise). Talking-head
    framing usually lacks headroom, so the block then rests at the freer
    SIDE of the person and the emerge is a horizontal slide out from
    behind the torso. The person cutout occludes the text per frame, so
    partial overlap during the move is the wanted effect."""
    x0, y0, x1, y1 = bbox
    hp = max(1, y1 - y0)
    cx = (x0 + x1) / 2
    max_w = min(0.95 * (x1 - x0), 0.7 * w)
    size = int(h * 0.16)
    is_ar = any("\u0600" <= c <= "\u06ff" for c in term)
    fam = ("Cairo", 700) if is_ar else ("Inter", 700)
    dirn = "rtl" if is_ar else None
    from PIL import ImageFont
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)
    f_term = None
    while size > 24:
        f_term = ImageFont.truetype(gfx._font_file(*fam), size)
        if dr.textlength(term, font=f_term, direction=dirn) <= max_w:
            break
        size -= 4
    tw = dr.textlength(term, font=f_term, direction=dirn)
    th = f_term.size
    g_size = max(28, int(size * 0.42))
    f_gloss = ImageFont.truetype(gfx._font_file("Cairo", 700), g_size)
    block_h = th + (g_size + 18 if gloss else 0)
    if y0 >= block_h + 2 * margin:
        mode = "up"
        tx = min(max(margin, cx - tw / 2), w - tw - margin)
        ty = y0 - block_h + 0.10 * hp  # bottom tucked behind the hairline
    else:
        mode = "side"
        free_left = x0 - margin
        free_right = w - x1 - margin
        if free_left > free_right:
            tx = margin
        else:
            tx = w - margin - tw
        ty = min(max(margin, y0 + 0.05 * hp - block_h / 2),
                 h - block_h - margin)
    tx, ty = float(tx), float(ty)
    # soft drop shadow + dark outline for legibility over any background
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dl = ImageDraw.Draw(layer)
    dl.text((tx, ty), term, font=f_term, fill=(0, 0, 0, 200),
            direction=dirn)
    layer = layer.filter(ImageFilter.GaussianBlur(6))
    img = Image.alpha_composite(img, layer)
    dr = ImageDraw.Draw(img)
    for ox in (-2, 0, 2):
        for oy in (-2, 0, 2):
            dr.text((tx + ox, ty + oy), term, font=f_term,
                    fill=(20, 20, 20, 255), direction=dirn)
    dr.text((tx, ty), term, font=f_term, fill=WHITE, direction=dirn)
    if gloss:
        gw = dr.textlength(gloss, font=f_gloss, direction="rtl")
        gx = min(max(margin, tx + tw / 2 - gw / 2), w - gw - margin)
        dr.text((gx, ty + th + 18), gloss, font=f_gloss,
                fill=ACCENT, direction="rtl")
    geom = {"text_block": [round(tx, 1), round(ty, 1), round(tw, 1),
                           round(block_h, 1)],
            "font_px": size, "term": term, "gloss": gloss, "mode": mode}
    return img, geom


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("video"); ap.add_argument("matte_dir")
    ap.add_argument("matte_fps", type=float)
    ap.add_argument("t0", type=float); ap.add_argument("t1", type=float)
    ap.add_argument("--term", required=True)
    ap.add_argument("--gloss", default="")
    ap.add_argument("--emerge-start", type=float, required=True)
    ap.add_argument("--emerge-end", type=float, required=True)
    ap.add_argument("--hold-until", type=float, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--manifest", default="")
    ap.add_argument("--sfx", default="")
    a = ap.parse_args()

    stats = json.loads((Path(a.matte_dir) / "stats_refined.json").read_text())
    bbox = stats["person_bbox_median_xyxy"]
    info = probe(a.video)
    w, h = info.width, info.height

    canvas, geom = render_text_canvas(w, h, a.term, a.gloss, bbox)
    txt_png = Path(a.matte_dir) / "text_canvas.png"
    canvas.save(txt_png)

    # hidden offset: "up" mode hides the block below the head behind the
    # torso (dy>0); "side" mode hides it behind the torso horizontally
    x0, y0, x1, y1 = bbox
    cx = (x0 + x1) / 2
    if geom["mode"] == "up":
        torso_top = y0 + 0.30 * (y1 - y0)
        dy = max(0, torso_top - geom["text_block"][1] + 12)
        dx = 0.0
    else:
        dy = 0.0
        hidden_x = cx - geom["text_block"][2] / 2
        dx = hidden_x - geom["text_block"][0]

    te0, te1, thold = a.emerge_start, a.emerge_end, a.hold_until
    s_expr = "((t-%.3f)/%.3f)" % (te0, max(0.01, te1 - te0))

    def _anim(off):
        return ("if(lt(t,%(a).3f),OFF,if(gt(t,%(b).3f),0,"
                "OFF*(1-(S*S*(3-2*S)))))"
                % {"a": te0, "b": te1}).replace("OFF", f"{off:.1f}") \
                .replace("S", s_expr)

    x_expr = _anim(dx) if dx else "0"
    y_expr = _anim(dy) if dy else "0"

    # the text canvas is one static RGBA frame: loop a 1-frame rawvideo
    # (memcpy per looped frame) instead of decoding an 8MB PNG 1400 times;
    # and bound the output to the input duration, because overlay's
    # default repeatlast would otherwise extend the last frame forever
    # against the infinite canvas loop.
    dur = probe(a.video).duration
    matte_glob = str(Path(a.matte_dir) / "matte_%04d.png")
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-i", a.video,
           "-loop", "1", "-framerate", "30", "-i", str(txt_png),
           "-framerate", f"{a.matte_fps:g}", "-start_number", "1",
           "-i", matte_glob]
    fc = [
        f"[2:v]format=yuv420p,setpts=PTS+{a.t0:.3f}/TB[mat]",
        "[0:v]split[b1][b2]",
        "[b2]format=yuv420p[b2f]",
        "[b2f][mat]alphamerge[person]",
        f"[1:v]format=rgba,fade=t=out:st={thold-0.4:.3f}:d=0.4:alpha=1[txt]",
        f"[b1][txt]overlay=x='{x_expr}':y='{y_expr}':enable='between(t,{te0:.3f},{thold:.3f})'[v1]",
        f"[v1][person]overlay=0:0:enable='between(t,{te0-0.2:.3f},{thold:.3f})'[vout]",
    ]
    maps = ["-map", "[vout]"]
    if a.sfx:
        cmd += ["-i", a.sfx]
        delay_ms = int(max(0.0, te0 - 0.12) * 1000)  # transient just before motion
        fc.append(f"[3:a]adelay={delay_ms}|{delay_ms},volume=0.5[sfx]")
        fc.append("[0:a][sfx]amix=inputs=2:duration=first:normalize=0[aout]")
        maps += ["-map", "[aout]"]
    else:
        maps += ["-map", "0:a?"]
    cmd += ["-filter_complex", ";".join(fc)] + maps + [
        "-t", f"{dur + 0.05:.3f}",
        "-c:v", "libx264", "-crf", "18", "-preset", "veryfast",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", a.out]
    subprocess.run(cmd, check=True)

    entry = {
        "effect": "text_behind_subject",
        "term": a.term, "gloss": a.gloss,
        "window": [a.t0, a.t1], "emerge": [te0, te1], "hold_until": thold,
        "matte_fps": a.matte_fps, "hidden_offset_px": [dx, dy],
        "text_geometry": geom, "matte_stats": stats,
        "matte_source": "BGMv2 (MIT, local weights) + refine + halo cut",
        "sfx": a.sfx or None,
    }
    if a.manifest:
        mp = Path(a.manifest)
        m = json.loads(mp.read_text()) if mp.exists() else {}
        m.setdefault("text_behind", []).append(entry)
        mp.write_text(json.dumps(m, ensure_ascii=False, indent=1))
    print(json.dumps({"out": a.out, "dx": dx, "dy": dy, "bbox": bbox,
                      "coverage_min": stats["coverage_min"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
