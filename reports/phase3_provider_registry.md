# Phase 3 provider registry research (2026-11-28)

Every claim below was checked against the provider's own licence page today.
Registry artifact: assets/providers.json (licence record schema + providers).

## Asset providers (verified)

| Provider | Media | Licence | Commercial | Attribution | Source |
|---|---|---|---|---|---|
| Pexels | video, image | Pexels License | yes | not required | https://www.pexels.com/license/ |
| Pixabay | video, image, audio, sfx, music | Pixabay Content License | yes (prohibited uses) | not required | https://pixabay.com/service/license-summary/ |
| Mixkit | video, music, sfx | per item type (Free vs Restricted) | yes for Free items | not required | https://mixkit.co/license/ |
| Poly Haven | texture, HDRI | CC0 | yes | not required | https://polyhaven.com/license |
| Freesound | sfx | per sound: CC0 / CC-BY-4.0 / CC-BY-NC-4.0 | CC0+CC-BY only | CC-BY(+NC) | https://freesound.org/help/faq/ |
| OpenGameArt | image, sfx, music | per asset: CC0/CC-BY/CC-BY-SA/GPL | yes, per terms | per asset | https://opengameart.org/content/faq |
| Free Music Archive | music | per track: CC variants / US PD / custom | per track | per track | https://freemusicarchive.org/Terms_of_Use |

Excluded by default: BBC Sound Effects (RemArc licence is
personal/educational/research only) — add only if the user accepts that
scope.

## Plugin / engine architecture review (review only, nothing installed)

| Project | Licence | Fit | Source |
|---|---|---|---|
| gl-transitions | MIT (2 transitions BSD) | GLSL transition spec; maps to transitions SKILL_101..120; needs GL context (GPU-unvalidated here) | https://github.com/gl-transitions/gl-transitions/ |
| frei0r | GPL (COPYING, v2 text) | C plugin API for video effects; usable via ffmpeg frei0r filter already installed? check; GPL affects distribution, not local use | https://github.com/dyne/frei0r/blob/master/COPYING |
| MLT | framework LGPLv2.1, melt GPLv2, modules vary | full timeline engine; could host node graph | https://mltframework.org/docs/copyrightpolicy/ |
| Natron (OpenFX host) | GPLv2+ | reference for OpenFX node-graph host; GPL means study/interop, not vendoring | https://github.com/NatronGitHub/Natron (LICENSE_SHORT.txt) |
| Robust Video Matting | GPL-3.0 (code) | AI matting SKILL_284; GPL-3 code cannot be vendored into a non-GPL project; run as separate process if used; weights need separate licence check | https://github.com/PeterL1n/RobustVideoMatting/ |
| BackgroundMattingV2 | MIT | AI matting alternative; cleanest licence of the matting options | https://github.com/PeterL1n/BackgroundMattingV2/blob/master/LICENSE |

Plugin verdict for the report to parent: BackgroundMattingV2 (MIT) is the
preferred AI-matting base; RVM is GPL-3.0 and stays external-process only.
gl-transitions is the right transition-spec adoption target. frei0r/MLT/
Natron are architecture references; install nothing without parent sign-off
with commit pins.

## Next (awaiting direction)

- Dry-run starter acquisition plan (sizes + licences per batch) for approval
  before any download. Assets live under assets/library/ (gitignored).
- ChromaX traditional keying (SKILL_281/282) on synthetic footage: CPU-testable,
  no downloads needed. Can start immediately.
