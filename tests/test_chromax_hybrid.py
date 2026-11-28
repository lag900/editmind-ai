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
