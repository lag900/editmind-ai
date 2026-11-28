# External skills: sources and licenses (Phase 6)

Knowledge files copied verbatim into this tree. Ideas were extracted from
the rest; nothing else was copied. No code from any external repo runs in
the production pipeline without a measured test first.

## Copied (with license)

| Directory | Source repo | License |
|---|---|---|
| editing-videos/ | https://github.com/kmilo93sd/agent-video-editor | MIT (text) |
| audio-ducking/ | https://github.com/vidmoat/skills | CC-BY-4.0 (text), Apache-2.0 (scripts; no scripts copied) |
| caption-styling/ | https://github.com/vidmoat/skills | CC-BY-4.0 (text) |
| analyze-video-editing/ | https://github.com/gitethanwoo/video-editing | MIT |

Attribution: editing-videos by kmilo93sd; audio-ducking and
caption-styling by vidmoat (vidmoat/skills); analyze-video-editing
references by gitethanwoo.

## Round 2 (Phase 6 continuation) — ideas only, no code copied

Reviewed commit hashes in docs/phase6_continuation_review.md.
- kajisho5/sound-design-skill (MIT, e876708): cue-sheet spacing, stinger peak-at, loop seam-check.
- theatlasteam/motion-design-skill (MIT, 2610180): deterministic paint(seconds) export doctrine.
- frankxai/awesome-motion-design-agent-skills (CC0, 43da953): curation criteria.
- Marin-Kitagawa/agent-skills (no license, ee832f82392a): motion vocabulary names only.
- sfxmint/sfxmint-mcp, FantasyClouds/sound-effects, remotion-dev/skills,
  gl-transitions, frei0r, mlt: reviewed and skipped (see review doc).

## Sound library (CC0, imported)

assets/library/soundx/kmilo-cc0/: 110 CC0 sound files from kmilo93sd/agent-video-editor
(commit 8e32c0aff64c). Per-file provenance and licence texts:
assets/library/soundx/kmilo-cc0/LICENSES.md. 12 music/ambience files skipped to
stay under the 500MB asset cap.
