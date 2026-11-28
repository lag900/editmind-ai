# Repository Audit — 2026-11-28 (Phase 2 Step 1)

Scope: every source file, research doc, git history, and the full test
suite. Method: read all files, ran `pytest tests/` (23 passed), inspected
git log, ran `editmind doctor` in this sandbox.

## Working (tested)

| Area | Files | Evidence |
|---|---|---|
| Ingest/probe | editmind/media.py | tests via render/silence tests |
| Silence detection | editmind/silence.py | tests/test_silence.py (3) |
| Rough cut + timeline | editmind/roughcut.py, timeline.py | tests/test_roughcut.py (5) |
| Captions + bidi | editmind/captions.py | tests/test_captions.py (7) |
| Transcription | editmind/transcribe.py | tests/test_transcribe.py (3, real model) |
| Egyptian Arabic ASR | (fixture + test) | tests/test_arabic.py (2, real model) |
| Render + validation | editmind/render.py | tests/test_render.py (4) |
| Hardware report | editmind/hardware.py | tests/test_doctor.py (1) |
| CLI | editmind/cli.py | doctor/analyze/edit/render wired |

## Incomplete (honest gaps)

- Rough cut is silence-only: no repeated-take/false-start detection
  (needs transcript semantic similarity; Phase 2 router input).
- No audio enhancement (DeepFilterNet not integrated yet).
- Captions: SRT/VTT only, no ASS export, no word-by-word highlighting.
- No effect/visual skills beyond cut+captions+render.
- No asset acquisition yet (assets/ is an empty licensed-layout skeleton).

## Missing (per both specs)

- Skill registry/router/execution/composition/conflict infrastructure.
- Asset Librarian with license tracking and acquire commands.
- Reference-video analysis lab. Quality Inspector beyond render-drift.
- Learning engine, skill laboratory, coverage dashboard.
- GPU validation (sandbox is CPU-only; RTX 4050 untested).

## Risks / notes

- `editmind render` burns captions only when they were generated in the
  same `edit` run; standalone SRT burn path exists but is untested with
  user SRTs.
- whisper `tiny` Egyptian Arabic: 1 of 3 clips near-perfect, 1 wrong
  (tests/test_arabic.py header records measurements). Plan: `small`
  default on target machine.
- ffmpeg 4.4.2 in sandbox vs target machine's build may differ; NVENC
  path remains GPU-unvalidated.

## Preservation

No existing file was removed or rewritten incompatibly during Phase 2;
all 23 pre-existing tests still pass after every change.
