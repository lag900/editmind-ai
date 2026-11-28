"""Six typography comparison clips (user spec 30168649): same real 10s
segment, same approved transcript, six real MP4s. Only the typography
changes. Rendered ONLY after the user approves the transcript; the render
verifies libass fontselect for every variant and fails loud on fallback.
"""
import json
import subprocess
import sys
from pathlib import Path

from editmind.captions import to_ass_typex
from editmind.typex import verify_fontselect

SEG = (8.0, 18.0)          # the 10s segment (source seconds)
SRC = "/tmp/hashmap_raw.mp4"

# His six pairings -> TypeX preset overrides (Changa-free; Changa is
# quarantined until it really renders through libass)
VARIANTS = [
    ("1_cairo_inter",      {"category": "educational", "preset": "edu_clear"}),
    ("2_plex_jetbrains",   {"category": "programming", "preset": "code_term"}),
    ("3_alexandria_manrope", {"category": "premium_youtube",
                              "preset": "yt_smooth"}),
    ("4_tajawal_dmsans",   {"category": "educational", "preset": "edu_steps"}),
    ("5_premium_minimal",  {"category": "minimal", "preset": "min_thin"}),
    ("6_dynamic_youtube",  {"category": "premium_youtube",
                            "preset": "yt_dynamic"}),
]

# yt_dynamic: the punchy YouTube look without quarantined Changa.
DYNAMIC_YOUTUBE = {
    "category": "premium_youtube", "name": "yt_dynamic",
    "arabic_font": "Alexandria", "english_font": "Anton", "weight": 700,
    "size": 52, "line_height": 1.2, "color": "&H00FFFFFF",
    "highlight": "&H0000CCFF", "background": None, "outline": 1.4,
    "shadow": 1.5, "position": "bottom", "animation": "pop",
    "easing": "ease_out", "safe_area": 0.07,
}


def render_variant(name: str, preset: dict, cues: list[dict],
                   out_dir: str = "/tmp/typo_compare") -> str:
    Path(out_dir).mkdir(exist_ok=True)
    ass = to_ass_typex(cues, (1920, 1080), preset=preset,
                       keywords=KEYWORDS)
    ass_path = f"{out_dir}/{name}.ass"
    Path(ass_path).write_text(ass)
    out = f"{out_dir}/{name}.mp4"
    esc = ass_path.replace("\\", "\\\\").replace(":", "\\:")
    proc = subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "info",
         "-ss", str(SEG[0]), "-to", str(SEG[1]), "-i", SRC,
         "-vf", f"subtitles='{esc}'", "-c:v", "libx264", "-preset",
         "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "96k", out],
        capture_output=True, text=True)
    Path(ass_path + ".fontselect.log").write_text(proc.stderr)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed for {name}: {proc.stderr[-400:]}")
    import re
    m = re.search(r"^Style: \w+,([^,]+),", ass, re.M)
    lat = sorted(set(re.findall(r"\{\\fn([^}]+)\}", ass)))
    verify_fontselect(proc.stderr, ([m.group(1)] if m else []) + lat)
    return out


KEYWORDS = ["DEF", "Define", "Function", "parameters", "return", "function"]

if __name__ == "__main__":
    cues_path = sys.argv[1]          # approved cues JSON (from his text)
    cues = json.load(open(cues_path))
    from editmind.typex import PRESETS
    PRESETS.append(DYNAMIC_YOUTUBE)  # available to this render process
    for name, sel in VARIANTS:
        preset = (DYNAMIC_YOUTUBE if sel["preset"] == "yt_dynamic"
                  else next(p for p in PRESETS if p["name"] == sel["preset"]))
        out = render_variant(name, preset, cues)
        print(name, "->", out)
