# Implementation Roadmap

Phase status as of 2026-11-28. "Done" means working code with passing
tests, per the spec's acceptance rules.

## Phase 0 - Research and Editing Intelligence [mostly done]

- [x] Verify open-source landscape (33 projects, live GitHub API + web)
- [x] Architecture document (docs/ARCHITECTURE.md)
- [x] Hardware and model plan (docs/HARDWARE_PLAN.md, GPU-unvalidated labels)
- [x] Initial editing grammar with confidence labels (research/editing_grammar.json)
- [x] Research report v0.1 separating verified/hypothesis/design
- [x] Smallest end-to-end pipeline identified AND built (Phase 1 core below)
- [ ] Reference-analysis lab (needs Phase 4 ingestion; legal sourcing plan for ~40 videos)
- [ ] Remaining rule files (pacing, transitions, sound, captions, color,
      retention, quality rubric, style profiles, director prompt) - promoted
      from editing_grammar.json once reference data exists
- [ ] `editmind doctor` benchmarked on the target RTX 4050 machine

## Phase 1 - Functional Core [core done]

- [x] Video ingestion/probing (media.py)
- [x] Speech recognition with word timestamps (transcribe.py, faster-whisper)
- [x] Silence detection (silence.py)
- [x] Intelligent rough cut with padding + justification (roughcut.py)
- [x] Caption generation remapped through cuts, SRT/VTT (captions.py)
- [x] Timeline JSON, non-destructive, round-trippable (timeline.py)
- [x] MP4 export with validation (render.py)
- [x] 21 real tests incl. actual transcription and render inspection
- [ ] Egyptian Arabic test sample + scenario test 29-B (BLOCKED on sourcing licensed audio)
- [ ] Arabic burn-in (libass RTL/shaping) visual test
- [ ] Audio enhancement stage (DeepFilterNet candidate)
- [ ] ffmpeg/NVENC benchmark on target machine

## Phase 2 - Creative Editing [not started]

Local LLM via llama.cpp/Ollama; Content Understanding (topics, concepts);
semantic repeat-take removal; asset library acquisition with license
tracking (assets/ skeleton exists); contextual B-roll; smart zoom;
transitions; sound effects.

## Phase 3 - Motion Graphics [not started]

Manim integration; educational diagram generators (HashMap, arrays,
binary search, API flow) from structured data; typography system.

## Phase 4 - Studio [not started]

Timeline editor UI (FastAPI + React); reference-video analysis lab;
AI critique loop; style learning; natural-language editing (Egyptian
Arabic + English).

## Phase 5 - Optimization [not started]

GPU benchmarks; render caching; long-video chunking; packaging.
