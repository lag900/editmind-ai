"""SoundX audio intelligence: measured analysis of every library sound.

All numbers are decoded and computed locally (ffmpeg PCM + numpy/scipy).
No ML embeddings yet: CLAP/essentia are under licence+hardware evaluation
(see reports/phase3_acquisition_plan.md); nothing here claims semantic
understanding beyond measured features + filename heuristics.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np

from .media import MediaError

SR = 22050


def _pcm(path: str) -> np.ndarray:
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", path,
         "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
        capture_output=True)
    if proc.returncode != 0 or not proc.stdout:
        raise MediaError(f"cannot decode {path}")
    return np.frombuffer(proc.stdout, dtype=np.float32)


def _ebur128(path: str) -> dict:
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", path,
         "-af", "ebur128", "-f", "null", "-"],
        capture_output=True, text=True)
    out = {}
    tail = proc.stderr.split("Summary:")[-1]
    import re
    m = re.search(r"Integrated loudness:\s*I:\s*(-?[\d.]+)", tail)
    if m:
        out["integrated_lufs"] = float(m.group(1))
    m = re.search(r"LRA:\s*(-?[\d.]+)", tail)
    if m:
        out["lra_lu"] = float(m.group(1))
    return out


def analyze_audio(path: str, loudness: bool = True) -> dict:
    x = _pcm(path)
    if x.size == 0:
        raise MediaError("empty decode")
    dur = x.size / SR
    peak = float(np.max(np.abs(x)))
    rms = float(np.sqrt(np.mean(x ** 2)))
    # spectral features on the whole file (SFX are short)
    spec = np.abs(np.fft.rfft(x * np.hanning(x.size)))
    freqs = np.fft.rfftfreq(x.size, 1 / SR)
    total = spec.sum() + 1e-12
    centroid = float((spec * freqs).sum() / total)
    spread = float(np.sqrt(((freqs - centroid) ** 2 * spec).sum() / total))
    cumsum = np.cumsum(spec)
    rolloff = float(freqs[np.searchsorted(cumsum, 0.85 * total)])
    # temporal envelope: RMS per 10ms hop
    hop = SR // 100
    nframes = x.size // hop
    env = np.sqrt(np.mean(x[:nframes * hop].reshape(nframes, hop) ** 2, axis=1)) \
        if nframes else np.array([rms])
    env_db = 20 * np.log10(env + 1e-9)
    peak_frame = int(np.argmax(env)) if nframes else 0
    attack_s = round(peak_frame * hop / SR, 3)
    decay_frames = int(np.sum(env[peak_frame:] >
                              env[peak_frame] * 0.1)) if nframes else 0
    silence_frac = float(np.mean(env_db < -60)) if nframes else 0.0
    dynamic_db = float(env_db.max() - np.median(env_db)) if nframes else 0.0
    # transient intensity: max frame-to-frame envelope rise
    transient = float(np.max(np.diff(env_db))) if nframes > 1 else 0.0
    out = {
        "duration": round(dur, 3),
        "peak_dbfs": round(20 * np.log10(peak + 1e-9), 2),
        "rms_dbfs": round(20 * np.log10(rms + 1e-9), 2),
        "spectral_centroid_hz": round(centroid, 1),
        "spectral_bandwidth_hz": round(spread, 1),
        "spectral_rolloff85_hz": round(rolloff, 1),
        "attack_s": attack_s,
        "decay_frames_to_10pct": decay_frames,
        "silence_fraction": round(silence_frac, 3),
        "dynamic_range_db": round(dynamic_db, 2),
        "transient_rise_db": round(transient, 2),
    }
    if loudness:
        out.update(_ebur128(path))
    return out


def enrich_index(index_path: str, out_path: str | None = None,
                 limit: int | None = None, start: int = 0) -> dict:
    """Fill measured audio features into the library index, in slices so
    long runs can resume. Returns {enriched, total_audio}."""
    idx = json.loads(Path(index_path).read_text())
    audio = [a for a in idx["assets"]
             if a["path"].lower().endswith((".wav", ".mp3", ".ogg", ".flac"))]
    enriched = 0
    for a in audio[start:]:
        if limit and enriched >= limit:
            break
        if isinstance(a.get("duration"), float) and "rms_dbfs" in a:
            continue  # already enriched
        full = Path(index_path).parent / a["path"]
        try:
            feats = analyze_audio(str(full))
            a.update(feats)
            a["probe_ok"] = True
            # reclassify duration with the measured value
            from .acquire import classify_sound
            cls = classify_sound(Path(a["path"]).stem, feats["duration"],
                                 feats["peak_dbfs"])
            cls["classification"] = "heuristic+measured"
            a["sound"] = cls
            a["peak_db"] = feats["peak_dbfs"]
        except Exception as exc:
            a["probe_ok"] = False
            a["analyze_error"] = str(exc)[:120]
        enriched += 1
    (Path(out_path or index_path)).write_text(json.dumps(idx, indent=1))
    return {"enriched_this_run": enriched, "total_audio": len(audio),
            "already_done": sum(1 for a in audio if "rms_dbfs" in a)}
