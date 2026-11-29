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
