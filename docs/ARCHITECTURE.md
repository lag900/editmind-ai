# EditMind AI Architecture

Status: v0.1, 2026-11-28. Describes the built Phase 1 core and the target
multi-agent design (spec section 8). Components marked **[built]** have
working, tested code. Everything else is a design commitment, not an
implementation claim.

## Data flow (Phase 1, built)

```
raw video
  │  probe (ffprobe)                       [built: editmind/media.py]
  ▼
media info ──► silence detection (ffmpeg silencedetect)
  │                                          [built: editmind/silence.py]
  ▼
rough-cut engine ──► Timeline JSON (non-destructive, source-referenced)
  │                    [built: editmind/roughcut.py, editmind/timeline.py]
  ├─► captions: transcript (faster-whisper, word timestamps)
  │     remapped source→output through the timeline
  │     [built: editmind/transcribe.py, editmind/captions.py]
  ▼
renderer (ffmpeg trim/concat, libx264; NVENC offered, GPU-unvalidated)
       [built: editmind/render.py] ──► validated MP4 (ffprobe re-check)
```

Design rules already enforced in code:

- **Non-destructive.** A Timeline only references source time ranges; the
  original file is never modified. Timeline JSON is the single interchange
  between the planning layer and rendering (spec section 21).
- **Measured, not guessed.** Silence is a signal measurement. Every clip
  carries a `justification` string and confidence.
- **Cut safety by construction.** Cuts land inside measured silence via
  padding; tests assert no boundary falls inside speech.
- **Honest degradation.** Missing model → loud error, never a fake
  transcript. Missing speech fixture → skipped test, never a canned result.

## Target: agents over one orchestrator (Phase 2+)

Spec section 8's agents map onto pipeline stages. Agents are *logical*
roles sharing sequentially-loaded local models (VRAM budget, see
docs/HARDWARE_PLAN.md):

| Agent (spec)              | Stage                        | Status |
|---------------------------|------------------------------|--------|
| Content Understanding     | transcript → topics/intent   | transcript [built]; topics planned |
| AI Director               | style profile → edit plan    | planned (consumes research/editing_grammar.json) |
| Story Editor              | rough cut, repeats           | silence-based cut [built]; semantic repeats planned |
| Visual Director           | layout/B-roll decisions      | planned |
| Motion Designer           | procedural animation (Manim) | planned (Phase 3) |
| Sound Engineer            | enhance speech, SFX, ducking | planned (DeepFilterNet candidate, see evaluation) |
| Asset Librarian           | licensed asset library       | assets/ layout [built]; acquisition planned |
| Colorist                  | consistency analysis         | planned |
| Timeline Engineer         | decisions → Timeline JSON    | [built] as timeline.py |
| Quality Inspector         | rubric checks on output      | render validation [built]; rubric planned |
| Personalization Agent     | preference memory            | planned (Phase 4) |
| Research Agent            | this research lab            | research/ [in progress] |

Orchestration: sequential model loading with explicit GPU memory release
between stages; CPU fallback per stage; resumable, disk-cached intermediates
(transcript JSON, silence map, timeline JSON are all plain files already).

## Rendering infrastructure

FFmpeg is the only media backend. trim/concat re-encode today; planned:
proxy rendering, chunked long-video processing, render caching keyed by
clip+params hash, OpenTimelineIO export once a second tool needs the
timeline (spec section 21 "investigate OTIO interoperability"; OTIO is
Apache-2.0, verified, see research/OPEN_SOURCE_EVALUATION.md).

## Validation boundary

The AI planning layer (future LLM-backed Director) may only emit Timeline
JSON that passes schema validation; the renderer never accepts free-form
model commands (spec sections 13, 30). `timeline.py` is that boundary.
