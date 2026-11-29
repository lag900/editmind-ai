# Safe repair previews

Use this when automatic captions or camera choices are not reliable:

```
python scripts/run_local.py input.mp4 output/review --safe-preview
```

The result preserves source duration and framing. It does not invent
captions, remove speech, add callouts, or crop. It uses gentle static image
adjustment and slow audio gain leveling, then writes measured loudness and
an explicit unreviewed-audio flag in a JSON sidecar. It is a repair baseline,
not a finished creative edit. Listen before accepting audio quality.

## Quiet-speaker regression

VAD pre-filtering omitted substantial quiet speech in a two-speaker recording.
Absence of ASR words is not silence evidence. Transcription now defaults to
no VAD and records that setting; run_local invalidates older VAD caches.
The real-audio cut planner independently vetoes removals touching activity
above -60 dBFS with 120 ms margins. This threshold is deliberately conservative:
room noise can veto every cut. It is not a trained speech detector and does
not promise to protect speech below its threshold. In that case use the
source-preserving mode.

Unverified caption text is withheld by the creative renderer unless explicitly
requested as a development draft with CD_UNVERIFIED_CAPTION_DRAFT=1. A reviewed
transcript may set caption_reviewed=true. Review text and timing, not only
spelling. Agreement between models is not an accuracy score.

Full-frame fallback remains required when speaker selection is unknown.

## Font gate

The current IBM Plex Sans Arabic original fails the existing PF-B coverage
check. Its production presets now use the already-validated Cairo font.
The original font and validation rule are unchanged. IBM Plex Sans Arabic
stays quarantined until a separately licensed, repaired copy passes the
font and rendered-frame checks. A synthetic mixed Arabic/Latin preview
was inspected after this change, not a transcript from private footage.

## Cache integrity

Base video reuse now checks source bytes, the exact cut timeline, enhancement
settings, and the current output bytes. A filename alone is never a cache
identity. A real-render regression changes a two-second timeline to one
second in the same output folder and verifies the shorter result. Lighting
statistics also expire when the source changes.

## Offline listening review page

```
python -m editmind.review_bundle input.mp4 timed_transcript.json new_review_folder
```

Open `new_review_folder/index.html` locally. The folder includes a local copy
of the source and a poster frame. No network scripts or services are used.
Play each word in context, edit text/times, add missing speech, remove model
hallucinations, and check each word only after listening. Export stays disabled
until all words and both full-source review statements are checked. Exports
are still unaccepted until imported with the source-bound validation step:

```
python -m editmind.review_bundle input.mp4 review.checked.json reviewed.json --import-review
```

Import verifies source bytes, finite ordered word times within the source,
nonempty checked words, and full listening confirmations before setting
caption_reviewed. It cannot prove a person actually listened or checked
correctly. Do not treat a checkbox as an objective accuracy score.
