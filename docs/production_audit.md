# Production Integration Audit (user spec 30209217, section 1)

Traced 2026-11-28 from `cli.py auto` → `Director.execute` → final MP4.
Status legend: WIRED (invoked by the auto flow), OPTIONAL (invoked only
when a style key requests it), LEGACY (superseded path still reachable),
UNUSED (implemented, never invoked), ABSENT (no module exists).

## Execution path (auto flow)

1. `media.probe` → stats. `silence.detect_silences` (ffmpeg silencedetect).
2. Cut: **SmartCut X** (`smartcutx.py`, WIRED when `style.smartcut_profile`)
   else **roughcut** silence-only (LEGACY default).
3. `transcribe.transcribe` (faster-whisper/CT2). Default `small` + `int8`
   (int8 Arabic garbling measured — see ASR benchmark).
4. Captions: `captions.write_captions` → **`to_ass_typex`** (WIRED, TypeX
   production renderer). Legacy `STYLE_PROFILES` DejaVu path replaced;
   old profile names map to TypeX categories via `LEGACY_PROFILE_MAP`.
5. `subtitle_awareness` OCR strategy (WIRED, Tesseract optional).
6. `executor.Executor.render_with_transitions` → **TransitionX**
   (`transitionx.py` parser + `transitionx_render.py` GLSL render, WIRED;
   llvmpipe CPU fallback, GPU-unvalidated).
7. `_burn_captions` (libass burn + fontselect verification, WIRED).
8. **FusionX** overlay (OPTIONAL via `style.fusionx_overlay`; was UNUSED
   before 2026-11-28).
9. **SoundX** music select + mix (WIRED when library has music).
10. **Quality Inspector** + **caption_gate** (WIRED).
11. Output: `.director.json/.md`, `.quality.json`, `.manifest.json`,
    `.timeline.json`, `.srt`, `.burn.ass` (+`.fontselect.log`),
    `.smartcut.json` (SmartCut profiles), `.subtitles.json`.

## Engine status

| Engine | Status | Evidence |
|---|---|---|
| SmartCut X | WIRED (profiles) | smartcutx.py, 9 tests, 4 rendered profiles |
| TypeX | WIRED | captions.to_ass_typex in Director burn path |
| CaptionX | WIRED | captions.py (cue build/remap/validate) |
| TransitionX | WIRED | executor → transitionx_render |
| SoundX | WIRED | director music select/mix |
| ChromaX | DUAL IMPL | skills/chromax.py (skills CLI) vs chromax_hybrid.py (Director); only hybrid is in the auto flow; keying runs only when source needs it |
| FusionX | OPTIONAL | fusionx.py; Director stage behind style key |
| Quality Inspector | WIRED | inspector.py + caption_gate |
| MotionX | ABSENT | no module exists |
| ColorX | ABSENT | no module exists |
| transitionx_validate | DEV TOOL | no production importer; manual preview verification script |
| render.py `render()` | LEGACY | used by CLI `render` subcommand; concat path also used by profile comparison renders |
| typex_effects | PARTIAL | keyword highlight + karaoke + pop/bounce/smooth_scale/fade wired; letter_reveal/kinetic/mask_reveal/glow/number_counter/lower_third/syntax_highlight remain demo-only |

## Findings fixed in this batch

- TypeX never touched production (captions were DejaVu 38px) → wired.
- FusionX never invoked → optional Director stage.
- SmartCut was silence-only → SmartCut X with breath/micro-pause/filler/
  repetition detection, 4 profiles.
- Silent font fallback possible → fontselect log verified per burn, loud fail.
- models.py registers whisper .pt downloads but transcribe uses CT2
  faster-whisper — metadata mismatch, registry is informational only.

## Open gaps (honest)

- Adaptive crossfades: plan emitted in SmartCut metadata, not yet applied
  in the render.
- ChromaX duplication should converge on one implementation.
- MotionX, ColorX: not started (no scope expansion before his review).
- int8→float32 transcription default change pending benchmark completion.
