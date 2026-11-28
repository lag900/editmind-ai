"""Subtitle Awareness (user steering 29952477): detect burned-in subtitles
and text overlays via local OCR, text-region tracking and temporal
analysis, then decide how our captions should coexist.

Engine: Tesseract 4.x (Apache-2.0, verified) via CLI - already installed.
Arabic: ara.traineddata (2,494,806 bytes, Apache-2.0, tessdata repo)
downloaded under the approved 2GB model budget; registered in the Model
Manager as 'tesseract_ara' and served from assets/library/weights/tessdata
via TESSDATA_PREFIX.

Policy (his words, kept):
- existing accurate + suitable subtitles -> PRESERVE: skip our captions or
  place ours elsewhere
- otherwise -> safe alternative placement (never blur/crop content)
- never automatically blur or crop important visual content
"""

from __future__ import annotations

import re
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .chromax_hybrid import decode_frames

import os

# repo-local tessdata (ara.traineddata, Apache-2.0, Model Manager
# 'tesseract_ara'); falls back to the system tessdata when absent
_TESSDATA = (Path(__file__).resolve().parent.parent
             / "assets" / "library" / "weights" / "tessdata")
if _TESSDATA.exists():
    # override unconditionally: our copy has eng+osd+ara; the system dir lacks ara
    os.environ["TESSDATA_PREFIX"] = str(_TESSDATA)


def tesseract_available() -> bool:
    try:
        proc = subprocess.run(["tesseract", "--version"], capture_output=True,
                              text=True, timeout=10)
        return proc.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def available_languages() -> list[str]:
    proc = subprocess.run(["tesseract", "--list-langs"], capture_output=True,
                          text=True, timeout=10)
    return [ln.strip() for ln in proc.stdout.splitlines()[1:] if ln.strip()]


@dataclass
class TextRegion:
    text: str
    bbox: tuple[int, int, int, int]   # x, y, w, h in scaled-frame pixels
    confidence: float
    frame_index: int


def _ocr_frame(frame: np.ndarray, frame_index: int, lang: str = "eng",
               min_conf: float = 60.0) -> list[TextRegion]:
    """OCR one frame (tsv output for boxes + confidence), merging word
    boxes into LINE boxes (same tesseract block/par/line). Line boxes are
    spatially stable across frames, so IoU tracking sees the caption zone,
    not individual changing words."""
    from PIL import Image
    img = Image.fromarray((np.clip(frame, 0, 1) * 255).astype(np.uint8))
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        img.save(tmp.name)
        out = subprocess.run(
            ["tesseract", tmp.name, "stdout", "-l", lang, "--psm", "11",
             "tsv"], capture_output=True, text=True, timeout=60)
    Path(tmp.name).unlink(missing_ok=True)
    rows = out.stdout.splitlines()
    if not rows:
        return []
    lines: dict[tuple, dict] = {}
    for row in rows[1:]:
        cols = row.split("\t")
        if len(cols) != 12:
            continue
        try:
            conf = float(cols[10])
        except ValueError:
            continue
        text = cols[11].strip()
        if conf < min_conf or len(text) < 2:
            continue
        key = (cols[2], cols[3], cols[4])           # block, par, line
        x, y, w, h = (int(cols[6]), int(cols[7]), int(cols[8]), int(cols[9]))
        e = lines.setdefault(key, {"x0": x, "y0": y, "x1": x + w,
                                   "y1": y + h, "words": [], "conf": []})
        e["x0"], e["y0"] = min(e["x0"], x), min(e["y0"], y)
        e["x1"], e["y1"] = max(e["x1"], x + w), max(e["y1"], y + h)
        e["words"].append(text)
        e["conf"].append(conf)
    regions = []
    for e in lines.values():
        line_text = " ".join(e["words"])
        if len(line_text) < 3:
            continue
        regions.append(TextRegion(
            text=line_text,
            bbox=(e["x0"], e["y0"], e["x1"] - e["x0"], e["y1"] - e["y0"]),
            confidence=float(np.mean(e["conf"])),
            frame_index=frame_index))
    return regions


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w ]", " ", text.lower())).strip()


@dataclass
class SubtitleTrack:
    """A temporally tracked text region: same place, stable/changing text."""
    bbox: tuple[int, int, int, int]
    texts: list[str] = field(default_factory=list)
    frames: list[int] = field(default_factory=list)

    @property
    def hits(self) -> int:
        return len(self.frames)


def _iou(a: tuple, b: tuple) -> float:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    ix = max(0, min(ax + aw, bx + bw) - max(ax, bx))
    iy = max(0, min(ay + ah, by + bh) - max(ay, by))
    inter = ix * iy
    union = aw * ah + bw * bh - inter
    return inter / union if union else 0.0


def detect_text_overlays(video: str, samples: int = 6, lang: str | None = None,
                         min_track_hits: int = 2) -> dict:
    """Sample frames across the video, OCR each, track regions over time.

    Returns tracked text regions with their vertical placement (as a
    fraction of frame height) and sample text. A track in the lower band
    with changing-but-present text across samples = burned-in subtitles.
    """
    from .media import probe
    if lang is None:
        langs = available_languages()
        lang = "eng+ara" if "ara" in langs else "eng"
    info = probe(video)
    dur = info.duration or 0
    tracks: list[SubtitleTrack] = []
    frame_h = frame_w = None
    for i in range(samples):
        t = dur * (i + 0.5) / samples
        for frame in decode_frames(video, start=t, duration=0.15,
                                   max_frames=1, scale=1.0):
            frame_h, frame_w = frame.shape[:2]
            for region in _ocr_frame(frame, i, lang=lang):
                for tr in tracks:
                    if _iou(tr.bbox, region.bbox) > 0.3:
                        tr.texts.append(region.text)
                        tr.frames.append(i)
                        break
                else:
                    tracks.append(SubtitleTrack(bbox=region.bbox,
                                                texts=[region.text],
                                                frames=[i]))
    out = []
    for tr in tracks:
        if tr.hits < min_track_hits:
            continue
        x, y, w, h = tr.bbox
        out.append({
            "bbox_frac": [round(x / frame_w, 3), round(y / frame_h, 3),
                          round(w / frame_w, 3), round(h / frame_h, 3)],
            "band": ("lower" if y / frame_h > 0.66 else
                     "upper" if y / frame_h + h / frame_h < 0.33 else
                     "middle"),
            "hits": tr.hits,
            "sample_text": max(tr.texts, key=len)[:120],
            "text_changes": len({_norm(t) for t in tr.texts}) > 1,
        })
    return {"video": video, "tracks": out,
            "embedded_subtitles": any(
                t["band"] == "lower" and t["text_changes"] for t in out),
            "ocr": f"tesseract/{lang}"}


def transcript_agreement(overlay_text: str, our_cues: list[dict]) -> float:
    """Word-overlap ratio between the OCR'd overlay text and our own
    transcript: high = existing subtitles match the speech (preserve
    candidate); low = they don't (or OCR failed)."""
    ours = set()
    for c in our_cues:
        ours.update(_norm(c["text"]).split())
    theirs = set(_norm(overlay_text).split())
    if not ours or not theirs:
        return 0.0
    return len(ours & theirs) / len(theirs)


def decide_caption_strategy(awareness: dict, our_cues: list[dict],
                            agree_threshold: float = 0.5) -> dict:
    """The coexistence decision, with the reason recorded.

    preserve: embedded subtitles present AND agree with our transcript
      -> skip burning ours (duplicate content)
    relocate: embedded subtitles present but NOT matching (or no
      transcript) -> burn ours in a non-colliding band
    normal: no embedded subtitles -> default placement
    """
    if not awareness.get("embedded_subtitles"):
        return {"strategy": "normal", "reason": "no embedded subtitles "
                "detected by OCR", "placement": "bottom"}
    overlay = " ".join(t["sample_text"] for t in awareness["tracks"]
                       if t["band"] == "lower")
    agree = transcript_agreement(overlay, our_cues)
    if agree >= agree_threshold:
        return {"strategy": "preserve",
                "reason": f"embedded subtitles agree with our transcript "
                          f"(word overlap {agree:.2f}); skipping our burn "
                          f"to avoid duplicate subtitles",
                "agreement": round(agree, 3), "placement": "none"}
    return {"strategy": "relocate",
            "reason": f"embedded subtitles present but agreement only "
                      f"{agree:.2f}; placing ours top-centre (no blur, no "
                      f"crop)",
            "agreement": round(agree, 3), "placement": "top"}
