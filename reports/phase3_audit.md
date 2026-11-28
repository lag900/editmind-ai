# Phase 3 audit — repo and catalog check (2026-11-28)

Scope: user's Phase 3 brief (Telegram 29414738-29414753): mega asset library,
acquisition adapters with per-asset licence metadata, procedural sound engine,
transition engine, ChromaX keying (primary), plugin architecture review,
node-based effects engine, effect families, CLI, download profiles, reports.

## What exists today (tested)

- Phase 1 pipeline: probe / silence detect / rough cut / transcribe / captions
  (Arabic bidi burn-in) / render. 43 tests pass.
- Phase 2 infrastructure: skill registry (500 canonical + 8 extensions),
  schema, router, dep resolver, engine, director, inspector, librarian
  (asset librarian is SKILL_906 extension, SPECIFIED only), coverage reports.
- 9 executable skills (6 UNIT_TESTED + 3 INTEGRATION_TESTED incl. extensions).

## Catalog coverage of Phase 3 domains

| Phase 3 need | Catalog home | Entries |
|---|---|---|
| ChromaX / keying | vfx | SKILL_281 Green Screen Removal, 282 Chroma Key, 283 Luma Key, 284 AI Background Removal, 285 Background Replacement, 286 Rotoscoping, 287 Object Masking, 288 Face Masking (all SPECIFIED) |
| Transition engine | transitions | SKILL_101..120 (20, all SPECIFIED) + creative_transitions_time 20 |
| Procedural sound | sound_design | SKILL_361..380 (20, all SPECIFIED) |
| Music | music_mixing | 20 SPECIFIED |
| Effects families | motion_graphics, color_grading, color_correction, educational_animation, data_visualization | 100 SPECIFIED |
| Asset use | broll (20), reference_style (20) | SPECIFIED |

No catalog entry covers asset ACQUISITION (download/adapters/licence
metadata) or the node-graph engine itself: those are infrastructure, like
the existing SKILL_9xx extensions. They will be built as extensions or
platform modules, not invented catalog entries.

## Gap list (Phase 3 build order per parent rules)

1. Provider registry research: licence-clear asset sources, per-asset
   licence metadata schema. NO downloads beyond an approved starter set;
   dry-run plan with sizes + licences first; assets never pushed to GitHub.
2. Asset acquisition adapters + local library index (extends librarian).
3. Transition engine (SKILL_101..120 have no GPU need for the basics;
   ffmpeg xfade covers 101-108, 114 CPU-side).
4. ChromaX traditional keying (SKILL_281/282/283/285): ffmpeg chromakey /
   colorkey + despill, tested on synthetic + legally usable footage (CPU-OK).
5. AI matting (SKILL_284/286): RVM / BackgroundMattingV2 — licence check,
   weights are multi-GB, needs parent sign-off; GPU unvalidated regardless.
6. Plugin architecture review: Natron (OpenFX), frei0r, MLT, gl-transitions —
   review only, licence + commit pin reported before installing anything;
   nothing installed globally.
7. Node-based effects engine + director integration.
8. CLI commands + download profiles (starter/professional/mega; 34,500 is a
   target, not inventory) + required reports.

## Constraints carried forward

- No fabricated counts/previews/metrics. GPU paths labeled GPU-unvalidated
  until benchmarked on the user's RTX 4050.
- Local-first: no paid APIs, no cloud upload.
