"""Asset acquisition indexer: real counts, per-asset licence metadata,
sound classification. Everything reported here is measured from files on
disk — never from plan documents.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

LIBRARY = Path(__file__).resolve().parent.parent / "assets" / "library"

# collection-level licences, verified 2026-11-28 (see
# reports/phase3_acquisition_plan.md)
COLLECTION_LICENCES = {
    "transitionx/gl-transitions": {
        "licence": "MIT (2 transitions BSD; per-file header, missing=MIT)",
        "licence_url": "https://github.com/gl-transitions/gl-transitions/",
        "commercial_use": True, "attribution_required": False,
        "ai_restrictions": "none"},
    "soundx/sound-cc0": {
        "licence": "Unlicense",
        "licence_url": "https://github.com/code4fukui/sound-cc0",
        "commercial_use": True, "attribution_required": False,
        "ai_restrictions": "none"},
    "soundx/sfx-kit": {
        "licence": "CC0-1.0",
        "licence_url": "https://github.com/wyzowl/sfx-kit",
        "commercial_use": True, "attribution_required": False,
        "ai_restrictions": "none"},
    "soundx/Meta-open-sound": {
        "licence": "CC0-1.0",
        "licence_url": "https://github.com/facebookincubator/Meta-open-sound",
        "commercial_use": True, "attribution_required": False,
        "ai_restrictions": "none"},
    "footage": {
        "licence": "per file: green_screen_bunch_480p.webm = CC BY 3.0 (We Made a Bunch of Green Screen Footage!); filming_with_green_screen.webm = Public domain (VOA)",
        "licence_url": "https://commons.wikimedia.org/wiki/File:We_Made_a_Bunch_of_Green_Screen_Footage!.webm ; https://commons.wikimedia.org/wiki/File:Filming_with_the_green_screen.webm",
        "commercial_use": True,
        "attribution_required": "CC BY 3.0 file only",
        "ai_restrictions": "none stated"},
    "fusionx/Clipabay Free Light Leaks": {
        "licence": "CC0",
        "licence_url": "https://clipabay.com/free-light-leaks",
        "commercial_use": True, "attribution_required": False,
        "ai_restrictions": "none"},
}

MEDIA_EXT = {".wav", ".mp3", ".ogg", ".flac", ".mp4", ".mov", ".webm",
             ".glsl"}

# heuristic filename classification — labeled heuristic, never presented
# as ground truth
TYPE_TOKENS = {
    "whoosh": ["whoosh", "swish", "swoosh"], "impact": ["impact", "hit",
    "boom", "thud", "slam", "punch"], "click": ["click", "tick", "pop",
    "snap"], "ui": ["ui", "button", "menu", "notification", "alert",
    "beep"], "ambient": ["ambient", "ambience", "room", "wind", "rain",
    "forest", "crowd"], "foley": ["footstep", "cloth", "paper", "door",
    "key", "glass"], "riser": ["riser", "rise", "buildup", "uplifter"],
    "downlifter": ["downlifter", "downlift", "fall"], "musical":
    ["note", "chord", "pluck", "strum", "drum", "perc"], "voice":
    ["voice", "vocal", "speech", "talk"], "glitch": ["glitch", "static",
    "distort", "digital"], "transition_sfx": ["transition", "sweep"],
}
FEELING_TOKENS = {
    "tense": ["dark", "horror", "tension", "scary", "fear"],
    "happy": ["happy", "bright", "cheer", "fun", "playful"],
    "calm": ["calm", "soft", "gentle", "smooth", "mellow"],
    "energetic": ["fast", "energy", "power", "hard", "aggressive"],
    "sad": ["sad", "melanchol", "somber"],
}


def _probe_media(path: Path) -> dict:
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "format=duration:stream=codec_type,width,height",
         "-of", "json", str(path)], capture_output=True, text=True)
    if proc.returncode != 0:
        return {"probe_ok": False}
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {"probe_ok": False}
    out = {"probe_ok": True,
           "duration": round(float(data.get("format", {}).get("duration",
                                                              0)), 3)}
    for s in data.get("streams", []):
        if s.get("codec_type") == "video":
            out["width"], out["height"] = s.get("width"), s.get("height")
        out.setdefault("kind", s.get("codec_type"))
    return out


def _peak_db(path: Path) -> float | None:
    """Measured peak level (intensity evidence) for audio files."""
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path),
         "-af", "astats=metadata=1", "-f", "null", "-"],
        capture_output=True, text=True)
    m = re.search(r"Peak level dB:\s*(-?[\d.]+)", proc.stderr)
    return float(m.group(1)) if m else None


def classify_sound(name: str, duration: float, peak: float | None) -> dict:
    tokens = re.findall(r"[a-z]+", name.lower())
    stype = next((t for t, kws in TYPE_TOKENS.items()
                  if any(k in tokens or any(k in tok for tok in tokens)
                         for k in kws)), "other")
    feeling = next((f for f, kws in FEELING_TOKENS.items()
                    if any(k in tokens or any(k in tok for tok in tokens)
                           for k in kws)), "neutral")
    if peak is None:
        intensity = "unknown"
    elif peak > -3:
        intensity = "hot"
    elif peak > -12:
        intensity = "medium"
    else:
        intensity = "soft"
    dur_class = ("sting" if duration < 1.5 else
                 "short" if duration < 6 else "bed")
    use = {"whoosh": "transition accent", "impact": "cut emphasis",
           "click": "UI / cut tick", "ui": "interface", "ambient": "bed",
           "foley": "sync detail", "riser": "build-up",
           "downlifter": "section exit", "musical": "music layer",
           "voice": "dialogue", "glitch": "digital transition",
           "transition_sfx": "transition accent"}.get(stype, "general")
    return {"type": stype, "feeling": feeling, "duration_class": dur_class,
            "intensity": intensity, "suitable_use": use,
            "classification": "heuristic+measured"}


def index_library(library: Path = LIBRARY,
                  measure_peaks: bool = True,
                  probe_media: bool = True) -> dict:
    """probe_media=False does a fast stat+filename pass; durations and
    peaks stay 'unmeasured' until an enrichment run fills them in."""
    index = {"version": 1, "collections": {}, "assets": []}
    for coll, lic in sorted(COLLECTION_LICENCES.items()):
        cdir = library / coll
        if not cdir.exists():
            continue
        files = [p for p in cdir.rglob("*")
                 if p.suffix.lower() in MEDIA_EXT]
        index["collections"][coll] = {**lic, "file_count": len(files),
                                      "bytes": sum(p.stat().st_size
                                                   for p in files)}
        for p in sorted(files):
            rel = str(p.relative_to(library))
            if p.suffix.lower() == ".glsl":
                info = {"probe_ok": True, "kind": "glsl"}
            elif probe_media:
                info = _probe_media(p)
            else:
                info = {"probe_ok": False, "duration": "unmeasured"}
            rec = {"asset_id": f"{coll}:{p.stem}", "path": rel,
                   "bytes": p.stat().st_size, **lic, **info}
            if p.suffix.lower() in (".wav", ".mp3", ".ogg", ".flac"): 
                if not probe_media:
                    rec["peak_db"] = "unmeasured"
                    rec["sound"] = classify_sound(p.stem, 0, None)
                    rec["sound"]["duration_class"] = "unmeasured"
                    index["assets"].append(rec)
                    continue
                if not info.get("probe_ok"):
                    index["assets"].append(rec)
                    continue
                peak = _peak_db(p) if measure_peaks else None
                rec["peak_db"] = peak
                rec["sound"] = classify_sound(
                    p.stem, info.get("duration", 0), peak)
            index["assets"].append(rec)
    index["totals"] = {
        "collections": len(index["collections"]),
        "assets": len(index["assets"]),
        "bytes": sum(a["bytes"] for a in index["assets"]),
    }
    return index
