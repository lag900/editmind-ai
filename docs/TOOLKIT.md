# One-action local toolkit, batch1

Start the local buttons:

```
python -m editmind.toolkit_ui
```

Opens a loopback-only page at http://127.0.0.1:8765. Enter local input and a
new output path, then press a tool button. No media is uploaded. Stop with
Ctrl+C. The UI runs the same functions as the CLI, not separate mock actions.

## Commands

```
python -m editmind.toolkit catalog
python -m editmind.toolkit cut-gaps input.mp4 output.mp4
python -m editmind.toolkit cut-gaps input.mp4 output.mp4 --preset aggressive
python -m editmind.toolkit transition a.mp4 b.mp4 output.mp4 --name wipe
python -m editmind.toolkit repair input.mp4 output.mp4
python -m editmind.toolkit extract-audio input.mp4 output.wav
python -m editmind.toolkit fit-720p input.mp4 output.mp4
python -m editmind.toolkit contact-sheet input.mp4 output.jpg
```

Current inventory:6 actions,20 distinct FFmpeg xfade algorithms.200 is the
requested growth target, not an implemented count. These20 are FFmpeg built-ins,
not original authored shaders. Three separately authored HyperFrames templates
remain available through `python -m editmind.hyperframes_backend`.

Transitions currently join the first2seconds of each source, with a0.4s overlap.
CLI offers `--length` and `--seconds`. Input frames are fit/padded, not cropped.
If both sources have audio it crossfades; otherwise the transition preview is
silent. This is a bounded transition preview action, not a multi-track editor.

All20 render on the practice face footage. A midpoint gallery was inspected.
Crossfade/distance/smooth-push produce double-face blends; squeeze/pixelate/slices
and wind distort faces intentionally; dip-black/flash-white change brightness.
They are manual creative choices, never automatically applied to conversation
cuts. Three other candidate algorithms were removed from this batch after
inspection showed black/blank midpoints. Render success is not aesthetic quality.

Gap cutting uses the existing measured PCM planner with a-60dB activity veto and
120ms margins. Both pace presets retain it. Room noise may keep every gap:
nb1 practice clip correctly reports0cuts. A synthetic quiet-tone-with-silence
regression proves real silence removal without deleting tone above the guard.
Activity below the threshold is not protected by a trained speech recognizer.
No promise of never deleting soft speech is possible; inspect the output.
The source is unchanged and a sidecar reports every cut.

Existing output paths are rejected. Keep tool output separate from originals.

## Modern-move batch

Four additional actions are now buttons on the same local page:

```
python -m editmind.toolkit move punch-zoom input.mp4 output.mp4 --start 2 --duration .45
python -m editmind.toolkit move impact-shake input.mp4 output.mp4 --start 2 --duration .45
python -m editmind.toolkit move rgb-accent input.mp4 output.mp4 --start 2 --duration .45
python -m editmind.toolkit move split-screen input.mp4 output.mp4 --second second.mp4
```

Punch now uses a smooth sine-squared zoom pulse, up to12percent by default. It crops
frame edges by design and must be placed manually after checking the subject.
Shake is a short decaying offset with smeared edge protection. RGB accent is
channel offset, not a multistage glitch pack. Split-screen fits both complete
sources in halves, letterboxes when needed, uses the shorter source duration,
and keeps only source0 audio. Accent start/duration do not control split-screen.
The UI currently shows shared accent fields; split-screen ignores them.

All four copy source0 compressed audio, with no SFX/music added. Four full practice
outputs and a labeled comparison reel were rendered; frame proofs and the UI
were inspected. Automated tests check duration, dimensions and copied audio.
These are reusable effects, not a claim of finished creative quality.

Research source notes and limitations: research/modern-moves-2026.md.

Accent intensity is adjustable with --intensity .25 to2, default1.
Punch/shake/RGB honor it; split-screen ignores accent timing/intensity.

## Preview and title update

The buttons now expose transition A/B start, excerpt length and overlap instead
of fixing the first2seconds. Video actions return an inline still preview.
The local service checks the Host header and a per-session POST token; it has
no arbitrary-file serving route. A real endpoint test renders a move, reads
its preview, and rejects missing-token and wrong-host requests. It still runs
one synchronous job at a time and uses typed paths rather than a native picker.

A fifth move, `kinetic-title`, slides/fades a supplied one-line label over a
lower-third panel. It is a title tool, not automatic speech captions. It uses
the locally licensed Cairo font and reads text from a temporary UTF-8 file with
FFmpeg expansion disabled. Demo text is an explicit tool label, not a quote.

```
python -m editmind.toolkit move kinetic-title input.mp4 output.mp4 \
  --start 1 --duration 3 --title 'Your title'
```

11tool actions plus20transition choices are exposed. Three HyperFrames scene
templates remain separate. No claim of200effects, automatic taste or trained
speech preservation. The title currently supports a single line, maximum60
characters; long labels need a shorter title and visual review.

The UI now submits background jobs and shows queued/running/complete/failed
states. The page stays responsive, and a second render is rejected while one
is active. Status is stage-based, not a fabricated percentage. The output
preview is a local still. Closing the service interrupts active work; persistent
job recovery and cancellation are not implemented yet.

## Whip-style recipe

One authored composition joins the20built-in algorithms: `--name whip-pan`.
This is a short slide plus a brief box-blur window, not optical motion blur
or a new shader. It intentionally moves faces across the frame during the
transition; it is a manual stylized option, not a default talking-head cut.
A six-frame boundary sequence on nb1/nb2 was inspected: no black edges, and
the destination settles cleanly. Audio is crossfaded, not speech-aware.

## Speed and synchronized synthesized audio

- `move speed-ramp`: nine rate steps (1,1.25,1.5,2,2.5,2,1.5,1.25,1x at default intensity). Audio follows the same source boundaries using pitch-preserving atempo. Output duration changes. This is stepped retiming, not optical flow; prefer B-roll rather than dialogue.
- `move impact-sfx`: eased center zoom plus an original locally synthesized noise sweep and bass hit. Hit lands on the zoom peak; source audio dips to85percent briefly. Output is peak-limited. No sound packs, downloads or music bed. This is explicitly a sound-adding button, not the silent punch-zoom button.
- Both use existing start/duration/intensity fields. Output footage stays local.

Practice check: natural cut-gaps on nb2 (29.335s) and nb3 (53.633s) proposed zero removals because conservative activity veto stayed active throughout. Rendering works, but these noisy examples do not demonstrate useful automatic silence removal. Do not loosen the guard and call it speech-safe without validation.

Cut-gaps reports `trimmed` or `unchanged_no_safe_gaps`, plus measured RMS percentiles and count of eligible low-level gaps. A completed render is not presented as a successful trim when the safety guard found nothing. Diagnostics are level measurements, not a speech/noise classifier. nb2/nb3 had no eligible natural-profile gaps below-60dBFS; only1.91percent/1.51percent of10ms frames fell below that level.

Retiming validation uses a synthetic clip with synchronized picture flashes and1kHz pulses before/during/after the ramp. Explicit continuous video timestamp mapping and30fps rounding reduce measured onset differences to20/27/23ms (previously20/93/90ms). This is a synthetic timing regression, not listening-based approval or a guarantee for every codec. The6s practice excerpt now matches its5.2889s retimed duration within1ms.

If cut-gaps finds no safe removals and input/output extensions match, it copies source bytes unchanged instead of re-encoding. nb2/nb3 retain exact original bytes and duration. SFX synthesis allocates only the short accent window rather than the entire source duration.

## Supplied callout and inset reveal

- `move callout --title "Your label" --start 1 --duration 2`: fixed lower-left anchor and leader, label slides/fades into its box. Up to32characters, not guessed captions and not object tracking. Placement is fixed, so inspect for overlap with important content.
- `move inset-reveal --second other.mp4 --start 1 --duration 2`: second source fits in a lower-right36percent-size inset, revealed left-to-right over350ms and faded out over200ms. Source0audio only. No face segmentation or subject tracking, and no claim it finds empty space automatically.

Both are original local compositions, not downloaded templates. nb3 proof inspected before/entry/hold/after: no faces covered in those samples, callout anchor at lower-left equipment, inset over foreground torso. This is not a guarantee for other clips. Audio payload preservation tested. Inventory15actions (6base+9modern moves),20built-in transitions+1authored slide/blur recipe. Do not count parameter changes as new effects.

The local UI now separates choosing an action from running it. Only that action's controls are shown, with a short warning about sound, pacing, or fixed placement. Callout/title/reveal/ramp default to2s rather than the invalid short accent default for callouts. Source and output paths remain shared; irrelevant hidden values are not sent. A real local browser run selected callout, split-screen and SFX, checked visible controls, rendered callout from the Run button, and displayed the result. Typed paths and still-only output previews remain limitations.

MP4 outputs now play in the local page with seeking. The server serves only registered outputs through random per-session capability URLs, supports one byte range at a time, and blocks cross-site fetches. No arbitrary file path serving, remote uploads or auto-play. Other formats keep the still preview. Actual browser playback advanced after seeking on a3.7s transition and the29.335s unchanged nb2 output. Server must stay running for playback.

Job completion status is separate from the tool outcome: a successful cut-gaps job can complete with `unchanged_no_safe_gaps`. This fixes an integration issue where that outcome replaced `complete` and the page could miss completion. Endpoint regression covers completion/outcome, byte ranges, invalid keys and cross-site denial.

Output paths are optional in the local UI. Blank means a unique action-named file beside the source, using .wav for audio and .jpg for contact sheets. A Suggest path button previews a name without writing a file. Existing files are protected; name collisions get numeric suffixes. The readable result shows the actual saved path and states when no safe silence cuts were found. Technical JSON remains in a disclosure panel. Real browser runs completed transition and silence checks with output blank, then played the saved files.

## Temporal tools

`freeze-frame input output --start 1.5 --duration 1` inserts the last decoded frame before the selected source time and a silent audio hold, then resumes source content. Duration increases. Hold is bounded .1-10s. This is a manual dramatic pause, not a cut or inferred expression selector. nb3 before/hold/resume frames inspected, synthetic audio test checks silence and resumed sound.

`shot-changes input report.json --threshold .2` streams160x90 luma samples at5fps, reporting mean image-change candidates. It does not cut footage or understand semantic scenes. Synthetic black-to-white cut detected; nb2/nb3 returned0candidates at default threshold. This is not evidence that all real scene changes will be found. Current inventory17actions (8base/analysis+9modern), transition inventory unchanged.

Title/callout font is now bundled unmodified with licence/provenance in
third_party/cairo, fixing the fresh-clone missing-font problem. Old caption
fonts are untouched. Callout offers left/right lower placement; inset offers
four corners. These controls are not new effects and do not detect faces.
The nb3 upper-right proof overlaps a person's hair/forehead, demonstrating
why placement remains a manual choice, not a face-safe automatic claim.

Label safety: supplied titles/callouts are measured to fit their boxes, shrinking font size or refusing text that cannot fit above8px. Text is never silently truncated. Control characters are refused. Arabic/mixed labels use Pillow RAQM shaping into transparent PNGs before local compositing, avoiding missing-glyph boxes seen in the FFmpeg drawtext route. Missing RAQM causes an explicit Arabic-label error. Long W strings and a mixed Arabic/Latin supplied label were rendered and inspected. Long labels may still be small; shorten them for better reading.

Placement selectors were exercised through the actual light-install browser UI:
lower-right Arabic/Latin callout and lower-left inset both rendered and played.
RAQM was present in that clean NumPy/Pillow environment. A separate synthetic
freeze regression confirms that a picture flash and audio pulse after the hold
both shift by the inserted second, within40ms, instead of checking duration alone.

Toolkit output safety: FFmpeg actions, gap rendering/copy, repair and analysis
now stage to a same-directory temporary file and publish with a no-clobber
hard link. Failed encodes clean up staging; a competing destination created
mid-render is protected. Tests cover failure and race cases. This applies to
the toolkit entry points, not every historical pipeline in the repository.
Metadata sidecars are still separate writes, not a multi-file transaction.
Filesystems must support hard links, otherwise publication fails without
overwriting the destination. Still-preview failure no longer marks a saved
output as a failed render; preview time is bounded to the output duration.

## Extract and reverse excerpts

`extract-clip input output --start 10 --duration 3` exports just that selected
source range with re-encoded audio/video. No captions or reframing.
`reverse-excerpt` uses the same fields, reverses picture and intentionally
mutes audio, exporting only the range rather than reversing the whole source.
It refuses more than8s or estimated decoded-frame buffers above512MiB.
The estimate is a conservative screen, not an actual RAM guarantee; other
FFmpeg buffers also use memory. Downscale or shorten before retrying.
Synthetic increasing-luma clips test both range direction and endpoints.
nb3 start/mid/end samples inspected for both exports,3s duration each.
Inventory19actions, transition choices unchanged. These tools are not claims
of current visual trends, simply useful editing operations.

Extract/reverse were also run through the actual light-install browser UI with
blank output paths; both saved and played3s excerpts. Reverse buffer/duration
refusal is regression-tested before decode, including a simulated4K request.

## Temporal trail and replay

`move motion-trail` blends four neighbouring frames only within the selected
accent interval, using FFmpeg tmix. It is intentional ghosting, not optical
flow or true motion blur. Moving faces can soften/double, so it is opt-in.
Source audio payload is copied. Before/inside/after frames and face crop inspected.

`instant-replay input output --start 11 --duration 2` exports the selected range
twice, including repeated source audio and a hard join. No replay label is
burned in; it is an explicit replay tool, not a factual chronological cut.
Synthetic frame-sequence repetition tested; nb3 boundary and end frames inspected.
Current inventory21actions (11base/temporal +10modern moves), not200effects.

## Geometric attention cues

`move focus-window --region X Y W H` dims outside the supplied normalized
rectangle during the interval, with short fades. No automatic face selection,
subject segmentation or tracking. The nb3 test deliberately emphasizes the
background-left person and dims the foreground person; placement is explicit.
`move progress-bar` adds a bottom time-progress strip across the supplied
interval. It is a timer graphic, not measured task completion or engagement.
Both keep source audio. Before/entry/middle/after frames inspected.23actions
now (11base/temporal+12modern);21transition choices remain separate.

Focus/progress buttons ran in the clean light environment and produced playable
outputs. Pixel regression confirms the supplied region remains undimmed while
outside pixels darken, picture resets afterward, and progress fill grows then
vanishes. These are geometry/timing checks, not proof of editorial suitability.

## Logo and still export

`logo-overlay input supplied.png output --start 1 --duration 2 --placement upper-left`
fits a supplied PNG/JPEG into a16percent corner box. No downloaded branding,
tracking or automatic face avoidance. Audio copied. Input image protected.
`export-frame input output.png --start 1.5` saves a full-resolution decoded
frame, subject to source frame granularity. Original synthetic logo on nb3 and
the1280x720 exported PNG inspected: upper-left placement clear of faces in that
sample, text readable.25actions total, transition choices unchanged.

Logo/still actions were exercised in the actual light-install browser. Logo
played, frame preview served image/png, and saved PNG remained after server
shutdown. Generated image outputs are not in the temporary-preview cleanup
set. Logo audio payload hash is tested, and unsupported GIF inputs are refused.

Readiness banner checks local FFmpeg/ffprobe, NumPy/Pillow, bundled font and
RAQM presence. It is not a per-filter capability test or GPU/quality benchmark.
Before queuing a job, basic preflight probes the source and checks source
range, audio requirement, missing second files/labels and output protection.
Action implementations retain their detailed checks. Actual light browser
rejected an out-of-range extract before rendering and showed the error inline.

Check source shows measured duration, resolution, frame rate and audio presence
without starting a render. Changing the source path clears that display.
Out-of-range errors now include supplied start/duration and actual source length.
Actual light-browser check showed5.000s/1280x720/30fps/audio and rejected4+3s
against that5s source. Nothing uploads; facts come from local ffprobe.

Action menu supports name search and categories. Action-specific settings are
remembered only within the current page, not written to browser storage.
Actual browser filtering Accents+zoom showed2matches; switching away and back
restored punch start2.7s/intensity1.5. Source/output paths remain shared.
