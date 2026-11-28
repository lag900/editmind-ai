# Phase 7 — scene direction (his 31471774 message)

Goal: the video's visual composition switches with what is being said —
person → full-screen animation scene → person — instead of chips over the
talking head for everything.

## Composition states

- PERSON: talking head + captions (+ occasional chip, punch-in).
- FULL_SCENE: a full-screen animated composition replaces the footage for
  the span of a semantic segment; the voice continues underneath.
  Kinds: code_editor (animated typing, from the anchor-timed token engine),
  diagram (animated SVG illustration of the spoken concept), kinetic_type.

Director rule (generic, no per-video content): a segment becomes FULL_SCENE
when it carries an explainable payload (2+ anchored Latin/CS terms, a
definition with a marker, or a statistic); PERSON when it is narrative.
Streak control: never two FULL_SCENE segments back to back over 12s without
returning to PERSON (attention rhythm, adopted from pacing tables).

## Sound

- One music bed per video section, calm feeling for teaching content,
  sidechain-ducked 12-24dB under speech (SoundX ducking envelope),
  -14 LUFS / <=-1 dBTP master gate (loudnorm 2-pass, measured: current mix
  is -31.3 LUFS / -7 dBTP).
- SFX rules unchanged (transient 2-4 frames before the visual).

## Assets (5GB budget, per-file licence verification)

- Kenney UI/icon packs (CC0) for icons and UI glyphs.
- game-icons.net (CC-BY 3.0/4.0) with attribution tracking in ATTRIBUTION.md.
- Lottie: only files with a verified permissive licence; playback via local
  renderer or conversion to procedural animation (no external service).
- B-roll / contextual images: CC0 only, verified per file, never his footage.

## Validation

Same discipline: rendered frames eyeballed at 1:1 crops per cue, manifest
carries every element with licence, production validation on the final video.
