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
