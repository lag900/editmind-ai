# Phase 6 — External professional skills: review and integration

Date: 2026-11-28. Reviewer: EditMind build agent. Scope: the 16 repos from
the Phase 6 brief. Rule applied throughout: knowledge and judgment rules
are adopted; external code runs only after a measured test; current ASR
models are not replaced without measured evidence; nothing leaves the
machine.

## Verdict per repo

### Adopted (knowledge files copied into skills/external/, license OK)

1. **kmilo93sd/agent-video-editor** (MIT) — the strongest find. Sourced
   editorial numbers ([official]/[study]/[creator]/[house] tagged), a
   talking-head recipe that maps 1:1 onto our production content, an SFX
   discipline table, and LUFS math. Adopted: SKILL + pacing-and-cuts +
   graphics-and-text + audio-and-sfx + hook-and-retention + talking-head
   and shorts recipes.
2. **vidmoat/skills** (Apache-2.0 repo; skill text CC-BY-4.0) — adopted
   audio-ducking (envelope timings, sidechain parameters, anti-pumping
   rules) and caption-styling (cue duration/gap/position defaults).
3. **gitethanwoo/video-editing** (MIT) — adopted the analyze-video-editing
   references: editorial vocabulary + audio/timing analysis with evidence
   discipline. This is the "reverse-engineer a reference video" knowledge
   the brief asks for.

### Reviewed, ideas noted, nothing copied

4. **kajisho5/transcription-skill** (MIT) — mature local-ASR CLI. Ideas
   adopted into the Hybrid ASR roadmap (below): decoder vocabulary
   prompting (`--initial-prompt` with technical terms picked from
   programme/slides text), a corrections file with `raw_text` preserved
   and per-replacement provenance (matches our original/corrected
   separation rule), stable-ts script alignment that REPORTS unaligned
   lines/words instead of inventing times (matches "never delete useful
   speech"), confidence = exp(avg_logprob) used comparatively to flag
   doubtful segments, chunk-resume for long media. Not vendored: our
   whisper.cpp/drone-v4 pipeline already covers the engine layer.
5. **kajisho5/ffmpeg-skill** (MIT, 137MB with fixtures) — disciplined
   ffmpeg automation (probe -> dry-run -> run -> check -> verify -> look).
   Its "look at the pixels after any picture change" rule already matches
   our gate discipline. Candidate to vendor LATER for silence detection
   and loudness tooling, after a measured comparison with our executor.
6. **kajisho5/audio-production-skill** (MIT) — typed audio operation
   graph (normalize, duck, automix, stems) with measured outputs and
   provenance. Same ecosystem as above. Idea adopted: loudness versions
   are always MEASURED per delivery target, never assumed.
7. **timelapsetech/mediaskills** (MIT) — frame-accurate boundary
   refinement (exclusive-end SMPTE, refine cues to source frames,
   completeness audit against a textless duplicate). Useful QC pattern
   for caption timing audits; their forced-narrative tool is about
   reading burned-in captions, not ASR, so not adopted as an ASR tool.
8. **iamaanahmad/agents-video-editing-skills** (MIT) — audio-mixing and
   captions SKILLs. Numbers (-14 LUFS master, music 15-25 dB under voice)
   agree with kmilo/vidmoat; nothing new beyond them. Not copied.
9. **zhangdah/Video-Editing-Skills** (no license file) — workflow and
   vocal-boost notes. No license, nothing unique. Skipped.

### Skipped (with reasons)

10. **Rajbharti06/Ultimate-Video-Editing-Skills** (no license) — unsourced
    numbers that conflict with the sourced ones (e.g. its own cut-frequency
    table); basic ffmpeg snippets we already exceed. No license.
11. **OpenMontageInc/OpenMontage** (AGPL-3.0) — cloud/AI-generation
    pipelines (avatar video, asset generation services). Conflicts with
    local-first; AGPL incompatible with copying code. Read-only review.
12. **darknoon/audio-skills** (no license) — a thin whisper.cpp wrapper;
    we already drive whisper.cpp directly. No license.
13. **Agent-Lumi/audio-transcription-whisper** (MIT) — minimal
    faster-whisper wrapper; nothing beyond our pipeline.
14. **claude-world/claude-agent speech-to-text** (MIT) — minimal local
    Whisper wrapper; nothing beyond our pipeline.
15. **mtsbatalha/antigravity-skills audio-transcriber** (MIT) —
    meeting-minutes oriented faster-whisper wrapper; nothing for dialect
    ASR, word timings or alignment beyond what we have.

## What changes in EditMind (adopted rules -> modules)

Immediate (feeding the Phase 5B creative scenes work):

- **Graphics anchoring** (kmilo graphics-and-text, [house]): a card enters
  at most 0.5 s before the word that introduces it, shows content within
  1 s, each element enters <= 0.6 s after the voice names it, stays ~1.2 s
  after its last phrase. -> creative_director card timing + typex reveal
  states. Our current cards already enter on the word; the 0.6 s per
  element rule now governs kinetic-word staggering.
- **Text duration floor**: max(1.5 s; words x 0.33 s + 0.5 s) (BBC-derived)
  -> term chips and any on-screen text minimum hold.
- **Punch-in spacing**: zooms motivated by speech, one at a time, 5-7 s
  apart [Envision, creator]; 110-120% alternating on jump cuts to soften
  them [creator practice]. -> creative_director camera plan (currently one
  punch per video).
- **SFX discipline** (kmilo audio-and-sfx): one effect per on-screen
  event, transient placed 2-4 FRAMES BEFORE the visual change, 12-24 dB
  under the voice, computed gain from measured LUFS (formula included),
  never on every element. -> soundx event placement (currently at the
  event, will shift -0.1 s) and gain.
- **Cut quality** (kmilo pacing-and-cuts + talking-head): every cut
  removes dead time, changes information or follows action; never mid-word
  or mid-gesture; gaps between phrases 200-400 ms (never zero); jump cuts
  softened by alternating framing. -> smartcutx pacing gate (already
  rejects rushing cuts and keeps breaths; the mid-gesture rule is new).
- **Ducking envelope** (vidmoat): ramp down 150 ms ending AT the first
  syllable, hold 200 ms after the last word, ramp up 500 ms, stay ducked
  through pauses shorter than ~0.85 s (anti-pumping); depth 10 dB (6-12);
  sidechain fallback ratio 4, attack 30-80 ms, release 250-700 ms.
  -> soundx, the moment a music bed is added.
- **Caption timing defaults** (vidmoat): cue >= 1 s and <= 6 s, gaps 0 or
  >= 2 frames (never 1 frame), single accent colour for karaoke highlight,
  bottom position above the platform UI on vertical.
  -> captions.py cue merging (min-duration merge pass) — our 20-frame
  floor already matches.
- **Master loudness**: -14 LUFS integrated, true peak <= -1 dBTP for
  YouTube; measured per delivery, never assumed. -> render pipeline final
  loudness check (currently no loudness gate: ADD).
- **Editorial analysis vocabulary** (gitethanwoo) + audio-as-parallel-
  structure (beat relationships, J/L cuts, evidence discipline) ->
  reference-video analysis tooling when we build it.

Hybrid ASR roadmap (from kajisho5/transcription-skill ideas, no model
replacement):

1. Quality mode: forced alignment on his RTX 4050 via stable-ts or
   WhisperX (both local) using drone-v4's text — replaces the current
   small-timings inheritance. UNVALIDATED until his run, per his
   condition.
2. Decoder vocabulary prompting for English technical terms (Python,
   parameters, return...) to kill the "bison/cosine" class at decode
   time. Must be measured against the current pipeline before adoption.
3. Corrections file with raw_text preserved + per-fix provenance (formalizes
   his "keep original and corrected separate" rule).
4. Fast mode: flag doubtful segments by exp(avg_logprob) comparison and
   route them to review (his "review of doubtful segments").
5. Silence-hallucination guard: report unaligned/unspoken spans, never
   invent times or drop speech (already our dels-audit rule; their
   alignment.unaligned_lines pattern formalizes it).

## Explicitly NOT done

- No external code in the pipeline (all engines unchanged).
- No assets downloaded (the 128-file CC0 sound library in
  kmilo93sd/agent-video-editor/library/ is a candidate ADD later: CC0,
  LUFS-measured, categorized — needs his approval for ~50MB and a spot
  check against our existing soundx kit).
- No ASR model replaced or added (WhisperX/stable-ts are his-GPU work,
  unvalidated).
- OpenMontage untouched beyond reading (AGPL + cloud).
