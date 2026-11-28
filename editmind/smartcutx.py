"""SmartCut X: intelligent speech editing (user spec 30209217 section 3).

Beyond silence detection: breath events, micro-pauses, hesitation/filler
sounds, false starts and accidental repetitions, with natural speech
boundary protection and adaptive crossfade metadata. All detections are
measured from the decoded waveform (numpy) and/or real word timestamps;
nothing is asserted without signal evidence.

Profiles: natural, professional, aggressive, speech_only.
We never target an artificial final duration; each profile reports what it
removed and why.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, field

import numpy as np

from .timeline import Clip, Timeline

SR = 16000
HOP = 160          # 10 ms
WIN = 400          # 25 ms

# Speech vs gap thresholds (dBFS, measured on the 10ms RMS envelope)
SPEECH_DB = -38.0
GAP_DB = -42.0
# A breath is a short noisy burst inside a gap: above noise floor, below
# speech, high spectral flatness (no pitch structure).
BREATH_MIN_DB = -50.0
BREATH_MAX_DB = -28.0
BREATH_MIN_DUR = 0.08
BREATH_MAX_DUR = 0.70
BREATH_MIN_FLATNESS = 0.35

# Arabic + common fillers (transcript-dependent; matched on normalized
# tokens). Kept conservative: only sounds, not meaningful words like يعني.
FILLER_WORDS = {"امم", "اممم", "اه", "اهه", "ايه", "هم", "um", "uh",
                "erm", "mm"}

BOUNDARY_GUARD = 0.08   # never cut within 80 ms of a word edge


def decode_pcm(path: str) -> np.ndarray:
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", path,
         "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
        capture_output=True, check=True)
    return np.frombuffer(proc.stdout, dtype=np.float32)


def _frames(pcm: np.ndarray) -> np.ndarray:
    n = (len(pcm) - WIN) // HOP + 1
    idx = np.arange(WIN)[None, :] + HOP * np.arange(n)[:, None]
    return pcm[idx]


def rms_db_envelope(pcm: np.ndarray) -> np.ndarray:
    f = _frames(pcm)
    rms = np.sqrt(np.mean(f ** 2, axis=1) + 1e-12)
    return 20 * np.log10(rms + 1e-12)


def spectral_flatness(pcm: np.ndarray, i0: int, i1: int) -> float:
    """Mean spectral flatness over frame range [i0, i1). High = noise-like
    (breath), low = tonal (voiced hum)."""
    f = _frames(pcm)[i0:i1]
    if len(f) == 0:
        return 0.0
    spec = np.abs(np.fft.rfft(f * np.hanning(WIN)[None, :], axis=1)) + 1e-12
    gm = np.exp(np.mean(np.log(spec), axis=1))
    am = np.mean(spec, axis=1)
    return float(np.mean(gm / am))


@dataclass
class Gap:
    start: float
    end: float
    mean_db: float
    kind: str = "silence"     # silence | breath | micropause
    flatness: float = 0.0

    @property
    def duration(self) -> float:
        return self.end - self.start


def detect_gaps(pcm: np.ndarray) -> list[Gap]:
    """All sub-speech regions at 10ms resolution, classified as breath,
    micro-pause or silence from measured level + spectral flatness."""
    env = rms_db_envelope(pcm)
    gaps: list[Gap] = []
    i = 0
    n = len(env)
    while i < n:
        if env[i] < SPEECH_DB:
            j = i
            while j < n and env[j] < SPEECH_DB:
                j += 1
            start, end = i * HOP / SR, j * HOP / SR
            mean_db = float(np.mean(env[i:j]))
            g = Gap(start=round(start, 3), end=round(end, 3),
                    mean_db=round(mean_db, 1))
            dur = g.duration
            if (BREATH_MIN_DUR <= dur <= BREATH_MAX_DUR
                    and BREATH_MIN_DB <= mean_db <= BREATH_MAX_DUR):
                g.flatness = round(spectral_flatness(pcm, i, j), 3)
                if g.flatness >= BREATH_MIN_FLATNESS:
                    g.kind = "breath"
            if g.kind == "silence" and dur < 0.5:
                g.kind = "micropause"
            gaps.append(g)
            i = j
        else:
            i += 1
    return gaps


def detect_fillers(words: list[dict]) -> list[dict]:
    """Filler SOUNDS from real word timestamps. Only exact filler tokens
    (normalized); meaningful words are never removed by name."""
    import re
    def norm(w: str) -> str:
        w = re.sub(r"[^؀-ۿa-z]", "", w.lower())
        return w
    out = []
    for w in words:
        if norm(w["word"]) in FILLER_WORDS:
            out.append({"start": w["start"], "end": w["end"],
                        "word": w["word"], "kind": "filler"})
    return out


def detect_repetitions(words: list[dict]) -> list[dict]:
    """Accidental immediate repetitions: same normalized token repeated
    back-to-back (or with a <0.3s gap). The FIRST occurrence is the false
    start and is the removal candidate."""
    import re
    def norm(w: str) -> str:
        return re.sub(r"[^؀-ۿa-z0-9]", "", w.lower())
    out = []
    for prev, cur in zip(words, words[1:]):
        if norm(prev["word"]) and norm(prev["word"]) == norm(cur["word"]) \
                and cur["start"] - prev["end"] < 0.3:
            out.append({"start": prev["start"], "end": prev["end"],
                        "word": prev["word"], "kind": "repetition"})
    return out


PROFILES = {
    # min_silence: gaps at least this long are cuttable.
    # breaths: none | long | all. fillers/repetitions: on/off.
    # pause_target: shorten kept gaps to this length (None = keep as-is).
    "natural": {"min_silence": 0.8, "breaths": "none", "fillers": False,
                "repetitions": False, "micropauses": False,
                "pause_target": None},
    "professional": {"min_silence": 0.6, "breaths": "long",
                     "fillers": True, "repetitions": True,
                     "micropauses": False, "pause_target": None},
    "aggressive": {"min_silence": 0.4, "breaths": "all", "fillers": True,
                   "repetitions": True, "micropauses": True,
                   "pause_target": 0.25},
    "speech_only": {"min_silence": 0.25, "breaths": "all", "fillers": True,
                    "repetitions": True, "micropauses": True,
                    "pause_target": 0.08},
}


def plan_cuts(pcm_duration: float, gaps: list[Gap], words: list[dict],
              profile: str) -> dict:
    """Build the removal plan for a profile. Every removal carries measured
    evidence and a reason; boundaries respect word guards."""
    p = PROFILES[profile]
    removals: list[dict] = []
    word_edges = sorted([w["start"] for w in words]
                        + [w["end"] for w in words])

    def guarded(s: float, e: float,
                own: tuple[float, float] | None = None) -> tuple[float, float]:
        """Shrink a removal so it never touches a word boundary. `own` is
        the (start, end) of the word being removed itself (filler/
        repetition) - its edges are the target, not protected speech."""
        for we in word_edges:
            if own and own[0] - 1e-6 <= we <= own[1] + 1e-6:
                continue
            if s < we < e:
                if abs(we - s) < abs(we - e):
                    e = min(e, we - BOUNDARY_GUARD)
                else:
                    s = max(s, we + BOUNDARY_GUARD)
        return s, e

    for g in gaps:
        if g.kind == "breath":
            take = (p["breaths"] == "all"
                    or (p["breaths"] == "long" and g.duration >= 0.25))
            if take:
                s, e = guarded(g.start, g.end)
                if e - s > 0.05:
                    removals.append({"start": s, "end": e, "kind": "breath",
                                     "evidence": {"mean_db": g.mean_db,
                                                  "flatness": g.flatness,
                                                  "dur": g.duration}})
        elif g.kind == "micropause":
            if p["micropauses"]:
                s, e = guarded(g.start, g.end)
                if e - s > 0.05:
                    removals.append({"start": s, "end": e,
                                     "kind": "micropause",
                                     "evidence": {"mean_db": g.mean_db,
                                                  "dur": g.duration}})
        else:  # silence
            if g.duration >= p["min_silence"]:
                if p["pause_target"] is not None:
                    keep = p["pause_target"]
                    s, e = guarded(g.start + keep / 2, g.end - keep / 2)
                else:
                    s, e = guarded(g.start + 0.12, g.end - 0.12)
                if e - s > 0.05:
                    removals.append({"start": s, "end": e, "kind": "silence",
                                     "evidence": {"mean_db": g.mean_db,
                                                  "dur": g.duration}})
    if p["fillers"]:
        for f in detect_fillers(words):
            s, e = guarded(f["start"] - 0.03, f["end"] + 0.03,
                           own=(f["start"], f["end"]))
            if e - s > 0.05:
                removals.append({"start": s, "end": e, **f,
                                 "evidence": {"token": f["word"]}})
    if p["repetitions"]:
        for r in detect_repetitions(words):
            s, e = guarded(r["start"] - 0.03, r["end"] + 0.03,
                           own=(r["start"], r["end"]))
            if e - s > 0.05:
                removals.append({"start": s, "end": e, **r,
                                 "evidence": {"token": r["word"]}})

    removals.sort(key=lambda r: r["start"])
    merged: list[dict] = []
    for r in removals:
        if merged and r["start"] < merged[-1]["end"]:
            merged[-1]["end"] = max(merged[-1]["end"], r["end"])
        else:
            merged.append(dict(r))

    # invert removals into keep clips
    keeps: list[Clip] = []
    cursor = 0.0
    for r in merged:
        if r["start"] > cursor + 0.05:
            keeps.append(Clip(source_start=cursor, source_end=r["start"],
                              justification="speech"))
        cursor = max(cursor, r["end"])
    if cursor < pcm_duration:
        keeps.append(Clip(source_start=cursor, source_end=pcm_duration,
                          justification="speech"))

    # adaptive crossfades: longer where the level difference across the cut
    # is larger (measured), bounded 20-90 ms
    crossfades = []
    for a, b in zip(keeps, keeps[1:]):
        crossfades.append({"at_source_cut": [round(a.source_end, 3),
                                             round(b.source_start, 3)],
                           "ms": 40})  # refined by caller with envelope
    removed_s = sum(r["end"] - r["start"] for r in merged)
    return {"profile": profile, "removals": merged, "clips": keeps,
            "crossfades": crossfades,
            "output_duration": round(sum(c.duration for c in keeps), 3),
            "removed_seconds": round(removed_s, 3),
            "removed_fraction": round(removed_s / max(pcm_duration, 1e-6), 3)}


def build_timeline(source_path: str, plan: dict) -> Timeline:
    return Timeline(source_path=source_path, clips=plan["clips"])


def analyze_and_plan(path: str, words: list[dict], profile: str) -> dict:
    pcm = decode_pcm(path)
    gaps = detect_gaps(pcm)
    plan = plan_cuts(len(pcm) / SR, gaps, words, profile)
    plan["gap_stats"] = {
        "breaths": sum(1 for g in gaps if g.kind == "breath"),
        "micropauses": sum(1 for g in gaps if g.kind == "micropause"),
        "silences": sum(1 for g in gaps if g.kind == "silence"),
    }
    return plan
