# Phase 3 verified acquisition plan (2026-11-28)

SoundX / TransitionX / MotionX / FusionX treated as his four collection
labels; sources proposed per group. Every number below was read live today
from the source's own API or page. Where a count needs an API key or a
download to verify, it is marked DRY-RUN and is NOT stated. No downloads
yet; this is the plan + dry-run design.

## TransitionX — verified today

| Field | Value |
|---|---|
| Source | https://github.com/gl-transitions/gl-transitions (transitions/ dir) |
| Real asset count | 54 GLSL transitions (GitHub contents API, 2026-11-28) |
| Download size | 172,853 bytes (sum of file sizes via API; ~1 GB git history NOT needed — fetch tarball or raw files) |
| Extracted size | = download (plain text GLSL) |
| Licence | MIT, except two transitions under BSD; per-file `// License:` header, missing header treated as MIT (repo README) |
| Commercial use | yes |
| AI-processing restrictions | none (MIT/BSD carry none) |
| Integration | GLSL `transition(vec2,vec4)` spec; render via ffmpeg `gltransition` filter (OpenGL) or headless GL. GPU-dependent: GPU-UNVALIDATED until run on his RTX 4050. Metadata parse (name/author/license/textures) is CPU-only and testable now. |
| Source URL | https://github.com/gl-transitions/gl-transitions/ |

## SoundX — verified today (GitHub packs) + proposed API source

| Pack | Count | Size | Licence | Commercial | Source |
|---|---|---|---|---|---|
| code4fukui/sound-cc0 | 9 audio files | 2.32 MB | Unlicense | yes | https://github.com/code4fukui/sound-cc0 |
| wyzowl/sfx-kit | 320 audio files (measured on disk) | 67.5 MB | CC0-1.0 | yes | https://github.com/wyzowl/sfx-kit |
| facebookincubator/Meta-open-sound | 1,583 audio files (measured on disk; earlier tree-API regex undercounted) | 136 MB | CC0-1.0 | yes | https://github.com/facebookincubator/Meta-open-sound |

Counts and sizes from each repo's git trees API today. No AI-processing
restrictions in Unlicense/CC0.
Proposed scale source: Freesound (per-sound CC0/CC-BY/CC-BY-NC, commercial
only for CC0+CC-BY, attribution captured per asset — licence terms verified
at https://freesound.org/help/faq/). Needs a free Freesound API key from the
user; counts/sizes are DRY-RUN until the adapter measures them.

## MotionX — proposed (licence verified, counts DRY-RUN)

| Source | Licence | Notes |
|---|---|---|
| Mixkit video templates + motion clips | Mixkit Free License per item type, commercial OK (verified https://mixkit.co/license/) | counts/sizes DRY-RUN via adapter |
| Pixabay motion graphics | Pixabay Content License (verified https://pixabay.com/service/license-summary/) | needs free API key; prohibited uses apply |

Note: Lottie JSON animations need a real renderer (rlottie/lottie-web);
integration cost flagged, no unlicensed scraper repo proposed
(Dezenix/lottie-animations is CC0 but is a 12 KB link list, not assets).

## FusionX — verified today (seed) + proposed

| Field | Value |
|---|---|
| Source | Clipabay light-leak pack: https://clipabay.com/free-light-leaks (downloaded: 12 MP4, 5.7 MB, CC0 1.0 LICENSE.txt in pack) |
| Real asset count | 12 overlays (their page) |
| Format/size | 1080p MP4; byte sizes DRY-RUN (page states no sizes) |
| Licence | CC0, commercial yes, no attribution (their licence FAQ on the same page) |
| AI-processing restrictions | none (CC0) |
| Integration | overlay via ffmpeg `blend=screen` — CPU-testable now |

DAEDAL light-leak pack (https://daedal.art/resources/light-leaks-and-burns-pack/)
fetched but its licence text was not on the page — held as UNVERIFIED, not proposed.

## Download profiles

| Profile | Contents | Budget |
|---|---|---|
| Starter | TransitionX (54 GLSL, 173 KB) + sound-cc0 (9, 2.3 MB) + Clipabay leaks (12 MP4) | < 100 MB |
| Professional | Starter + sfx-kit (183, 42.7 MB) + Meta-open-sound (119, ~21 MB) | < 500 MB |
| Mega | API-driven acquisition toward his 34,500-asset target (Freesound/Pixabay keys required) | approval per batch, never pushed to git |

## Adapter design (honest counts)

Every acquisition adapter dry-runs first: lists assets, records real byte
sizes (HTTP HEAD / API fields) and per-asset licence metadata into
assets/library/index.json (schema in assets/providers.json), and only then
downloads on approval. Reported counts always come from the dry-run record,
never from this document's proposals.

## Addendum: ChromaX composite background (Nov 28)
- footage/bg_city_timelapse_720p.webm, 7,978,675 bytes, 1280x720, 35.3s
  Licence: CC BY 3.0 (attribution: "Free Videos"), via Wikimedia Commons.
  Source: https://commons.wikimedia.org/wiki/File:City_Timelapse_-_Free_video.webm
  Use: real background plate for ChromaX composite validation (never pushed to git).
