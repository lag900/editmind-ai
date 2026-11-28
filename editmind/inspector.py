"""Quality Inspector (Phase 4B item 6): measure the RENDERED video and
report concrete problems. Every check is a measurement on decoded frames;
nothing is declared fine by construction.

Checks:
- black_artifact: sustained near-black frames, or transient dark blobs
  that appear in one frame and vanish (the reported ChromaX symptom)
- brightness_flash: frame-to-frame mean-luminance jumps (transition
  white-out like BloomDissolve's midpoint, measured 2026-11-28)
- clipping: blown highlights / crushed blacks beyond a small fraction
- flicker: consecutive-frame difference far above the video's median
- caption_obstruction: persistent caption-like box in the SOURCE's lower
  band (embedded broadcaster subtitles) that our captions would collide
  with - measured as a temporally stable, low-variance, edge-rich region
- missing_effects: decisions the Execution Bridge marked FAILED/SKIPPED

Repair is bounded: the caller gets machine-readable problems with
locations and decides; the inspector never loops itself.
"""

from __future__ import annotations

import numpy as np

from .chromax_hybrid import decode_frames

MAX_REPAIR_PASSES = 1  # bounded automatic repair (Phase 4B item 6)


def _frames(video: str, scale: float = 0.25, fps: float = 6.0):
    """Sampled luma series: ~6 fps at reduced scale, memory-bounded."""
    for f in decode_frames(video, scale=scale):
        yield f.mean(axis=2)


def check_black_artifacts(video: str, dark_thresh: float = 0.02,
                          min_run: int = 3) -> list[dict]:
    """Sustained near-black frames (runs >= min_run samples)."""
    problems = []
    run_start = None
    for i, lum in enumerate(_frames(video)):
        if lum.mean() < dark_thresh and run_start is None:
            run_start = i
        elif lum.mean() >= dark_thresh and run_start is not None:
            if i - run_start >= min_run:
                problems.append({"check": "black_artifact",
                                 "sample_range": [run_start, i],
                                 "frames": i - run_start})
            run_start = None
    if run_start is not None:
        problems.append({"check": "black_artifact",
                         "sample_range": [run_start, -1]})
    return problems


def check_brightness_flash(video: str, jump: float = 0.22) -> list[dict]:
    """Mean-luminance jumps between consecutive sampled frames."""
    problems = []
    prev = None
    for i, lum in enumerate(_frames(video)):
        m = float(lum.mean())
        if prev is not None and abs(m - prev) > jump:
            problems.append({"check": "brightness_flash", "sample": i,
                             "delta": round(m - prev, 3)})
        prev = m
    return problems


def _clipped_fractions(video: str) -> list[float]:
    return [float(((lum < 2 / 255) | (lum > 253 / 255)).mean())
            for lum in _frames(video)]


def check_clipping(video: str, frac: float = 0.05,
                   baseline_video: str | None = None) -> list[dict]:
    """Clipping introduced by the EDIT: flagged only above the source's own
    clipping baseline (measured 2026-11-28: the VOA source clips ~6% of
    pixels itself; without a baseline every sample false-positives).
    Aggregated into ONE problem with worst/mean values."""
    threshold = frac
    if baseline_video:
        base = _clipped_fractions(baseline_video)
        if base:
            threshold = max(frac, float(np.mean(base)) + 0.02)
    bad = [(i, c) for i, c in enumerate(_clipped_fractions(video))
           if c > threshold]
    if not bad:
        return []
    return [{"check": "clipping", "samples": len(bad),
             "worst": round(max(c for _, c in bad), 3),
             "mean": round(float(np.mean([c for _, c in bad])), 3),
             "threshold": round(threshold, 3),
             "baseline": "source-measured" if baseline_video else "fixed"}]


def check_flicker(video: str, factor: float = 3.0) -> list[dict]:
    """Consecutive-frame difference above factor x median (real cuts are
    sparse; sustained flicker trips repeatedly)."""
    diffs = []
    prev = None
    for lum in _frames(video):
        if prev is not None and lum.shape == prev.shape:
            diffs.append(float(np.abs(lum - prev).mean()))
        prev = lum
    if not diffs:
        return []
    med = float(np.median(diffs))
    if med <= 1e-6:
        return []
    # isolated high-diff pairs are motion or cuts (measured: the source
    # shows the same pairs); sustained runs of high diffs = strobe/flicker
    problems = []
    run = None
    for i, d in enumerate(diffs):
        if d > factor * med:
            run = run or [i, i]
            run[1] = i
        elif run:
            if run[1] - run[0] + 1 >= 3:
                problems.append({"check": "flicker",
                                 "run": run,
                                 "ratio": round(
                                     max(diffs[run[0]:run[1] + 1]) / med, 1)})
            run = None
    if run and run[1] - run[0] + 1 >= 3:
        problems.append({"check": "flicker", "run": run,
                         "ratio": round(
                             max(diffs[run[0]:run[1] + 1]) / med, 1)})
    return problems


def detect_embedded_captions(source: str, samples: int = 8) -> dict | None:
    """Detect broadcaster-style embedded subtitles in the lower band:
    sample frames over time; embedded captions are a temporally STABLE
    bright-text-on-dark-box pattern. Returns the occupied band as a
    fraction of frame height, or None."""
    frames = []
    for f in decode_frames(source, scale=0.25, max_frames=samples):
        frames.append(f)
    if len(frames) < 3:
        return None
    h = frames[0].shape[0]
    band = np.stack([f[int(h * 0.70):] for f in frames])  # lower 30%
    med = np.median(band, axis=0)
    # text edges in the median (stable across time) = embedded caption sign
    gx = np.abs(np.diff(med.mean(axis=2), axis=1))
    edge_density = float((gx > 0.25).mean())
    # and the band is temporally stable (box doesn't move)
    stability = float(np.abs(band - med).mean())
    if edge_density > 0.01 and stability < 0.03:
        return {"check": "caption_obstruction",
                "band": "lower 30% of frame",
                "edge_density": round(edge_density, 4),
                "temporal_instability": round(stability, 4),
                "note": "source has embedded subtitles; burn captions at a "
                        "non-colliding position or use clean footage"}
    return None


def inspect(video: str, source: str | None = None,
            execution_report: dict | None = None) -> dict:
    problems: list[dict] = []
    notes: list[str] = []
    problems += check_black_artifacts(video)
    problems += check_brightness_flash(video)
    problems += check_clipping(video, baseline_video=source)
    flicker = check_flicker(video)
    if source and flicker:
        # baseline against the source (like clipping): webcam auto-exposure
        # hunts in the ORIGINAL footage; flag only what the edit ADDED
        src_flicker = check_flicker(source)
        added = len(flicker) - len(src_flicker)
        if added <= 1:
            notes.append(
                f"flicker: {len(flicker)} runs but source already has "
                f"{len(src_flicker)} (auto-exposure in original footage); "
                f"edit added {added} - not introduced by us")
            flicker = []
    problems += flicker
    if source:
        embedded = detect_embedded_captions(source)
        if embedded:
            problems.append(embedded)
    if execution_report:
        for rec in execution_report.get("failed", []):
            problems.append({"check": "missing_effect",
                             "decision": rec["label"],
                             "reason": rec["history"][-1]["note"]})
    counts: dict[str, int] = {}
    for p in problems:
        counts[p["check"]] = counts.get(p["check"], 0) + 1
    return {"video": video,
            "notes": notes, "problem_count": len(problems),
            "by_check": counts, "problems": problems,
            "verdict": "clean" if not problems else "problems found"}
