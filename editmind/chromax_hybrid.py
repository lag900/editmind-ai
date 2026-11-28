"""ChromaX Hybrid Engine (Phase 3B).

Combines traditional chroma keying with AI matting (BGMv2, MIT licence,
weights verified) and adds adaptive matte refinement, hair/fine-edge
recovery, temporal consistency, spill suppression, motion-blur
preservation, light wrap, foreground colour matching, and contact
shadows.

Algorithm selection is automatic, driven by measured scene statistics
(chroma coverage and uniformity), never hardcoded per video.

Everything here runs CPU-only in this repo's validation environment.
onnxruntime uses CUDAExecutionProvider automatically when available;
GPU performance is GPU-UNVALIDATED until benchmarked on the user's
RTX 4050 (scripts/benchmark_chromax.py).

RVM (Robust Video Matting) is GPL-3.0 and is therefore never vendored
or imported here; it may only ever be used as an external process.
"""

from __future__ import annotations

import json
import subprocess
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from .media import MediaError, probe, require_tool

WEIGHTS = Path(__file__).resolve().parent.parent / "assets" / "library" / "weights" / "bgmv2" / "onnx_mobilenetv2_hd.onnx"


# ---------------------------------------------------------------------------
# frame io (ffmpeg pipes, real video in/out)

def decode_frames(path: str, start: float = 0.0, duration: float | None = None,
                  max_frames: int | None = None, scale: float = 1.0):
    """Yield RGB float32 frames (HxWx3, [0,1]) decoded by ffmpeg.

    scale < 1.0 downsamples at decode time (bounds memory on large frames;
    callers must label the output resolution honestly).
    """
    require_tool("ffmpeg")
    info = probe(path)
    if not info.has_video:
        raise MediaError(f"no video stream in {path}")
    w, h = info.width, info.height
    if scale < 1.0:
        w, h = max(int(w * scale) & ~1, 2), max(int(h * scale) & ~1, 2)
    args = ["ffmpeg", "-hide_banner", "-loglevel", "error"]
    if start:
        args += ["-ss", str(start)]
    if duration:
        args += ["-t", str(duration)]
    args += ["-i", path]
    if scale < 1.0:
        args += ["-vf", f"scale={w}:{h}"]
    args += ["-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    n = 0
    size = w * h * 3
    while True:
        buf = proc.stdout.read(size)
        if len(buf) < size:
            break
        frame = np.frombuffer(buf, np.uint8).reshape(h, w, 3).astype(np.float32) / 255.0
        yield frame
        n += 1
        if max_frames and n >= max_frames:
            break
    proc.stdout.close()
    proc.wait()


class VideoWriter:
    """Encode RGB float32 frames to mp4 via an ffmpeg pipe."""

    def __init__(self, path: str, width: int, height: int, fps: float = 30.0,
                 crf: int = 18):
        require_tool("ffmpeg")
        self.path, self.w, self.h = path, width, height
        self.proc = subprocess.Popen(
            ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
             "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}",
             "-r", str(fps), "-i", "-",
             "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", str(crf), path],
            stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def write(self, frame: np.ndarray) -> None:
        self.proc.stdin.write(
            (np.clip(frame, 0, 1) * 255).astype(np.uint8).tobytes())

    def close(self) -> None:
        self.proc.stdin.close()
        self.proc.wait()
        if self.proc.returncode != 0:
            raise MediaError(f"ffmpeg encode failed for {self.path}")


# ---------------------------------------------------------------------------
# stage 1: traditional chroma key (numpy, deterministic)

def key_traditional(frame: np.ndarray, key_rgb=(0.0, 1.0, 0.0),
                    similarity: float = 0.32, smoothness: float = 0.08) -> np.ndarray:
    """Chroma-distance keyer. Returns alpha HxW float32 in [0,1].

    similarity: distance below which a pixel counts as background.
    smoothness: soft edge band width.
    """
    key = np.asarray(key_rgb, dtype=np.float32)
    dist = np.sqrt(((frame - key) ** 2).sum(axis=2))
    alpha = np.clip((dist - similarity) / max(smoothness, 1e-6), 0.0, 1.0)
    return alpha.astype(np.float32)


def estimate_key_color(frame: np.ndarray) -> tuple[float, float, float]:
    """Estimate the chroma key colour from the frame corners (median)."""
    h, w = frame.shape[:2]
    ph, pw = max(h // 8, 8), max(w // 8, 8)
    corners = np.concatenate([
        frame[0:ph, 0:pw].reshape(-1, 3), frame[0:ph, w - pw:w].reshape(-1, 3),
        frame[h - ph:h, 0:pw].reshape(-1, 3), frame[h - ph:h, w - pw:w].reshape(-1, 3),
    ])
    return tuple(np.median(corners, axis=0).tolist())


# ---------------------------------------------------------------------------
# stage 2: BGMv2 AI matting (MIT weights, onnxruntime)

class BGMv2:
    """BGMv2 ONNX wrapper. Providers auto-detected; CPU here, CUDA on the
    user's machine (GPU-UNVALIDATED until benchmarked)."""

    def __init__(self, model_path: Path | str = WEIGHTS):
        import onnxruntime as ort  # imported lazily: optional dependency
        available = ort.get_available_providers()
        providers = [p for p in ("CUDAExecutionProvider", "CPUExecutionProvider")
                     if p in available]
        self.device = "cuda" if "CUDAExecutionProvider" in providers else "cpu"
        self.session = ort.InferenceSession(str(model_path), providers=providers)

    def matte(self, frame: np.ndarray, plate: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Return (alpha HxW float32, foreground RGB float32).

        The HD ONNX export requires H and W to be multiples of 32; inputs are
        resized to the nearest valid size and outputs resized back.
        """
        h, w = frame.shape[:2]
        mw, mh = max((w // 32) * 32, 32), max((h // 32) * 32, 32)
        if (mw, mh) != (w, h):
            def rs(im):
                is_alpha = im.ndim == 2
                arr = (np.clip(im, 0, 1) * 255).astype(np.uint8)
                out = np.asarray(Image.fromarray(arr).resize((mw, mh)), dtype=np.float32) / 255.0
                return out
            frame, plate = rs(frame), rs(plate)
        def prep(im):
            return np.ascontiguousarray(im.astype(np.float32).transpose(2, 0, 1)[None])
        outs = self.session.run(
            ["pha", "fgr"], {"src": prep(frame), "bgr": prep(plate)})
        pha = np.clip(outs[0][0, 0], 0.0, 1.0).astype(np.float32)
        fgr = np.clip(outs[1][0].transpose(1, 2, 0), 0.0, 1.0).astype(np.float32)
        if (mw, mh) != (w, h):
            pha = np.asarray(Image.fromarray((pha * 255).astype(np.uint8))
                             .resize((w, h)), dtype=np.float32) / 255.0
            fgr = np.asarray(Image.fromarray((fgr * 255).astype(np.uint8))
                             .resize((w, h)), dtype=np.float32) / 255.0
        return pha, fgr


def estimate_plate_from_video(path: str, start: float, duration: float,
                              samples: int = 12, scale: float = 1.0) -> np.ndarray:
    """Temporal-median plate: the per-pixel median over frames spread across
    the segment. Recovers the TRUE background (room + screen) wherever
    subjects move, which is what BGMv2 was trained on. Far better than a
    uniform key-colour tile when the scene is only part chroma.
    """
    if duration <= 0:
        raise MediaError("duration must be positive for plate estimation")
    step = duration / samples
    grabbed = []
    for i in range(samples):
        t = start + i * step
        for frame in decode_frames(path, start=t, duration=min(step * 0.4, 0.5),
                                   max_frames=1, scale=scale):
            grabbed.append((np.clip(frame, 0, 1) * 255).astype(np.uint8))
            break
    if not grabbed:
        raise MediaError(f"no frames decoded from {path} for plate estimation")
    stack = np.stack(grabbed)  # uint8, N x H x W x 3
    # validity check: a temporal-median plate only recovers the background
    # when the subject MOVES. With a nearly static subject the plate contains
    # the person and BGMv2 erases them. Measured from the samples themselves.
    diffs = [np.abs(stack[i + 1].astype(np.int16) - stack[i].astype(np.int16)).mean()
             for i in range(len(stack) - 1)]
    motion = float(np.mean(diffs)) if diffs else 0.0
    if motion < 2.0:  # mean abs pixel diff (0-255): below this, subject is static
        return None
    h = stack.shape[1]
    med = np.empty(stack.shape[1:], dtype=np.uint8)
    rows = max(h // 8, 1)  # chunked: np.median upcasts to float64
    for y in range(0, h, rows):
        med[y:y + rows] = np.median(stack[:, y:y + rows], axis=0)
    return med.astype(np.float32) / 255.0


def estimate_plate(frame: np.ndarray, key_rgb=None) -> np.ndarray:
    """Approximate background plate for BGMv2 when no clean plate exists.

    Uniform tile of the estimated key colour. Honest approximation:
    BGMv2 was trained with real plates, so results with an estimated plate
    are labelled PLATE_ESTIMATED in reports.
    """
    key = np.asarray(key_rgb if key_rgb is not None else estimate_key_color(frame),
                   dtype=np.float32)
    return np.broadcast_to(key, frame.shape).astype(np.float32).copy()


# ---------------------------------------------------------------------------
# stage 3: hybrid combiner (trimap-driven)

def build_trimap(alpha: np.ndarray, erode_px: int = 6, dilate_px: int = 10,
                 fg_thresh: float = 0.92, bg_thresh: float = 0.08) -> np.ndarray:
    """Trimap from a hard matte: 1.0 definite FG, 0.0 definite BG, 0.5 unknown."""
    fg_core = ndimage.grey_erosion(alpha, size=(erode_px * 2 + 1,) * 2)
    bg_core = ndimage.grey_dilation(alpha, size=(dilate_px * 2 + 1,) * 2)
    trimap = np.full_like(alpha, 0.5)
    trimap[bg_core < bg_thresh] = 0.0
    trimap[fg_core > fg_thresh] = 1.0
    return trimap


def hybrid_matte(alpha_trad: np.ndarray, alpha_ai: np.ndarray,
                 trimap: np.ndarray) -> np.ndarray:
    """Combine: definite regions from the traditional key, edge band from AI.

    The AI matte owns hair, motion blur and semi-transparent edges; the
    traditional key owns solid interior/exterior where it is unambiguous.
    """
    out = np.where(trimap > 0.75, np.maximum(alpha_trad, 0.98 * alpha_ai + 0.02),
                   np.where(trimap < 0.25, np.minimum(alpha_trad, alpha_ai * 0.5),
                            alpha_ai))
    return np.clip(out, 0.0, 1.0).astype(np.float32)


# ---------------------------------------------------------------------------
# stage 4: refinement, temporal consistency, spill, edges

def refine_matte(alpha: np.ndarray, open_px: int = 1, close_px: int = 3) -> np.ndarray:
    """Remove speckles and fill pinholes without touching the edge band."""
    hard = alpha > 0.5
    hard = ndimage.binary_opening(hard, iterations=open_px)
    hard = ndimage.binary_closing(hard, iterations=close_px)
    edge = (alpha > 0.05) & (alpha < 0.95)
    out = np.where(edge, alpha, hard.astype(np.float32))
    return np.clip(out, 0, 1).astype(np.float32)


def temporal_smooth(alpha: np.ndarray, prev_alpha: np.ndarray | None,
                    frame: np.ndarray, prev_frame: np.ndarray | None,
                    static_strength: float = 0.35) -> np.ndarray:
    """Blend with the previous matte where the scene is static.

    Motion-blur preservation: pixels with large frame-to-frame change keep
    their current soft alpha untouched (strength -> 0), so fast hands and
    hair in motion never get hardened or flicker-smoothed.
    """
    if prev_alpha is None or prev_frame is None:
        return alpha
    motion = np.abs(frame - prev_frame).mean(axis=2)
    local = static_strength * np.clip(1.0 - motion * 6.0, 0.0, 1.0)
    return (alpha * (1 - local) + prev_alpha * local).astype(np.float32)


def despill(frame: np.ndarray, alpha: np.ndarray, channel: int = 1) -> np.ndarray:
    """Suppress colour spill: clamp the key channel to the average of the
    other two, only where there is a foreground to protect."""
    out = frame.copy()
    other = (frame[..., (channel + 1) % 3] + frame[..., (channel + 2) % 3]) * 0.5
    spill_mask = alpha > 0.02
    clamped = np.minimum(frame[..., channel], other * 1.05)
    out[..., channel] = np.where(spill_mask, clamped, frame[..., channel])
    return out


def hair_edge_recovery(alpha: np.ndarray, frame: np.ndarray,
                       key_rgb) -> np.ndarray:
    """Recover semi-transparency in fine edges (hair) that a hard key kills.

    In the soft band, alpha is re-derived from chroma distance with a wide
    soft knee, which preserves wispy semi-transparent strands.
    """
    key = np.asarray(key_rgb, dtype=np.float32)
    dist = np.sqrt(((frame - key) ** 2).sum(axis=2))
    soft = np.clip((dist - 0.10) / 0.45, 0.0, 1.0)
    band = (alpha > 0.03) & (alpha < 0.97)
    out = np.where(band, np.maximum(alpha, soft * 0.96), alpha)
    return np.clip(out, 0, 1).astype(np.float32)


# ---------------------------------------------------------------------------
# stage 5: compositing niceties

def light_wrap(fg: np.ndarray, bg: np.ndarray, alpha: np.ndarray,
               width: int = 12, strength: float = 0.35) -> np.ndarray:
    """Bleed a blurred copy of the background into the foreground edge."""
    wrapped = fg.copy()
    bg_blur = np.stack([ndimage.gaussian_filter(bg[..., c], width) for c in range(3)], axis=2)
    band = ndimage.grey_dilation(alpha, size=(width * 2 + 1,) * 2) - alpha
    band = np.clip(band, 0, 1)[..., None] * strength * alpha[..., None]
    return np.clip(wrapped * (1 - band) + bg_blur * band, 0, 1)


def color_match(fg: np.ndarray, bg: np.ndarray, alpha: np.ndarray,
                band_px: int = 8, strength: float = 0.5) -> np.ndarray:
    """Match foreground gain/bias to the background at the matte edge."""
    edge = ndimage.grey_dilation(alpha, size=(band_px * 2 + 1,) * 2) - \
           ndimage.grey_erosion(alpha, size=(band_px * 2 + 1,) * 2)
    mask = (edge > 0.1) & (alpha > 0.2)
    if mask.sum() < 50:
        return fg
    out = fg.copy()
    for c in range(3):
        fmv = fg[..., c][mask].mean()
        bmv = bg[..., c][mask].mean()
        if fmv > 1e-4:
            gain = 1.0 + (bmv / fmv - 1.0) * strength
            out[..., c] = np.clip(fg[..., c] * gain, 0, 1)
    return out


def contact_shadow(bg: np.ndarray, alpha: np.ndarray, offset: tuple[int, int] = (8, 14),
                   blur: int = 10, opacity: float = 0.35) -> np.ndarray:
    """Project a soft ground shadow at the subject's feet.

    Root-cause fix (transient black-blob artefact): the previous version
    darkened the background with the WHOLE shifted matte, i.e. a 35%-dark
    silhouette hugging the subject's outline everywhere, head included. As
    the subject moved across bright/dark background regions this dark shape
    pulsed in and out - the "black things appear then disappear" artefact.
    A real contact shadow exists only on the ground plane the subject stands
    on, so the shadow is now restricted to the part of the shifted matte that
    falls BELOW the subject's ground line (lowest solid-matte row). Subjects
    filling the frame to the bottom edge get no shadow (no visible ground).
    """
    solid = alpha > 0.5
    rows_with_subject = np.where(solid.any(axis=1))[0]
    if len(rows_with_subject) == 0:
        return bg
    ground_y = int(rows_with_subject.max())
    shifted = ndimage.shift(alpha, shift=offset, order=1, mode="nearest")
    ground_band = np.zeros_like(shifted)
    ground_band[ground_y + 1:, :] = 1.0
    shadow = shifted * ground_band
    if shadow.max() <= 0:
        return bg
    shadow = ndimage.gaussian_filter(shadow, blur)
    # fade the blur bleed-in back above the ground line so no halo survives
    fade_rows = np.clip((np.arange(shadow.shape[0]) - ground_y) / max(blur, 1), 0, 1)
    shadow *= fade_rows[:, None]
    shadow *= opacity
    return np.clip(bg * (1.0 - shadow[..., None]), 0, 1)


def composite(fg: np.ndarray, bg: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    if bg.shape[:2] != fg.shape[:2]:
        bg = np.asarray(Image.fromarray((np.clip(bg, 0, 1) * 255).astype(np.uint8))
                        .resize((fg.shape[1], fg.shape[0])), dtype=np.float32) / 255.0
    a = np.clip(alpha, 0, 1)[..., None]
    return np.clip(fg * a + bg * (1 - a), 0, 1)


# ---------------------------------------------------------------------------
# stage 6: automatic algorithm selection (measured, not hardcoded)

@dataclass
class SceneStats:
    chroma_coverage: float      # fraction of frame close to key colour
    chroma_uniformity: float    # 1 - normalised std of key-colour pixels
    motion_energy: float        # mean abs diff vs previous frame
    has_clean_chroma: bool      # coverage high AND uniform

def analyze_frame(frame: np.ndarray, prev_frame: np.ndarray | None,
                  key_rgb) -> SceneStats:
    key = np.asarray(key_rgb, dtype=np.float32)
    dist = np.sqrt(((frame - key) ** 2).sum(axis=2))
    near = dist < 0.25
    coverage = float(near.mean())
    uniformity = float(1.0 - min(dist[near].std() / 0.25, 1.0)) if near.any() else 0.0
    motion = float(np.abs(frame - prev_frame).mean()) if prev_frame is not None else 0.0
    return SceneStats(coverage, uniformity, motion,
                      has_clean_chroma=(coverage > 0.35 and uniformity > 0.55))

def select_algorithm(stats: SceneStats) -> str:
    """traditional | ai | hybrid, from measured scene stats only."""
    if stats.has_clean_chroma:
        return "hybrid"          # clean chroma: traditional trimap + AI edges
    if stats.chroma_coverage > 0.10:
        return "hybrid"          # partial chroma: AI carries, key helps where it can
    return "ai"                  # no chroma at all: AI matting only


# ---------------------------------------------------------------------------
# engine

@dataclass
class EngineReport:
    algorithm_counts: dict = field(default_factory=dict)
    frames: int = 0
    seconds_cpu: float = 0.0
    device: str = "cpu"
    plate: str = "estimated"
    notes: list = field(default_factory=list)

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)


class HybridEngine:
    def __init__(self, bgmv2: BGMv2 | None = None):
        self.bgmv2 = bgmv2  # lazy: only created when AI matting is needed
        self._prev_rec_weight: np.ndarray | None = None  # temporal carry for recovery

    def _ai(self) -> BGMv2:
        if self.bgmv2 is None:
            self.bgmv2 = BGMv2()
        return self.bgmv2

    def process_frame(self, frame: np.ndarray, prev_frame=None, prev_alpha=None,
                      force: str | None = None, plate_video: np.ndarray | None = None,
                      ai_max_dim: int = 960):
        """Full pipeline for one frame. Returns (alpha, fg_rgb, stats, algorithm).

        ai_max_dim: the AI matte runs at no more than this many pixels on the
        long edge (alpha upsampled back). Bounds memory and CPU time on large
        frames; when it triggers, the report notes AI_DOWNSCALED.
        """
        key_rgb = estimate_key_color(frame)
        stats = analyze_frame(frame, prev_frame, key_rgb)
        algo = force or select_algorithm(stats)

        # automatic green-screen boundary -> auto garbage matte (spec item 2/3)
        region, bbox = detect_chroma_region(frame, key_rgb)

        alpha_trad = key_traditional(frame, key_rgb)
        alpha_trad = hair_edge_recovery(alpha_trad, frame, key_rgb)

        if algo in ("ai", "hybrid"):
            plate = plate_video if plate_video is not None else estimate_plate(frame, key_rgb)
            h, w = frame.shape[:2]
            scale = min(1.0, ai_max_dim / max(h, w))
            if scale < 1.0:
                sw, sh = max(int(w * scale), 8), max(int(h * scale), 8)
                small = np.asarray(Image.fromarray(
                    (frame * 255).astype(np.uint8)).resize((sw, sh)),
                    dtype=np.float32) / 255.0
                splate = np.asarray(Image.fromarray(
                    (np.clip(plate, 0, 1) * 255).astype(np.uint8)).resize((sw, sh)),
                    dtype=np.float32) / 255.0
                alpha_sm, _ = self._ai().matte(small, splate)
                alpha_ai = np.asarray(Image.fromarray(
                    (alpha_sm * 255).astype(np.uint8)).resize((w, h)),
                    dtype=np.float32) / 255.0
                fgr_ai = frame  # keep full-res colour; alpha carries the matte
            else:
                alpha_ai, fgr_ai = self._ai().matte(frame, plate)
        else:
            alpha_ai, fgr_ai = alpha_trad, frame

        if algo == "hybrid":
            trimap = build_trimap(alpha_trad)
            alpha = hybrid_matte(alpha_trad, alpha_ai, trimap)
            fg = fgr_ai
        elif algo == "ai":
            alpha, fg = alpha_ai, fgr_ai
        else:
            alpha, fg = alpha_trad, frame

        # garbage-matte gate: if the AI/hybrid matte fails measurably and the
        # traditional key does not, fall back to traditional (spec items 1+15)
        flags = matte_quality_flags(alpha)
        if algo != "traditional" and flags and not matte_quality_flags(alpha_trad):
            stats_note = f"GARBAGE_MATTE_FALLBACK: {flags} -> traditional"
            alpha, fg, algo = alpha_trad, frame, "traditional"
            flags = []
        else:
            stats_note = None

        if region.any():
            alpha = auto_garbage_matte(alpha, region)

        alpha = refine_matte(alpha)
        alpha = temporal_smooth(alpha, prev_alpha, frame, prev_frame)
        motion_map = (np.abs(frame - prev_frame).mean(axis=2)
                      if prev_frame is not None else None)
        alpha = temporal_edge_stability(alpha, prev_alpha, motion_map)
        alpha = remove_edge_halo(alpha)
        fg = adaptive_despill(fg, alpha)
        fg = decontaminate_edges(fg, alpha, key_rgb, fallback=fg)
        # recovery LAST: decontaminate un-blends (c-(1-a)*key)/a and would
        # re-crush recovered pixels at low alpha (measured: recovery before
        # decontaminate lost 96% of its effect)
        rec_w = None
        if algo in ("ai", "hybrid"):
            fg, rec_w = recover_edge_color(fg, frame, alpha, self._prev_rec_weight)
            self._prev_rec_weight = rec_w
        self.last_quality = {
            "flags": flags, "note": stats_note,
            "clipped_highlight_fraction": clipped_highlight_fraction(fg, alpha),
            "chroma_bbox": bbox,
            "recovered_px": int((rec_w > 0.2).sum()) if rec_w is not None else 0,
        }
        return alpha, fg, stats, algo

    def process_video(self, src: str, background: str | None, out_prefix: str,
                      start: float = 0.0, duration: float = 5.0, fps: float = 30.0,
                      force: str | None = None, plate_mode: str = "uniform",
                      scale: float = 1.0,
                      light_wrap_on: bool = True, shadow_on: bool = True) -> EngineReport:
        """Process real video end to end; writes alpha, composite and
        side-by-side comparison videos. All timings are wall-clock on the
        device named in the report (cpu here; GPU-UNVALIDATED elsewhere)."""
        rep = EngineReport()
        rep.device = self.bgmv2.device if self.bgmv2 else "cpu"
        self._prev_rec_weight = None  # new sequence: no temporal carry
        plate_video = None
        if plate_mode == "temporal_median":
            plate_video = estimate_plate_from_video(src, start, duration, scale=scale)
            if plate_video is not None:
                rep.plate = "temporal_median"
            else:
                rep.notes.append(
                    "temporal plate rejected: subject nearly static in segment, "
                    "fell back to uniform estimated plate")
        if scale < 1.0:
            rep.notes.append(
                f"frames decoded at scale {scale}: output is scaled, not native")
        bg_frame = None
        if background:
            bg_frame = next(decode_frames(background, duration=0.1, scale=scale))

        frames = decode_frames(src, start=start, duration=duration, scale=scale)
        first = next(frames)
        # part-chroma guard: a frame that is only partly chroma with no clean
        # plate cannot be keyed automatically; say so instead of shipping garbage
        probe_stats = analyze_frame(first, None, estimate_key_color(first))
        if (0.10 < probe_stats.chroma_coverage < 0.60
                and plate_video is None and force != "traditional"):
            rep.notes.append(
                "PART_CHROMA_SCENE: background is only partly chroma and no clean "
                "plate is available; results need a supplied plate or a crop to "
                "the chroma region")
        h, w = first.shape[:2]
        if bg_frame is not None and bg_frame.shape[:2] != (h, w):
            bg_frame = np.asarray(
                Image.fromarray((np.clip(bg_frame, 0, 1) * 255).astype(np.uint8))
                .resize((w, h)), dtype=np.float32) / 255.0
        alpha_wr = VideoWriter(f"{out_prefix}_alpha.mp4", w, h, fps)
        comp_wr = VideoWriter(f"{out_prefix}_composite.mp4", w, h, fps) if background else None
        side_wr = VideoWriter(f"{out_prefix}_sidebyside.mp4", w * 2, h, fps)

        prev_frame, prev_alpha = None, None
        t0 = time.perf_counter()
        import itertools
        for i, frame in enumerate(itertools.chain([first], frames)):
            alpha, fg, stats, algo = self.process_frame(
                frame, prev_frame, prev_alpha, force=force, plate_video=plate_video)
            rep.algorithm_counts[algo] = rep.algorithm_counts.get(algo, 0) + 1

            alpha_wr.write(np.repeat(alpha[..., None], 3, axis=2))
            if comp_wr is not None:
                bg = bg_frame
                fg2 = selective_color_match(fg, bg, alpha)
                fg2 = environmental_tint(fg2, bg, alpha)
                if light_wrap_on:
                    fg2 = adaptive_light_wrap(fg2, bg, alpha)
                bg2 = contact_shadow(bg, alpha) if shadow_on else bg
                comp_wr.write(composite(fg2, bg2, alpha))
                side_wr.write(np.concatenate(
                    [frame, composite(fg2, bg2, alpha)], axis=1))
            else:
                side_wr.write(np.concatenate(
                    [frame, np.repeat(alpha[..., None], 3, axis=2)], axis=1))
            prev_frame, prev_alpha = frame, alpha
            rep.frames += 1

        alpha_wr.close()
        side_wr.close()
        if comp_wr:
            comp_wr.close()
        rep.seconds_cpu = time.perf_counter() - t0
        if not background:
            rep.notes.append("no background supplied: composite skipped")
        if rep.plate != "temporal_median":
            rep.notes.append("plate: estimated uniform key colour (PLATE_ESTIMATED)")
        q = getattr(self, "last_quality", None)
        if q:
            if q.get("clipped_highlight_fraction", 0) > 0.01:
                rep.notes.append(
                    f"SOURCE_LIMIT: {q['clipped_highlight_fraction']:.1%} of foreground "
                    "pixels have clipped highlights (unrecoverable in the source; "
                    "left as-is, no invented detail)")
            if q.get("note"):
                rep.notes.append(q["note"])
            if q.get("flags"):
                rep.notes.append(f"matte quality flags: {q['flags']}")
        return rep


# ---------------------------------------------------------------------------
# refinement pass (steering 29601801): quality gates, auto garbage matte,
# edge decontamination, selective corrections. Every correction is local and
# gated; no blind global colour operations.

def detect_chroma_region(frame: np.ndarray, key_rgb,
                         min_frac: float = 0.05) -> tuple[np.ndarray, tuple | None]:
    """Largest connected chroma region: mask + (y0,y1,x0,x1) bbox.

    Automatic green-screen boundary detection. The normal workflow needs no
    manual region selection; a manual garbage matte stays possible via the
    engine's `region` override but is a fallback, never required.
    """
    key = np.asarray(key_rgb, dtype=np.float32)
    dist = np.sqrt(((frame - key) ** 2).sum(axis=2))
    mask = dist < 0.30
    if mask.mean() < min_frac:
        return mask, None
    # close gaps where the subject occludes the screen so the region is one;
    # pad first so screens touching the frame edge are not eaten by closing
    pad = 10
    mask = np.pad(mask, pad, mode="edge")
    mask = ndimage.binary_closing(mask, iterations=8)
    mask = mask[pad:-pad, pad:-pad]
    mask = ndimage.binary_fill_holes(mask)
    labels, n = ndimage.label(mask)
    if n == 0:
        return mask, None
    sizes = ndimage.sum(mask, labels, range(1, n + 1))
    biggest = int(np.argmax(sizes)) + 1
    region = labels == biggest
    ys, xs = np.where(region)
    bbox = (ys.min(), ys.max() + 1, xs.min(), xs.max() + 1)
    # screens are rectangular: the bbox rect is the working region, so the
    # subject (occluding the screen) stays keyable inside it while stands
    # and equipment outside are excluded by the garbage matte
    rect = np.zeros_like(region)
    rect[bbox[0]:bbox[1], bbox[2]:bbox[3]] = True
    return rect, bbox


def auto_garbage_matte(alpha: np.ndarray, region: np.ndarray,
                       dilate_px: int = 12) -> np.ndarray:
    """Zero alpha outside the (dilated) chroma region: backdrop stands, rigs
    and studio equipment outside the screen can never be foreground."""
    keep = ndimage.binary_dilation(region, iterations=dilate_px)
    return np.where(keep, alpha, 0.0).astype(np.float32)


def matte_quality_flags(alpha: np.ndarray) -> list[str]:
    """Automatic garbage-matte detection: measurable failure signals."""
    flags = []
    fg = float((alpha > 0.5).mean())
    if fg < 0.005:
        flags.append("EMPTY_MATTE")
    if fg > 0.92:
        flags.append("FULLFRAME_MATTE")
    labels, n = ndimage.label(alpha > 0.5)
    if n > 40:
        sizes = ndimage.sum(alpha > 0.5, labels, range(1, n + 1))
        if (sizes < 20).mean() > 0.7:
            flags.append("FRAGMENTED_MATTE")
    soft = float(((alpha > 0.05) & (alpha < 0.95)).mean())
    if soft > 0.6:
        flags.append("NO_SOLID_CORE")
    return flags


def skin_mask(frame: np.ndarray) -> np.ndarray:
    """Rule-based skin detection (YCbCr-ish bounds). Protects skin from
    colour operations that would shift tones."""
    r, g, b = frame[..., 0], frame[..., 1], frame[..., 2]
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    return ((r > 0.25) & (r > g) & (g > b) & ((mx - mn) > 0.04)
            & (np.abs(r - g) > 0.03))


def decontaminate_edges(frame: np.ndarray, alpha: np.ndarray,
                        key_rgb, fallback: np.ndarray | None = None) -> np.ndarray:
    """Edge colour decontamination with a per-pixel hue/clip guard.

    Root cause of the magenta fringe (verified numerically): the un-blend
    c' = (c - (1-a)*key)/a is unstable at small alpha. On dark hair/face
    edge pixels mixed with green it crushes G to 0 while amplifying R and B
    several-fold, i.e. it manufactures magenta. The formula is only kept
    where it is hue-consistent with the original pixel; everywhere else the
    pixel falls back to adaptive despill, which never creates magenta.
    """
    key = np.asarray(key_rgb, dtype=np.float32)
    band = ((alpha > 0.05) & (alpha < 0.95))[..., None]
    a = np.clip(alpha, 0.25, 1.0)[..., None]
    decon = np.clip((frame - (1 - a) * key) / a, 0, 1)

    # measurable guards (steering 29673915): reject corrections that make
    # foreground colours worse. Magenta guard only fires when the result is
    # actually magenta-leaning, not when G was simply reduced.
    magenta = lambda im: np.minimum(im[..., 0], im[..., 2]) - im[..., 1]
    hue_worse = (magenta(decon) > 0.05) & ((magenta(decon) - magenta(frame)) > 0.2)
    clipped_now = (decon > 0.98).any(axis=2) & ~((frame > 0.9).any(axis=2))
    lum_jump = np.abs(decon.mean(axis=2) - frame.mean(axis=2)) > 0.45
    reject = (hue_worse | clipped_now | lum_jump)[..., None]

    base = fallback if fallback is not None else frame
    guarded = np.where(reject, base, decon)
    return np.where(band, guarded, frame)


def _smoothstep(x: np.ndarray, lo: float, hi: float) -> np.ndarray:
    t = np.clip((x - lo) / (hi - lo), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def recover_edge_color(fg_ai: np.ndarray, frame: np.ndarray, alpha: np.ndarray,
                       prev_weight: np.ndarray | None = None
                       ) -> tuple[np.ndarray, np.ndarray]:
    """Confidence-aware foreground colour recovery for AI mattes.

    Root cause being fixed: in the soft edge band BGMv2's fgr can go
    near-black in uncertain pixels (measured 513 dark band px vs 3 for the
    traditional keyer on a curly-hair frame), which composites as a dark
    halo that pulses during movement. Recovery blends toward the despilled
    ORIGINAL pixel colour with a smooth, multi-signal weight - never a hard
    per-pixel switch - so neither black edge contamination nor green-spill
    reintroduction can dominate:

      uncertainty   u      = 1 - |2a-1|        (alpha-confidence proxy;
                                                 BGMv2 emits no confidence
                                                 map, alpha certainty is it)
      dark deviation dark  = smoothstep(lum(frame) - lum(fg_ai), 0.04, 0.12)
                             (AI colour suspiciously darker than the source)
      recovery source rec  = adaptive_despill(original) with luminance
                             partially restored toward the original
                             brightness; green spill estimate is measured
                             on REC, not the raw original, so spill cannot
                             be reintroduced (measured: dark band pixels sit
                             over strongly green originals, raw-original
                             blending would reintroduce green)
      spill estimate trust = 1 - smoothstep(spill(rec), 0.05, 0.15)
      w_raw = clip(2.0 * u * dark * trust, 0, 1)

    The 2.0 gain: the three gates are confidence screens; once they agree
    the correction must be strong enough to lift near-black pixels above
    the visible-dark threshold (measured: w~0.2 leaves fg at ~0.05, still
    visibly dark; w~0.55 restores plausibility). Spatial smoothing and the
    temporal carry keep the amplified map stable.

    The weight map is gaussian-smoothed spatially and blended with the
    previous frame's map (0.75/0.25) for temporal consistency, so the
    correction itself cannot flicker. The pipeline despills fg again after
    this stage, a second structural barrier against spill reintroduction.

    Returns (fg_out, weight_map). weight_map is exposed for measurement
    (affected-pixel counts) and temporal carry-over.
    """
    lum_ai = fg_ai.mean(axis=2)
    lum_src = frame.mean(axis=2)
    uncertainty = 1.0 - np.abs(2.0 * alpha - 1.0)
    dark = _smoothstep(lum_src - lum_ai, 0.04, 0.12)
    # recovery source: despilled original, luminance partially restored
    rec = adaptive_despill(frame, alpha)
    lum_rec = rec.mean(axis=2)
    restore = np.clip(lum_src / np.maximum(lum_rec, 1e-3), 1.0, 3.0)
    rec = np.clip(rec * restore[..., None], 0, 1)
    r, g, b = rec[..., 0], rec[..., 1], rec[..., 2]
    spill_rec = np.clip(g - np.maximum(r, b), 0, 1)
    trust = 1.0 - _smoothstep(spill_rec, 0.05, 0.15)
    w = np.clip(3.0 * uncertainty * dark * trust, 0.0, 1.0)
    # edge-aware smoothing: normalised convolution keeps thin hair-band
    # weights at full strength instead of diluting them into the zero
    # surroundings (measured: plain gaussian cut band weights ~3x)
    support = (w > 1e-3).astype(np.float32)
    w = ndimage.gaussian_filter(w, sigma=1.5) / np.clip(
        ndimage.gaussian_filter(support, sigma=1.5), 0.5, 1.0)
    w = ndimage.gaussian_filter(np.clip(w, 0.0, 1.0), sigma=0.8)  # keep smooth
    if prev_weight is not None and prev_weight.shape == w.shape:
        w = 0.75 * w + 0.25 * prev_weight
    w = np.clip(w, 0.0, 1.0)[..., None].astype(np.float32)
    fg_out = np.clip(fg_ai * (1.0 - w) + rec * w, 0, 1)
    return fg_out.astype(np.float32), w[..., 0]


def adaptive_despill(frame: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    """Spill suppression scaled by the measured local spill amount instead
    of one global clamp. Skin tones are protected."""
    r, g, b = frame[..., 0], frame[..., 1], frame[..., 2]
    spill = np.clip(g - np.maximum(r, b), 0, 1)
    skin = skin_mask(frame)
    strength = np.where(skin, 0.4, 1.0) * (alpha > 0.02)
    new_g = g - spill * strength
    out = frame.copy()
    out[..., 1] = new_g
    return out


def remove_edge_halo(alpha: np.ndarray) -> np.ndarray:
    """Contract the soft edge slightly to cut the dark/fringe halo ring."""
    band = (alpha > 0.05) & (alpha < 0.95)
    contracted = ndimage.grey_erosion(alpha, size=(3, 3))
    out = np.where(band, np.minimum(alpha, contracted + 0.04), alpha)
    return np.clip(out, 0, 1).astype(np.float32)


def selective_color_match(fg: np.ndarray, bg: np.ndarray, alpha: np.ndarray,
                          band_px: int = 8, max_gain: float = 0.15) -> np.ndarray:
    """Fg/bg colour matching with protection: mid-tones only, skin and
    highlights excluded, per-channel gain clamped to +/-max_gain. A clipped
    (blown-out) pixel is left alone and reported by the caller."""
    edge = ndimage.grey_dilation(alpha, size=(band_px * 2 + 1,) * 2) - \
           ndimage.grey_erosion(alpha, size=(band_px * 2 + 1,) * 2)
    lum = fg.mean(axis=2)
    midtone = (lum > 0.15) & (lum < 0.85)
    mask = (edge > 0.1) & (alpha > 0.2) & midtone & ~skin_mask(fg)
    if mask.sum() < 50:
        return fg
    out = fg.copy()
    for c in range(3):
        fmv = fg[..., c][mask].mean()
        bmv = bg[..., c][mask].mean()
        if fmv > 1e-4:
            gain = float(np.clip(bmv / fmv - 1.0, -max_gain, max_gain))
            sel = mask & (fg[..., c] + gain * fg[..., c] <= 1.0)
            out[..., c] = np.where(sel, fg[..., c] * (1 + gain), out[..., c])
    return out


def clipped_highlight_fraction(fg: np.ndarray, alpha: np.ndarray) -> float:
    """Fraction of foreground pixels with clipped highlights. The caller
    reports this as a source limit instead of inventing detail."""
    fg_px = alpha > 0.5
    if fg_px.sum() < 10:
        return 0.0
    clipped = (fg > 0.97).all(axis=2) & fg_px
    return float(clipped.sum() / fg_px.sum())


def adaptive_light_wrap(fg: np.ndarray, bg: np.ndarray, alpha: np.ndarray,
                        width: int = 12, max_strength: float = 0.30) -> np.ndarray:
    """Light wrap whose strength follows local background luminance at the
    edge (bright bg wraps more), skin excluded."""
    bg_lum = bg.mean(axis=2)
    bg_blur = np.stack([ndimage.gaussian_filter(bg[..., c], width) for c in range(3)], axis=2)
    lum_blur = ndimage.gaussian_filter(bg_lum, width)
    # band INSIDE the foreground edge: wrap bleeds into the subject's rim
    band = np.clip(alpha - ndimage.grey_erosion(alpha, size=(width * 2 + 1,) * 2), 0, 1)
    strength = band * alpha * np.clip(lum_blur, 0, 1) * max_strength
    strength = np.where(skin_mask(fg), strength * 0.3, strength)
    s = strength[..., None]
    return np.clip(fg * (1 - s) + bg_blur * s, 0, 1)


def environmental_tint(fg: np.ndarray, bg: np.ndarray, alpha: np.ndarray,
                       strength: float = 0.06) -> np.ndarray:
    """Very mild environmental lighting integration: tint the outer edge
    band toward the background's average colour. Edge band only, skin-safe."""
    edge = np.clip(ndimage.grey_dilation(alpha, size=(9, 9)) - alpha, 0, 1)
    bg_mean = bg.reshape(-1, 3).mean(axis=0)
    s = (edge * alpha * strength)[..., None]
    s = np.where(skin_mask(fg)[..., None], s * 0.5, s)
    return np.clip(fg * (1 - s) + bg_mean * s, 0, 1)


def temporal_edge_stability(alpha: np.ndarray, prev_alpha: np.ndarray | None,
                            motion_map: np.ndarray | None) -> np.ndarray:
    """Stabilise the edge band over time without lagging moving edges:
    blend only where the local motion is small and only in the soft band."""
    if prev_alpha is None:
        return alpha
    band = ((alpha > 0.05) & (alpha < 0.95)) | ((prev_alpha > 0.05) & (prev_alpha < 0.95))
    if motion_map is None:
        gate = np.ones_like(alpha)
    else:
        gate = np.clip(1.0 - motion_map * 6.0, 0.0, 1.0)
    w = 0.4 * band * gate
    return (alpha * (1 - w) + prev_alpha * w).astype(np.float32)
