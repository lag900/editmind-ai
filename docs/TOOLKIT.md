# Local editing toolkit

## Start

```
python -m editmind.toolkit_ui
python -m editmind.toolkit catalog
```

The UI listens only on http://127.0.0.1:8765 and uses the same functions as the
CLI. Enter a local source path, choose an action, check its settings, then Run.
No media uploads. The service must stay running for jobs and local playback.
Refresh recovers the latest job and its settings while this server stays running, including completed playback. The Recover button retries after a connection interruption. Inputs lock during work so they cannot misrepresent the running request. No restart persistence, cancellation or remaining-time estimate. Recovery leaves output blank so a later run gets a new path rather than replacing an existing file.
For a smaller install see [TOOLKIT_LIGHT_INSTALL.md](TOOLKIT_LIGHT_INSTALL.md).

## Implemented inventory

There are **74 actions: 18 base/utility/temporal actions, 54 move recipes and 2 chained presets (recipes of existing tools, not new effects)**.
The transition action separately offers **25 FFmpeg xfade built-ins plus 13
authored compositions (38 choices)**. These are not 200 distinct working effects.
Parameter changes, placements and presets are not counted as new effects.
Three HyperFrames scene templates remain a separate backend.

### Audio review

`audio-waveform` exports a 1600x450 PNG peak envelope from the first audio stream, downmixed to mono. Limited to10minutes; extract a shorter range first for larger sources. Opposite-phase channels can cancel. Amplitude is not a speech, safe-silence or loudness assessment.

```
python -m editmind.toolkit audio-waveform input.mp4 waveform.png
python -m editmind.toolkit move audio-duck input.mp4 dipped.mp4 --start 1 --duration 2 --intensity 1
```

### Preview exports

- `export-gif`: silent looping GIF excerpt,0.2-8s,12fps,maximum480px per side, reduced palette. Repeats indefinitely. Not a full-quality video export. No audio or metadata preservation promise.
- `mute-audio`: copy the first video stream without audio/subtitle/data streams. Original stays unchanged; removed audio cannot be recovered from this output alone.

```
python -m editmind.toolkit export-gif input.mp4 preview.gif --start 1 --duration 2
python -m editmind.toolkit mute-audio input.mp4 silent.mp4
```

### Delivery actions

- `portrait-backdrop`: 720x1280 canvas with the whole foreground fitted centrally over an enlarged, cropped, blurred duplicate. Source audio unchanged. Not automatic subject tracking or a platform-safe-area guarantee.
- `fade-edges`: picture fades from/to black and audio fades from/to silence at each clip edge, up to 0.4s (one third of duration for shorter clips). Keeps duration but re-encodes audio when present. Can hide speech near edges. Not speech-aware and not audio repair.

```
python -m editmind.toolkit portrait-backdrop input.mp4 portrait.mp4
python -m editmind.toolkit fade-edges input.mp4 faded.mp4
```

### Move recipes

| Action | Behavior and limits |
|---|---|
| `letterbox-pulse` | 30fps top/bottom black masks animate over image, at most10s interval,3-24% height each at peak depending on intensity. Covers content, no squeeze or true widescreen export. |
| `ink-map` | Maps luminance from black to supplied RGB ink at peak. Discards natural colors, can darken faces. Not a LUT import, film emulation or correction. |
| `defocus-pulse` | 30fps Gaussian blur radius animates across whole image, .2-10s. Not autofocus, depth-aware bokeh or privacy protection. |
| `vignette-pulse` | Centered edge-shading strength eases in/out, .2-10s. Can hide edge faces/content. No subject tracking or exposure repair. |
| `color-isolate` | Supplied RGB color range stays colored at peak while other colors become gray. Similar clothes/objects remain colored too. No subject selection/tracking. |
| `emboss-relief` | Directional luminance convolution plus gray offset gives artificial raised edges. Loses color, can clip edges. Not depth/detail recovery. |
| `luma-grain` | Seeded temporal luma noise with chroma noise off. Can be conspicuous at high intensity; adds encoding cost. Not recovered detail or physical film simulation. |
| `highlight-bloom` | Thresholded RGB highlights blurred/added back as glow. Can clip highlights and wash skin. Not exposure repair, optical lens simulation or HDR. |
| `edge-wire` | Monochrome edge wires on black at peak, intentionally loses face/texture detail. Often very dark. Not a drawing model or anonymity protection. |
| `mirror-quad` | Four complete fitted copies mirrored in quadrants. Entry/exit crossblends visibly double faces; peak repeats/upends scene. Manual abstraction, not talking-head polish. |
| `beat-zoom` | Center zoom driven by RMS loudness of the first audio stream measured locally in the interval (attack 40 ms, release 140 ms; 95th percentile = full zoom, 10% per intensity unit). Follows loudness only, not beats/words/speaker; noise or music drives it too. Crops edges. Works on the rotated frame FFmpeg filters (90/270 display rotation checked on a real clip); crops uniformly, so display aspect is kept for non-square pixels. Refuses audio below -55 dBFS. |
| `beat-shake` | Camera shake whose size follows the same local RMS loudness envelope as `beat-zoom`: zoom up to 14% per intensity unit with seeded random offsets that stay inside the zoom margin, so no black edges. Follows loudness only, not beats/words/speaker; noise or music drives it too. Rotated (90/270) input checked; crops uniformly, so display aspect is kept. Refuses audio below -55 dBFS. |
| `beat-glow` | Brightness (up to +0.12 per intensity unit) and saturation (up to +35%) follow the same local RMS loudness envelope as `beat-zoom`, via FFmpeg `eq`. Follows loudness only, not beats/words/speaker; noise or music drives it too. Highlights can clip. Refuses audio below -55 dBFS. |
| `beat-split` | Red and blue planes shift apart horizontally by up to 1.2% of width per intensity unit, following the same local RMS loudness envelope as `beat-zoom`, via `rgbashift`. Follows loudness only, not beats/words/speaker; noise or music drives it too. Colour fringes at edges. Refuses audio below -55 dBFS. |
| `jump-punch` | Hard, uneased center crop-in (15% per intensity unit) for the interval, the framing change of a jump cut. No footage is removed, so it is not a real jump cut. Rotated (90/270) input checked; crops uniformly, so display aspect is kept. |
| `reaction-split` | Two clips stacked (first on top) with a 4px white divider; output is twice the first clip height. Audio is both clips summed at full level then limited, no ducking or choice of one. Both clips need audio. Fitted, not cropped, so other aspects get bars. Output stops at the shorter clip, so joining 5s to 3s gives 3s. |
| `pip-frame` | Second clip as a static 30% inset with white border and soft shadow for the interval; first clip audio only. Covers part of the picture; no tracking or masking. Second clip plays from its start at the interval start. |
| `audio-visualizer` | White centre-line waveform strip along the bottom during the interval, drawn from the first audio stream with display-only level normalisation (output audio unchanged). Screen-blended, so bright backgrounds hide it; shows noise too; not beat or speech detection. Needs audio. |
| `shear-pulse` | Rows lean sideways (top one way, bottom the other, up to 4% of width per side per intensity unit), eased in/out. Edges clamp; not a rolling-shutter simulation. |
| `ghost-zoom` | Enlarged center-cropped copy (8% larger per intensity unit) fades over the original, 55% at peak. Faces show a double outline; not a true zoom. |
| `echo-pulse` | Two soft repeats (180 and 360 ms) crossfaded in/out over the interval; first audio stream only, video copied. Repeats can blur speech; not reverb or noise removal. |
| `phone-filter` | Telephone-band audio colour (400-3200 Hz) crossfaded in/out over the interval; first audio stream only, video copied. Thins the voice on purpose; not noise removal. |
| `audio-duck` | Manual first-audio-stream gain dip, short ramps, video stream copied. At default intensity gain floor0.35, capped at0.1 minimum. Not speech-aware mixing, noise removal or automatic music ducking. Drops other audio streams. |
| `perspective-tilt` | Flat quadrilateral tilt pulse,30fps. Corners move inward/down; edges extend/smear. Not a true3D camera or card scene. |
| `stutter-hold` | Lower picture sampling cadence during interval, held frames. Source duration/audio unchanged, deliberate stutter and transient lip-sync mismatch. |
| `stroke-reveal` | Supplied 2-12 normalized points draw in order over 24 steps during first60% of interval, then hold. Fixed coordinates, no tracking. |
| `time-slice` | Three vertical strips show current / delayed / twice-delayed picture. Intentionally breaks face/time continuity; audio remains original. |
| `pixelate-region` | Fixed supplied rectangle is downsampled/nearest-upscaled during interval. No tracking or guarantee of anonymity. Inspect every frame before disclosure. |
| `blend-overlay` | Supplied second video fits/pads and blends full-frame in RGB screen or multiply mode. Source0 audio only, can double faces/change brightness. |
| `pan-scan` | Constant-size supplied crop eases from X/Y to end X/Y, holds before/after interval. Equal width/height fractions preserve aspect ratio. No tracking. |
| `chroma-key` | Supplied RGB color, similarity and blend remove matching pixels over a second background video during interval. No segmentation/spill cleanup or hair guarantee. |
| `light-leak` | Procedural warm light stripe travels left-to-right with eased gain. Changes highlights/skin, not exposure repair or optical simulation. |
| `halftone` | Luminance-driven monochrome ink-dot grid at peak, one sample per cell. Detail is intentionally lost; not an accurate print model. |
| `lens-pulse` | Pulsed radial warp with 30fps coefficient updates, at most 10s. Bends faces/lines and stretches edge geometry, not optical lens simulation. |
| `wave-ripple` | Rows shift sideways in a travelling sine wave (about 1.2% of width per intensity unit), eased in/out. Bends faces/lines; not water simulation. |
| `solarize-pulse` | Eased tent-curve solarize (tones above mid-gray fold back), blended in and out. Highlights invert; not color correction. |
| `scanlines` | Every 4th pixel row darkened by up to 40% per intensity unit (max 85%), eased in/out. Lowers fine detail; not denoising. |
| `channel-lag` | Green stays current, blue trails by 2 frames and red by 5 (intensity 1) inside the interval at 30fps; moving edges show colored ghosts, still areas stay clean. Not a lens model. |
| `hue-spin` | Eased whole-picture hue rotation, 180 degrees at intensity 1 (360 at 2), then reset. Skin/clothes change color; not correction. |
| `exposure-flash` | 40ms rise to a white-out (peak 45% per intensity unit, max 90%), eased decay. Briefly hides content; not exposure correction. |
| `negative-flash` | Eased full RGB inversion at peak, blended back to original. Faces turn negative; not color correction. |
| `posterize-pulse` | Eased reduction to 3-8 levels per RGB channel. Intentional banding/skin-color changes, not color correction. |
| `punch-zoom` | Eased center zoom pulse, up to 12% at default intensity. Crops edges. |
| `impact-shake` | Decaying offset with smeared edge padding. Manual accent. |
| `rgb-accent` | Channel offsets, not a multistage glitch pack. |
| `split-screen` | Fits full sources in halves, letterboxes, normalizes both inputs to30fps. Output stops at the shorter source, so joining 5s to 3s gives 3s. Source0 audio only. |
| `kinetic-title` | Supplied one-line title, up to 60 characters, animated lower-third panel. Not speech captions. |
| `speed-ramp` | Nine rate steps, default 1/1.25/1.5/2/2.5/2/1.5/1.25/1x. Pitch-preserving audio follows source boundaries. Not optical flow; prefer B-roll. |
| `impact-sfx` | Center zoom plus original synthesized noise sweep/bass hit, brief 15% source duck and peak limiting. Explicitly adds sound. |
| `callout` | Supplied label up to 32 characters, lower-left or lower-right leader and panel. No tracking. |
| `inset-reveal` | Fits second clip into a 36% corner inset, short wipe entry/fade exit. Four corners, source0 audio only. |
| `motion-trail` | Four-frame temporal blend during interval. Intentional ghosting, not optical motion blur. |
| `focus-window` | Dims outside supplied normalized X/Y/W/H rectangle. No automatic subject selection or tracking. |
| `progress-bar` | Bottom timer strip during supplied interval. Not measured task completion. |

Moves keep source audio unless explicitly described otherwise. No music bed is
added. Timing/intensity fields apply only where relevant. Fixed geometry does
not guarantee face-safe placement. Moving faces may double/soften in trail,
transition and RGB treatments. Choose accents manually and inspect the output.

```
python -m editmind.toolkit move punch-zoom input.mp4 output.mp4 --start 2 --duration .45 --intensity 1
python -m editmind.toolkit move kinetic-title input.mp4 output.mp4 --start 1 --duration 3 --title 'Your title'
python -m editmind.toolkit move split-screen input.mp4 output.mp4 --second second.mp4
```

Manual composition examples:

```
python -m editmind.toolkit move pan-scan input.mp4 output.mp4 --start 1 --duration 2 --region 0 .1 .75 .75 --pan-end .25 .2
python -m editmind.toolkit move chroma-key foreground.mp4 output.mp4 --second background.mp4 --start 1 --duration 2 --key-color 00ff00 --similarity .12 --key-blend .02
```

Pan crops are at least 20% of source dimensions. They can clip faces and need
manual review. Key background must cover the full source duration; it fits/pads
rather than stretches. Audio is source0 only. The key test uses a generated
hard-edged green/red foreground, not proof of real green-screen hair quality.
Matching clothes and objects disappear too. No color is selected automatically.

Supplied labels are measured to fit, shrinking or refusing overflow rather
than truncating. Arabic/mixed text uses bundled licensed Cairo plus Pillow
RAQM shaping. Missing RAQM produces an explicit Arabic-label error. Very long
labels may be small; shorten for readability. This does not change the older
caption pipeline or establish caption accuracy.

### Base, utility and temporal actions

| Action | Behavior and limits |
|---|---|
| `transition` | Bounded A/B preview, adjustable source starts/length/overlap. Fit/pad, not crop. Crossfades audio only if both sources have it; otherwise silent. |
| `cut-gaps` | PCM silence planner with -60dB activity veto and 120ms margins in both presets. Room noise may retain every gap. Not speech/noise classification. |
| `repair` | Gentle light/audio processing. No claim of trained denoising or drone removal. |
| `extract-audio` | WAV export. |
| `fit-720p` | Fit/pad without cropping. |
| `contact-sheet` | Review still grid. |
| `freeze-frame` | Inserts a .1-10s silent hold, then resumes source. Increases duration. |
| `shot-changes` | 160x90 luma difference candidates at 5fps, JSON only. No semantic scene understanding. |
| `extract-clip` | Exports selected re-encoded source range. No captions or reframing. |
| `reverse-excerpt` | Reverses only selected excerpt, muted. At most 8s and estimated 512MiB decoded-frame buffer; not a total-RAM guarantee. |
| `instant-replay` | Selected range twice, repeated audio, hard join. No burned replay label. |
| `logo-overlay` | Supplied PNG/JPEG up to 16MP, fixed 16% corner box, copied audio. No automatic face avoidance. |
| `export-frame` | Full-resolution PNG at source frame granularity. |

```
python -m editmind.toolkit transition a.mp4 b.mp4 output.mp4 --name whip-pan --a-start 1 --b-start 2
python -m editmind.toolkit transition a.mp4 b.mp4 output.mp4 --name luma-reveal --matte supplied.png
python -m editmind.toolkit cut-gaps input.mp4 output.mp4 --preset natural
python -m editmind.toolkit extract-clip input.mp4 output.mp4 --start 10 --duration 3
python -m editmind.toolkit reverse-excerpt input.mp4 output.mp4 --start 10 --duration 3
python -m editmind.toolkit freeze-frame input.mp4 output.mp4 --start 1.5 --duration 1
python -m editmind.toolkit logo-overlay input.mp4 supplied.png output.mp4 --start 1 --duration 2 --placement upper-left
python -m editmind.toolkit export-frame input.mp4 output.png --start 1.5
```

The 25 built-ins are crossfade, wipe, slide, squeeze, grayscale-fade, distance,
dip-black, flash-white, radial, smooth-push, iris-open, iris-close,
vertical-open, horizontal-open, dissolve, pixelate, diagonal, slices, blur,
wind, zoom-in, circle-crop, rect-crop, cover and reveal. `circle-crop` and `rect-crop`
shrink the outgoing clip to a point on black before the next clip grows, so
they pass through black; at a one-second window the frame is fully black for
about a third of it for `circle-crop` and about a tenth for `rect-crop`.
`distance` crossfades to about halfway and then switches to the incoming clip at
the midpoint, so the second half of the window shows only the incoming clip.
`zoom-in` passes through a flat grey frame. `dip-black` reaches black quickly, about a fifth of the way into the window, then fades back up over the rest, so the dip is a fast drop and a slower return rather than a centred V. `flash-white` and `grayscale-fade` behave the same way: the white flash and the near-grey frame both arrive about a fifth of the way in and the incoming clip takes the rest of the window to return. `radial` is an angular sweep from the top of frame, with a straight ray boundary that rotates and a soft leading edge, not a vertical wipe. `iris-open` and `iris-close` grow and shrink a soft feathered reveal, not a hard-edged circle. `whip-pan` is a slide plus brief box blur. `zoom-through` eases into a 2.2x
center crop, swaps source at the overlap midpoint, then eases out. There is no
face cross-dissolve, but the source/framing jumps at peak and edges are cropped.
`luma-reveal --matte supplied.png` uses a local static PNG/JPEG up to 16MP.
Dark pixels reveal first, using hard threshold edges. Grayscale matte is
stretched to output dimensions. Not a video matte, tracking or downloaded pack.
`tile-reveal` replaces twelve rectangular cells in a staggered order. It
intentionally fragments people/lines. `clock-wipe` (clockwise sweep from top),
`wavy-wipe` (sine-edged left-to-right), `diamond-iris`, `glitch-blocks` (16x9
pseudo-random blocks) and `checker-flip` (two-phase checkerboard), `spiral-wipe`, `zigzag-wipe`, `bar-slide` (8 bars, alternating sides) and `ring-steps` (8 concentric elliptical rings, outward) are
expression-based reveals with hard edges, no soft feathering; hard edges can
show slight 4:2:0 chroma bleed. These are authored compositions over
FFmpeg, not new shaders or optical motion blur. Testing caveat: a high-contrast test pattern can manufacture the artifact you are
looking for. A white grid on a colour field, magnified by `zoom-in`, reads as a
white flash (mean luminance 234 against 105 for the unzoomed frame) when no flash
exists; the same move on ordinary footage peaks at 143 against 108, which is the
documented flat grey frame. A suspected flash, wipe or dip has to be judged on
ordinary footage or measured, never inferred from a synthetic pattern.

Audio uses FFmpeg default
triangular crossfade curves when both sources have audio. No listening-based
mix approval is implied. Blends can double faces. Distortion/brightness treatments
are deliberate options, never automatically applied to conversation cuts.

## UI workflow and safety

- Name search and categories narrow the menu. Only relevant controls are shown.
  Per-action settings survive switching within the current page, not reloads.
- Check source reports local ffprobe duration, dimensions, frame rate and audio.
  Editing the source path clears those facts.
- Readiness checks dependency presence and reports the installed filter count.
  UI preflight checks the selected recipe's distinctive filters and refuses
  missing ones before queueing. This is not every generic filter, codec, option,
  expression, GPU capability or output quality. Preflight validates basic source/range/audio/second-source/
  label/output requirements. Each implementation keeps its detailed checks.
- One background job at a time. Stage-based status, no invented percentage.
  Closing the service interrupts work. No persistent recovery or cancellation.
- Blank output chooses a unique action-named path beside the source. Suggest
  path previews a name. Existing outputs and original sources are protected.
- MP4 outputs have local seeking playback; still/image outputs have previews.
  Preview failure does not mark an already-saved output as failed.
- Local output serving uses per-session capability keys and byte ranges,
  blocks cross-site fetches and does not expose an arbitrary-file route.
  Requests also check Host and a session POST token. Typed paths, no native picker.
- Toolkit outputs stage in the same directory, then publish with a no-clobber
  hard link. Failed encodes clean up staging. Filesystems need hard-link support.
  Sidecars are separate writes, not a multi-file transaction. These protections
  cover toolkit entry points, not every historical pipeline in the repository.

## Validation and unresolved limits

- Natural cut-gaps on noisy practice clips nb2/nb3 found no eligible removals.
  `unchanged_no_safe_gaps` is not presented as a successful trim. If extensions
  match, no-cut output copies source bytes exactly. A synthetic silence/tone
  test demonstrates trimming, not reliable real-world speech preservation.
- Quiet speech below the activity threshold is not protected by a trained
  recognizer. Caption accuracy and noisy-silence discrimination remain open.
- Synthetic retiming flash/pulse onsets differed by 20/27/23ms after correction.
  Freeze tests check silence and shifted picture/audio within 40ms. These are
  timing regressions, not listening approval or guarantees for every codec.
- Geometry/timing tests cover focus regions, growing strip, range/reverse/replay,
  copied audio payloads, label shaping, overwrite protection and output races.
  They do not establish editorial taste, automatic framing or mix quality.
- Actual light-install browser runs exercised rendering, source facts/errors,
  output playback/seeking, categories and per-action settings. Practice frames
  were inspected for placement. One upper-right inset overlaps hair/forehead,
  so no claim of automatic face safety is made.

Research provenance: [modern move notes](../research/modern-moves-2026.md).

## Reproducible visual sampler

`PYTHONPATH=. python scripts/toolkit_sampler.py manifest.json sampler.mp4`
combines already-rendered local outputs into a labeled silent visual comparison,
up to 30s. It does not apply the tools itself or count as another effect.
All audio is deliberately omitted to avoid chopped dialogue or inconsistent
mixing across examples. This is a visual tool demo, not a finished edit or an
SFX review. Source videos and manifests containing private paths stay local.

A manifest is a JSON list, for example:

```json
[
  {"path":"/local/punch-demo.mp4","label":"Punch zoom / manual accent","start":0,"seconds":3},
  {"path":"/local/inset-demo.mp4","label":"Inset reveal / manual placement","seconds":3}
]
```

Use only media you have permission to process. The script refuses missing
files, ranges beyond the source, control characters and existing destinations.

Heavy light-leak/halftone recipes use CPU per-pixel processing across the whole
source even for short accents. UI notices recommend a short/downscaled copy.
The technical result records source megapixel-frames, not a speed or remaining-
time prediction. Installed filter lists are cached by executable path, size
and modification timestamp; replacing the executable refreshes the cache.
These new checks are UI preflight, not a replacement for actual renders or
the direct CLI action errors.

`move pixelate-region --region X Y W H` is manual. The practice preview only
pixelates a background face in the selected interval, leaving identity visible
before/after. It is not a ready-to-share anonymized clip. `move blend-overlay
--second layer.mp4 --blend-mode screen` uses intensity/2 opacity, capped at1.
The layer starts at0 at the accent start. Screen/multiply are modes of this one
action, not separate effects. No second-source audio is used.

`move stroke-reveal --points '[[0.1,0.8],[0.3,0.6],[0.7,0.4]]'` draws a supplied
polyline, not recognized handwriting. Coordinates are fixed and can cover faces.
`move time-slice --start 1 --duration 2 --delay .3` requires .05-1s delay and
start >= twice the delay. Delayed strips do not lip-sync with the unchanged
source audio. Both are opt-in effects, not continuity repair.

Stroke scratch images use a tight point bounding box capped at1920px longest
edge, then upscale only that overlay box. This can soften high-resolution
strokes. The result reports scratch canvas/single-RGBA/total-PNG bytes. These
are image-work measurements, not a bound on total FFmpeg RAM or output size.

### Display geometry scope

Portrait backdrop, GIF export, fit-720p, split-screen, inset-reveal, logo-overlay, blend-overlay, chroma-key, pan-scan, pixelate-region, focus-window, progress-bar, callout, stroke-reveal, time-slice and transition inputs fit using source display aspect (including sample-aspect ratio), then emit square pixels. Rounding is to even dimensions. Split-screen canvas follows source0 display aspect; coded width can change for anamorphic input (multiple of4). The shared geometry helper handles right-angle display-matrix rotation matching FFmpeg autorotation; non-right-angle rotation is refused on these routes. This is not an audit of all historical recipes, arbitrary affine display matrices or every metadata layout. Check outputs from anamorphic/rotated sources.


## One-click presets (CLI)

`python -m editmind.toolkit preset NAME first.mp4 second.mp4 out.mp4` chains
two existing tools: a loudness-driven move on the outgoing clip, then a
transition into the next clip. `reactive-spiral` is `beat-zoom` then
`spiral-wipe`; `reactive-glitch` is `beat-split` then `glitch-blocks`. The first
clip needs audio. Both limits of the parts apply: the move follows loudness
only, and the transition has hard edges. Presets are recipes of existing tools,
not extra counted effects, and are also available in the web page.
