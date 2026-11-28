"""Synthetic unit tests for the ChromaX Hybrid Engine stages.

These use synthetic frames and verify stage mechanics only. Real-footage
validation lives in reports/ and is labelled separately; synthetic tests
are never claimed as real-world validation.
"""
import numpy as np

from editmind.chromax_hybrid import (
    analyze_frame, build_trimap, color_match, composite, contact_shadow,
    despill, estimate_key_color, hair_edge_recovery, hybrid_matte,
    key_traditional, light_wrap, refine_matte, select_algorithm,
    temporal_smooth)


def green_screen_frame(person=True):
    img = np.zeros((60, 80, 3), np.float32)
    img[..., 1] = 1.0  # green
    if person:
        img[10:50, 30:55] = (0.7, 0.5, 0.4)  # skin-ish block
    return img


def room_frame():
    rng = np.random.default_rng(0)
    return rng.random((60, 80, 3), dtype=np.float32) * 0.6


def test_key_traditional_splits_fg_bg():
    a = key_traditional(green_screen_frame())
    assert a[30, 40] > 0.95          # person is foreground
    assert a[5, 5] < 0.05            # green is background


def test_estimate_key_color_finds_green():
    k = estimate_key_color(green_screen_frame())
    assert k[1] > 0.9 and k[0] < 0.2


def test_trimap_has_three_regions():
    trimap = build_trimap(key_traditional(green_screen_frame()), erode_px=2, dilate_px=2)
    vals = set(np.unique(trimap).tolist())
    assert vals == {0.0, 0.5, 1.0}


def test_hybrid_matte_respects_trimap():
    trad = key_traditional(green_screen_frame())
    ai = np.full_like(trad, 0.6)
    tri = build_trimap(trad, erode_px=2, dilate_px=2)
    out = hybrid_matte(trad, ai, tri)
    assert out[5, 5] < 0.1           # definite bg stays bg
    assert out[30, 40] > 0.5         # definite fg stays fg


def test_selector_picks_hybrid_on_clean_chroma():
    s = analyze_frame(green_screen_frame(), None, (0, 1, 0))
    assert s.has_clean_chroma
    assert select_algorithm(s) == "hybrid"


def test_selector_picks_ai_without_chroma():
    s = analyze_frame(room_frame(), None, (0, 1, 0))
    assert not s.has_clean_chroma
    assert select_algorithm(s) == "ai"


def test_temporal_smooth_preserves_motion_blur():
    still = green_screen_frame()
    moved = green_screen_frame()
    moved[10:50, 35:60] = moved[10:50, 30:55]  # person moved
    a1 = key_traditional(still)
    a2 = key_traditional(moved)
    smoothed = temporal_smooth(a2, a1, moved, still)
    # static corner is pulled toward previous matte; moving edge is not
    assert abs(smoothed[5, 5] - a1[5, 5]) < 0.05
    assert abs(smoothed[30, 33] - a2[30, 33]) < 0.3


def test_despill_clamps_green():
    img = green_screen_frame()
    img[30, 40] = (0.4, 0.9, 0.3)   # green-spilled pixel on person
    a = key_traditional(green_screen_frame())
    a[30, 40] = 1.0
    out = despill(img, a)
    assert out[30, 40, 1] <= (out[30, 40, 0] + out[30, 40, 2]) * 0.55


def test_composite_math():
    fg = np.ones((10, 10, 3), np.float32)
    bg = np.zeros((10, 10, 3), np.float32)
    a = np.full((10, 10), 0.5, np.float32)
    out = composite(fg, bg, a)
    assert np.allclose(out, 0.5, atol=1e-3)


def test_light_wrap_only_touches_edge():
    fg = np.zeros((40, 40, 3), np.float32)
    fg[10:30, 10:30] = 0.2
    bg = np.ones((40, 40, 3), np.float32)
    a = np.zeros((40, 40), np.float32)
    a[10:30, 10:30] = 1.0
    out = light_wrap(fg, bg, a, width=3)
    assert np.allclose(out[20, 20], fg[20, 20], atol=1e-3)   # interior untouched


def test_contact_shadow_darkens_bg():
    bg = np.ones((40, 40, 3), np.float32)
    a = np.zeros((40, 40), np.float32)
    a[5:20, 5:20] = 1.0
    out = contact_shadow(bg, a, offset=(4, 4), blur=2)
    assert out[26, 26].mean() < 1.0   # shadowed region darkened


def test_color_match_returns_image():
    fg = np.full((30, 30, 3), 0.4, np.float32)
    bg = np.full((30, 30, 3), 0.6, np.float32)
    a = np.zeros((30, 30), np.float32); a[10:20, 10:20] = 1
    out = color_match(fg, bg, a)
    assert out.shape == fg.shape and out.max() <= 1.0


def test_refine_matte_removes_speckles():
    a = np.zeros((40, 40), np.float32)
    a[10:30, 10:30] = 1.0
    a[35, 35] = 1.0                  # speckle
    out = refine_matte(a)
    assert out[35, 35] < 0.5 and out[20, 20] > 0.9


def test_hair_recovery_keeps_soft_band():
    img = green_screen_frame()
    img[10, 30] = (0.3, 0.85, 0.2)   # wispy green-tinted hair pixel
    a = np.full((60, 80), 0.5, np.float32)
    out = hair_edge_recovery(a, img, (0, 1, 0))
    assert 0.0 < out[10, 30] <= 1.0


def test_temporal_plate_recovers_background(tmp_path):
    import subprocess
    from editmind.chromax_hybrid import estimate_plate_from_video
    # synthetic 2s clip: grey room, red block "subject" that moves each frame
    frames = []
    for i in range(20):
        f = np.full((40, 60, 3), 128, np.uint8)
        x = (i * 7) % 40
        f[10:25, x:x + 12] = (220, 30, 30)
        frames.append(f)
    raw = tmp_path / "in.rgb"
    with open(raw, "wb") as fh:
        for f in frames:
            fh.write(f.tobytes())
    clip = tmp_path / "in.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo",
                    "-pix_fmt", "rgb24", "-s", "60x40", "-r", "10",
                    "-i", str(raw), "-pix_fmt", "yuv420p", str(clip)], check=True)
    plate = estimate_plate_from_video(str(clip), 0, 2.0, samples=8)
    # where the moving block passed, the median is back to the room grey
    assert abs(plate[17, 20, 0] * 255 - 128) < 30


def test_temporal_plate_rejected_when_subject_static(tmp_path):
    import subprocess
    from editmind.chromax_hybrid import estimate_plate_from_video
    # static synthetic clip: same frame every time
    f = np.full((40, 60, 3), 128, np.uint8)
    f[10:25, 20:32] = (220, 30, 30)
    raw = tmp_path / "s.rgb"
    with open(raw, "wb") as fh:
        for _ in range(20):
            fh.write(f.tobytes())
    clip = tmp_path / "s.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo",
                    "-pix_fmt", "rgb24", "-s", "60x40", "-r", "10",
                    "-i", str(raw), "-pix_fmt", "yuv420p", str(clip)], check=True)
    assert estimate_plate_from_video(str(clip), 0, 2.0, samples=8) is None


# --- refinement pass (steering 29601801) ---
from editmind.chromax_hybrid import (
    adaptive_despill, adaptive_light_wrap, auto_garbage_matte,
    clipped_highlight_fraction, decontaminate_edges, detect_chroma_region,
    environmental_tint, matte_quality_flags, remove_edge_halo,
    selective_color_match, skin_mask, temporal_edge_stability)


def frame_with_rig():
    """Green screen region + non-green 'studio rig' area on the right."""
    img = np.zeros((60, 100, 3), np.float32)
    img[:, :70, 1] = 1.0                      # green screen area
    img[10:50, 30:55] = (0.7, 0.5, 0.4)       # person
    img[:, 80:90] = (0.2, 0.2, 0.2)           # dark equipment strip
    return img


def test_chroma_region_detects_screen_bbox():
    region, bbox = detect_chroma_region(frame_with_rig(), (0, 1, 0))
    assert bbox is not None
    y0, y1, x0, x1 = bbox
    assert x1 <= 75                  # rig strip excluded
    assert region[:, :70].all() or region[:, :70].mean() > 0.9


def test_auto_garbage_matte_kills_equipment():
    img = frame_with_rig()
    alpha = np.ones((60, 100), np.float32)    # broken matte claims everything
    region, _ = detect_chroma_region(img, (0, 1, 0))
    out = auto_garbage_matte(alpha, region)
    assert out[30, 85] == 0.0                  # equipment removed
    assert out[30, 40] == 1.0                  # person kept


def test_garbage_flags_catch_empty_and_full():
    assert "EMPTY_MATTE" in matte_quality_flags(np.zeros((50, 50), np.float32))
    assert "FULLFRAME_MATTE" in matte_quality_flags(np.ones((50, 50), np.float32))
    ok = np.zeros((50, 50), np.float32); ok[10:30, 10:30] = 1
    assert matte_quality_flags(ok) == []


def test_decontaminate_removes_green_bleed():
    key = (0, 1, 0)
    img = np.zeros((4, 4, 3), np.float32)
    img[:] = (0.3, 0.8, 0.25)                  # green-dominated edge pixel
    a = np.full((4, 4), 0.6, np.float32)
    out = decontaminate_edges(img, a, key)
    assert out[0, 0, 1] < img[0, 0, 1]         # green reduced in band
    # over-aggressive un-blend (would clip channels) is rejected to fallback
    img2 = np.zeros((4, 4, 3), np.float32)
    img2[:] = (0.5, 0.7, 0.4)
    a2 = np.full((4, 4), 0.5, np.float32)
    fb2 = np.full((4, 4, 3), (0.5, 0.5, 0.4), np.float32)
    out2 = decontaminate_edges(img2, a2, key, fallback=fb2)
    assert np.allclose(out2[0, 0], fb2[0, 0])  # guard fired, despill value kept


def test_adaptive_despill_protects_skin():
    img = np.zeros((4, 4, 3), np.float32)
    img[0, 0] = (0.7, 0.5, 0.4)                # skin
    img[0, 1] = (0.4, 0.9, 0.3)                # green-spilled cloth
    a = np.ones((4, 4), np.float32)
    out = adaptive_despill(img, a)
    assert out[0, 1, 1] < img[0, 1, 1]         # spill removed on cloth
    skin_drop = img[0, 0, 1] - out[0, 0, 1]
    cloth_drop = img[0, 1, 1] - out[0, 1, 1]
    assert skin_drop < cloth_drop              # skin protected


def test_selective_color_match_skips_highlights_and_skin():
    fg = np.full((30, 30, 3), 0.98, np.float32)   # blown-out fg
    bg = np.full((30, 30, 3), 0.3, np.float32)
    a = np.ones((30, 30), np.float32)
    out = selective_color_match(fg, bg, a)
    assert np.allclose(out, fg)                # clipped highlights untouched


def test_clipped_highlight_fraction_measured():
    fg = np.full((10, 10, 3), 1.0, np.float32)
    a = np.ones((10, 10), np.float32)
    assert clipped_highlight_fraction(fg, a) == 1.0


def test_halo_removal_contracts_soft_edge():
    a = np.zeros((30, 30), np.float32)
    a[10:20, 10:20] = 1.0
    a[9:21, 9:21] = np.maximum(a[9:21, 9:21], 0.5)   # soft ring
    out = remove_edge_halo(a)
    edge_before = ((a > 0.05) & (a < 0.95)).sum()
    edge_after = ((out > 0.05) & (out < 0.95)).sum()
    assert edge_after <= edge_before


def test_temporal_edge_stability_keeps_moving_edge():
    a1 = np.full((20, 20), 0.0, np.float32); a1[:, 5:15] = 1.0; a1[:, 5] = 0.5
    a2 = np.full((20, 20), 0.0, np.float32); a2[:, 5:15] = 1.0; a2[:, 5] = 0.45
    motion = np.zeros((20, 20), np.float32)
    out_still = temporal_edge_stability(a2, a1, motion)
    # static + soft band: pulled toward previous edge value
    assert abs(out_still[10, 5] - 0.47) < 0.05
    motion_hi = np.ones((20, 20), np.float32)  # fast motion
    out_fast = temporal_edge_stability(a2, a1, motion_hi)
    assert np.allclose(out_fast, a2)           # moving: untouched


def test_environmental_tint_edge_only():
    fg = np.zeros((30, 30, 3), np.float32); fg[10:20, 10:20] = 0.5
    bg = np.ones((30, 30, 3), np.float32)
    a = np.zeros((30, 30), np.float32); a[10:20, 10:20] = 1
    out = environmental_tint(fg, bg, a)
    assert abs(out[15, 15, 0] - 0.5) < 1e-6    # interior untouched


def test_skin_mask_finds_skin_not_green():
    img = np.zeros((4, 4, 3), np.float32)
    img[0, 0] = (0.7, 0.5, 0.4)
    img[0, 1] = (0.0, 1.0, 0.0)
    m = skin_mask(img)
    assert m[0, 0] and not m[0, 1]


def test_adaptive_light_wrap_bright_bg_wraps_more():
    fg = np.zeros((40, 40, 3), np.float32); fg[10:30, 10:30] = 0.2
    a = np.zeros((40, 40), np.float32); a[10:30, 10:30] = 1.0
    dark = adaptive_light_wrap(fg, np.full((40, 40, 3), 0.1, np.float32), a, width=3)
    bright = adaptive_light_wrap(fg, np.full((40, 40, 3), 0.9, np.float32), a, width=3)
    assert bright[10, 15].mean() > dark[10, 15].mean()


def test_decontaminate_never_makes_magenta():
    """Regression for the verified magenta-fringe root cause: dark hair edge
    pixel mixed with green must NOT come out magenta."""
    img = np.zeros((4, 4, 3), np.float32)
    img[:] = (0.12, 0.39, 0.08)          # measured real edge pixel (hair+green)
    a = np.full((4, 4), 0.13, np.float32)  # measured real alpha
    fb = np.full((4, 4, 3), (0.12, 0.12, 0.08), np.float32)  # despilled fallback
    out = decontaminate_edges(img, a, (0, 1, 0), fallback=fb)
    r, g, b = out[0, 0]
    assert not (r > 0.3 and b > 0.3 and g < 0.15), f"magenta produced: {out[0,0]}"
    assert g >= r - 0.05                   # stays green-balanced, not magenta


def test_decontaminate_still_fixes_true_green_bleed():
    img = np.zeros((4, 4, 3), np.float32)
    img[:] = (0.2, 0.9, 0.15)            # strongly green-dominated edge
    a = np.full((4, 4), 0.5, np.float32)
    out = decontaminate_edges(img, a, (0, 1, 0))
    assert out[0, 0, 1] < img[0, 0, 1]   # green reduced, not rejected


def test_contact_shadow_only_below_ground_line():
    """Regression: full-silhouette shadow caused dark halo/black blobs that
    pulsed during movement. Shadow must never darken at/above the subject's
    ground line."""
    from editmind.chromax_hybrid import contact_shadow
    bg = np.full((100, 100, 3), 0.8, dtype=np.float32)
    alpha = np.zeros((100, 100), dtype=np.float32)
    alpha[20:70, 30:60] = 1.0  # subject standing, feet at row 69
    out = contact_shadow(bg, alpha, offset=(4, 8), blur=5, opacity=0.35)
    # nothing at or above the ground line may be darkened
    assert np.allclose(out[:70], bg[:70], atol=1e-6)
    # the ground band just below the feet IS darkened
    assert out[72:78, 40:58].mean() < bg[72:78, 40:58].mean() - 0.05


def test_contact_shadow_none_when_subject_fills_frame():
    """Subject reaching the frame bottom leaves no visible ground plane:
    shadow must be a no-op (previously painted dark blobs over the bg)."""
    from editmind.chromax_hybrid import contact_shadow
    bg = np.full((100, 100, 3), 0.8, dtype=np.float32)
    alpha = np.zeros((100, 100), dtype=np.float32)
    alpha[10:, 20:80] = 1.0  # feet at the frame edge
    out = contact_shadow(bg, alpha)
    assert np.allclose(out, bg, atol=1e-6)


def test_contact_shadow_empty_matte():
    from editmind.chromax_hybrid import contact_shadow
    bg = np.full((50, 50, 3), 0.5, dtype=np.float32)
    out = contact_shadow(bg, np.zeros((50, 50), dtype=np.float32))
    assert np.allclose(out, bg)


def test_composite_temporal_flicker_metric():
    """Measurable guard: composite must not develop transient dark regions
    (dark in one frame, absent in neighbours) above the ground line."""
    from editmind.chromax_hybrid import contact_shadow, composite
    rng = np.random.default_rng(0)
    bg = np.full((80, 120, 3), 0.75, dtype=np.float32)
    comps = []
    for t in range(5):
        alpha = np.zeros((80, 120), dtype=np.float32)
        x0 = 20 + t * 5
        alpha[10:60, x0:x0 + 30] = 1.0  # subject moving right
        fg = np.full((80, 120, 3), 0.6, dtype=np.float32)
        comps.append(composite(fg, contact_shadow(bg, alpha), alpha))
    for i in range(1, 4):
        dark = comps[i].mean(axis=2) < 0.35
        nb = (comps[i-1].mean(axis=2) < 0.35) | (comps[i+1].mean(axis=2) < 0.35)
        # fg pixels are legitimately dark-ish (0.6 > 0.35 so no), bg darkening
        # must never appear in only one frame
        assert int((dark & ~nb).sum()) == 0


# ---- confidence-aware edge colour recovery (black-edge fix part 2) ----

def _soft_alpha(shape=(40, 40)):
    a = np.zeros(shape, np.float32)
    a[:, 10:30] = 1.0
    a[:, 28:34] = 0.5   # uncertain soft band on the right edge
    return a


def test_recovery_fixes_dark_ai_colour_on_clean_original():
    from editmind.chromax_hybrid import recover_edge_color
    frame = np.full((40, 40, 3), 0.6, np.float32)      # clean, non-green source
    fg_ai = np.full((40, 40, 3), 0.6, np.float32)
    fg_ai[:, 28:34] = 0.02                              # AI went near-black in band
    a = _soft_alpha()
    out, w = recover_edge_color(fg_ai, frame, a)
    band_lum = out[:, 28:34].mean()
    assert band_lum > 0.3          # dark contamination removed
    assert (w[:, 28:34] > 0.3).all()


def test_recovery_over_green_original_lifts_darkness_without_spill():
    """Dark band pixels sit over strongly GREEN originals (measured: spill
    ~0.26). Recovery must lift the near-black AI colour while the despilled
    recovery source guarantees no green spill is reintroduced."""
    from editmind.chromax_hybrid import recover_edge_color
    frame = np.zeros((40, 40, 3), np.float32)
    frame[..., 0] = 0.11; frame[..., 1] = 0.67; frame[..., 2] = 0.06  # green mix
    fg_ai = np.full((40, 40, 3), 0.02, np.float32)                     # near-black AI
    a = _soft_alpha()
    out, w = recover_edge_color(fg_ai, frame, a)
    band = out[:, 28:34]
    spill = band[..., 1] - np.maximum(band[..., 0], band[..., 2])
    assert spill.max() < 0.10                       # no green reintroduced
    assert band.mean() > 0.04                        # darkness lifted
    assert (w[:, 28:34] > 0.3).all()


def test_recovery_noop_on_correct_ai_colour():
    from editmind.chromax_hybrid import recover_edge_color
    frame = np.full((40, 40, 3), 0.5, np.float32)
    out, w = recover_edge_color(frame, frame, _soft_alpha())
    assert w.max() < 0.05
    assert np.allclose(out, frame, atol=1e-6)


def test_recovery_weight_is_spatially_smooth():
    """No hard per-pixel switching: weight map must not contain 0->1 jumps."""
    from editmind.chromax_hybrid import recover_edge_color
    frame = np.full((40, 40, 3), 0.6, np.float32)
    fg_ai = np.full((40, 40, 3), 0.6, np.float32)
    fg_ai[10:30, 28:34] = 0.02
    a = _soft_alpha()
    _, w = recover_edge_color(fg_ai, frame, a)
    grad = np.abs(np.diff(w, axis=1)).max()
    assert grad < 0.5    # smooth transition, no binary flip


def test_recovery_temporal_carry_bounds_change():
    from editmind.chromax_hybrid import recover_edge_color
    frame = np.full((40, 40, 3), 0.6, np.float32)
    fg_ai = np.full((40, 40, 3), 0.02, np.float32)
    a = _soft_alpha()
    _, w1 = recover_edge_color(fg_ai, frame, a)
    # next frame AI colour suddenly correct: weight must ease out, not snap
    fg_ai2 = np.full((40, 40, 3), 0.6, np.float32)
    _, w2 = recover_edge_color(fg_ai2, frame, a, prev_weight=w1)
    assert w2.max() > 0.05          # temporal carry still active
    assert w2.max() <= 0.25 * w1.max() + 1e-6 + 0.75 * 0.05
