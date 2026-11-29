# HyperFrames local renderer pilot

Decision: adopt the optional local renderer for authored scenes and transparent
overlays, not hosted video generation. It does not fix transcription or speaker
attribution.

Verified sources (2026-11-29):
- https://github.com/heygen-com/hyperframes/
- https://github.com/heygen-com/hyperframes/blob/main/LICENSE
- https://hyperframes.heygen.com/faq
- https://github.com/heygen-com/hyperframes/blob/main/docs/guides/rendering.mdx
- https://github.com/heygen-com/hyperframes/blob/main/packages/cli/README.md

The framework is Apache-2.0; a copy is in third_party/hyperframes/LICENSE.
The local CLI needs Node22+, Chrome and FFmpeg. Local rendering requires no
HeyGen account or paid API. Cloud render, voices and avatars are separate
hosted services and are not used here. Other media retains its own license.

## Tested pilot

Pinned npm package hyperframes0.9.104,78 dependencies,124MB installed including
code and fonts. Install scripts were disabled. Existing Chrome was reused, no
browser or model download. Repository asset directory remains535MB. No bulk
reference videos acquired.

The original SVG network illustration uses a deterministic hf-seek handler.
No external scripts, fonts, media or fetches. HyperFrames receives this graphic
only, never the private footage. Its local ProRes4444 alpha output is composited
onto the clip using FFmpeg, with speech stream-copied unchanged. Telemetry is
disabled through both HYPERFRAMES_NO_TELEMETRY=1 and DO_NOT_TRACK=1. Upstream
agent-guide telemetry/hosted-account instructions are not adopted.

Measured4s1280x72030fps render:120 frames,18.6s on CPU/software graphics.
The graphic appears9-13s in the nb3 prototype on the empty upper-left wall.
Native-size checks:9.2s entrance,10.5/11.5s moving signal,12.8s exit,
13.2s absent. Both faces remain visible. All1609 output frames decode,
no near-black frames. Duration53.634s. This is an integrated prototype,
not a finished creative edit or an accepted audio master.

## Reproduce

Install the pinned package into a dedicated directory (not this repo):

```
npm install --ignore-scripts --no-audit --no-fund hyperframes@0.9.104
```

Then:

```
python -m editmind.hyperframes_backend input.mp4 output.mp4 \
  --cli /path/to/node_modules/hyperframes/bin/hyperframes.mjs --start 9
```

Keep the template as editable HTML.
The backend intentionally does not call npx or download during rendering.
This integration is optional, not a new required Python dependency.

Remaining work: automatic safe placement from face envelopes, more scene
patterns, exact semantic event validation, and testing on the user's GPU.
No automatic broad rollout of a decorative AI panel to unrelated clips.

## Wrapper safety checks (November 29 follow-up)

The full module entry point was exercised on nb3, not only the renderer and
compositor separately. It rendered the alpha layer in19.8s, then produced a
53.634s output with1609 decoded video frames. Compressed audio payload SHA256
matched the source-preserving baseline exactly. This proves unchanged audio
payload, not audible quality or lip sync.

The fixed template currently accepts1280x720 video only. Other sizes and an
overlay interval beyond the source duration fail before rendering rather than
silently cropping, scaling or truncating. Source/overlay overwrite is refused,
including existing hardlinks. Encoding stages a temporary output before replacing
the destination, so an FFmpeg error cannot replace a good file with a partial
file. Inputs without audio are supported. Temporary scene files are cleaned up.
The provenance sidecar retains the template hash rather than a deleted temporary
path. CPU render and encode have bounded timeouts.

Regression coverage includes non-finite intervals, hardlinks, failed encoding,
unsupported geometry, too-short inputs, and a real silent-video overlay test
that checks the overlay appears and disappears without changing duration.

## Scene vocabulary

`--scene ai-network` keeps the4s transparent wall-panel prototype.
`--scene ai-video` selects the8s full-screen AI-to-video diagram: node build,
connection draw, travelling signal, video-card reveal, animated playback bar,
and gentle virtual-camera push. It has no quoted speech, year or numerical
claim. Only use it where the source discusses AI/video; a transcript candidate
is a placement lead, not a listening-based semantic acceptance.

Example:

```
python -m editmind.hyperframes_backend input.mp4 output.mp4 \
  --cli /path/to/hyperframes.mjs --scene ai-video --start 16.2
```

The full-screen scene crossfades in/out over the original footage while
speech continues unchanged. No source footage enters the scene renderer.
The inspected nb3 creative pass uses the measured lighting/audio integration
baseline, not the unprocessed recording. Audio payload is copied exactly
from that baseline. It is a creative review candidate, not an accepted master.
