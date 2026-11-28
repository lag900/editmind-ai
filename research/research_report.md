# EditMind AI Research Report (Phase 0)

Version 0.1, 2026-11-28. Every claim is labeled:

- **[VERIFIED]** - checked against the linked source on the date shown.
- **[OBSERVATION]** - measured by us from running code/media.
- **[HYPOTHESIS]** - proposed rule pending validation by reference-video
  analysis (spec section 4) or on-device benchmarks.
- **[DESIGN]** - our architectural decision, justified below.

## 1. What Phase 0 established

1. The open-source substrate for a local-first editing studio exists and is
   healthy: 33 candidate projects verified live via the GitHub API
   (license, maintenance, stars, archival status), see
   `OPEN_SOURCE_EVALUATION.md`. **[VERIFIED 2026-11-28]**
2. The smallest real end-to-end pipeline (probe, silence detection,
   rough cut, transcript, remapped captions, validated render) is built
   and passes 21 tests on real rendered media, including a real
   faster-whisper transcription of licensed speech audio.
   **[OBSERVATION 2026-11-28, test suite]**
3. Egyptian Arabic ASR is a known accuracy risk, not a solved problem:
   dialectal Arabic benchmarks (Casablanca, arXiv:2410.04527)
   **[VERIFIED 2026-11-28, source found]** and community fine-tunes
   (dev-ahmedhany/whisper-arabic-dialects, which itself corrected inflated
   numbers after test-set contamination) **[VERIFIED 2026-11-28]** both
   show dialect WER far above MSA/English. Consequence: scenario test 29-B
   is mandatory before claiming Arabic support, and cut decisions must
   never depend solely on transcript confidence for Arabic.

## 2. Editing schools: research program status

The spec names 8 creators plus 12 research candidates. Verified findings
so far, and what remains reference-lab work:

### 3Blue1Brown / Manim **[VERIFIED 2026-11-28]**
Manim Community is MIT-licensed, very actively maintained (43k stars,
pushed within a day of verification), and is the same class of tool
3Blue1Brown's own workflow is built on. Progressive explanation via
animated construction is directly reproducible locally. **Design
consequence:** Phase 3's educational-animation engine targets Manim-style
deterministic scenes (arrays, HashMaps, binary search boundaries) driven
by structured data, never freeform model output.

### Auto-cut / silence removal prior art **[VERIFIED 2026-11-28]**
auto-editor (Unlicense, 6.2k stars, actively maintained) validates the
core Phase 1 pattern: silence-based automatic cutting exported to NLE
timelines. Our rough-cut engine implements the same measured-silence
foundation independently, adding justification fields, padding-based cut
safety, and source-to-output mapping for captions.

### Fast technical storytelling (Fireship-style) **[HYPOTHESIS]**
High information density with frequent visual resets (code highlight,
meme insert, terminology card) is claimed to support retention for
developer audiences. Unverified by us; the reference lab (spec section 4)
must measure cut frequency, overlay density, and on-screen duration
distributions before any pacing rule is promoted from hypothesis.

### Story-first restraint (Hayden Hillier-Smith-style) **[HYPOTHESIS]**
"Intentional silence" and restraint during key explanations conflict
naively with aggressive silence removal. **Design consequence:** our
rough-cut engine already encodes this as a hard rule, not a style: only
measured silences above a configurable threshold are cut, short pauses
are untouchable, and confidence-gated review flags are planned. The
retention engine (spec section 12) must treat "do nothing" as a valid,
scored editorial action.

### Remaining creators (Ali Abdaal, MKBHD, Johnny Harris, Daniel Schiffer,
MagnatesMedia, and the 12 additional candidates) **[HYPOTHESIS]**
No claims recorded yet. They enter the reference-analysis lab backlog;
each becomes measurable features (zoom/punch-in frequency, B-roll ratio,
typography placement, sound-effect categories) only after the lab's
analysis pipeline exists (Phase 4). We will not write style rules from
memory or vibes.

## 3. Confirmed risks

1. **Arabic caption rendering** - VALIDATED 2026-11-28 by frame inspection:
   pure Arabic renders correctly (shaping + RTL) via libass + Noto Naskh
   Arabic; MIXED Arabic-Latin lines render with wrong (LTR) paragraph
   direction unless wrapped in RLE..PDF. RLM does not fix it.
   `captions.wrap_for_burn()` encodes the fix; stored SRT keeps original
   text, only burn-in text is wrapped. **[OBSERVATION]**
2. **Demucs is archived upstream** **[VERIFIED 2026-11-28]** - vocal/music
   separation needs a maintained alternative or an accepted pin.
3. **6 GB VRAM forces sequential model loading** **[DESIGN]** - enforced
   in the orchestrator plan (docs/ARCHITECTURE.md).
4. **WhisperX/pyannote gating** **[VERIFIED 2026-11-28]** - diarization
   deferred; speaker turns (spec section 9) initially single-speaker only.

## 4. Immediate next research tasks

1. Source a licensed Egyptian Arabic speech sample for scenario 29-B.
2. ~~libass Arabic burn-in render test~~ DONE 2026-11-28 (see risk 1).
3. Reference-lab ingestion design: legal sources for ~40 reference videos
   (user-provided footage first; spec section 4).
4. Benchmark faster-whisper `small` vs `large-v3` CPU latency to size
   expectations before the target-GPU run.
