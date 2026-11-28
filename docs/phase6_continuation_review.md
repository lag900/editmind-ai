# Phase 6 Continuation — external review round 2

All sources reviewed BEFORE any install/run (user rule). Each reviewed source is
pinned to the exact commit hash read. Guardrails unchanged: no external services,
no footage/transcripts leave the machine, every timeline element renders with
manifest proof, assets stay under 500MB, unclear licences are ideas-only.

## 4. Sound-effect skills

| Repo | Size | Licence | Commit reviewed | Verdict |
| --- | --- | --- | --- | --- |
| kmilo93sd/agent-video-editor (`sfx/`) | 122 files | CC0 1.0 (files traced: Kenney/OpenGameArt/generated) | 8e32c0aff64c | **IMPORTED** all 128 files → `assets/library/soundx/kmilo-cc0/` (first 110, then the 15 music + 3 ambience beds on 2026-11-28 after he raised the asset budget to 5GB; the 3 tracks with unrecorded notices were re-verified CC0 live on OpenGameArt before import) |
| kajisho5/sound-design-skill | 645KB | MIT | e876708 | **ADOPTED knowledge**: cue-sheet discipline (min-spacing, min-reuse-spacing, character tags), stinger *peak-at* timing (our 2-4-frames-early rule generalised: stinger starts `peak_at` before the cut so the peak lands ON the cut), loop-bed seam-check. No engine code run |
| FantasyClouds/sound-effects | 15KB | MIT | fb4ae3c | **SKIP** — downloader for external SFX sites (Mixkit/Freesound/Pixabay). Conflicts with our verified-local-library rule; no code run |
| sfxmint/sfxmint-mcp | 1.8MB | CC0 | 047233d | **SKIP** — requires an MCP server; ideas noted only (skill routing by task category) |

## 5. Transitions

| Repo | Size | Licence | Commit reviewed | Verdict |
| --- | --- | --- | --- | --- |
| remotion-dev/skills | 680KB | none in repo | a3f4098 | **SKIP as dependency** (React/Remotion stack would replace our engines; unlicensed) |
| Marin-Kitagawa/agent-skills (motion vocab) | 44MB | none | ee832f82392a | **ADOPTED vocabulary** (names/taxonomy only — text is not executable): drift/parallax/jitter/settle/wipe/clip families; jitter = malfunction accent only; settle = damped overshoot return (matches our damped punch-in); lifecycle entrance→emphasis→exit |
| gl-transitions/gl-transitions | ~1GB | mixed/none | e7140d3c7d01 | **SKIP** — GLSL transitions need a GL pipeline; our TransitionX is ffmpeg-xfade-based. Style references only |
| dyne/frei0r | — | GPL-2.0 | c6a38df84ae0 | **SKIP** (GPL plugin API, C engine); ffmpeg may expose frei0r filters but no need found |
| mltframework/mlt | — | LGPL-2.1 | c2eb23979eac | **SKIP** — full framework duplicate of our ffmpeg pipeline |

## 6. Motion graphics (highest creative priority)

| Repo | Size | Licence | Commit reviewed | Verdict |
| --- | --- | --- | --- | --- |
| VisualxIntelligence/motion-tools-and-skills | 25MB | MIT | 0d00fd179880 | **ADOPTED doctrine** (previous round): anticipation 2-4f, follow-through 4-8f, reveals 15-25f ease-out, 120-150% overshoot, one-object-shape-change > fades, holds need micro-life, stagger by a beat, deterministic frame-exact render, load fonts before first frame |
| theatlasteam/motion-design-skill | 754KB | MIT | 2610180 | **ADOPTED doctrine**: deterministic `paint(seconds)` — never export a wall-clock animation loop (matches our fps-exact chunk rendering); controls expose `setValue` (physical) vs `renderAt` (deterministic). HTML examples not adopted (no browser engine in pipeline) |
| frankxai/awesome-motion-design-agent-skills | 4.4MB | CC0 | 43da953 | **ADOPTED curation criteria** (prefer official sources, clear licences, when/why/agent-fit/risk per tool — mirrors our review table); list content not installed |
| remotion-dev/skills (`remotion-captions` etc.) | 680KB | none | a3f4098 | **SKIP** (Remotion-specific plumbing; our pipeline is PIL/ffmpeg) |

Adopted doctrine is now live in the engines: code-assembly card with damped
settle + ghost states + word-anchored token reveals (ChromaX/CodeCardX),
stinger/shift rules in creative_render.py (SFX 2-4 frames before the visual),
caption hard-cut rule (no fades on caption windows).

## 7-9. Security, integration, validation

- Every entry above records the reviewed commit hash; nothing executed before review.
- Knowledge files (`skills/external/*.md`) feed the director's decisions
  (progressive disclosure); no external service is contacted at runtime.
- Production validation of the adopted rules happens on the rendered output:
  gate checks + frame eyeballing at true zoom before any render is reported clean.
