# Toolkit-only install

Windows users: see [WINDOWS_SETUP.md](WINDOWS_SETUP.md).

Python3.10+ and FFmpeg/ffprobe must already be installed and on PATH. The Python
setup helper uses platform-specific virtual-environment paths:

```
python scripts/setup_toolkit.py
```

On Windows, use `py -3 scripts/setup_toolkit.py` if Python is launched with `py`.
Start afterward with:

```
.venv-toolkit\Scripts\python.exe -m editmind.toolkit_ui
```

On macOS/Linux:

```
.venv-toolkit/bin/python -m editmind.toolkit_ui
```

The helper was executed on Linux; the Windows path branch is unit-tested only.
A native Windows end-to-end install has not been verified. It does not download
Python or FFmpeg, change PATH or require a PowerShell execution-policy change.
The original Ubuntu shell route remains available:

```
bash scripts/setup_toolkit.sh
```

This separate installer installs only NumPy and Pillow in `.venv-toolkit`.
It does not detect/download CUDA, install torch, fetch Whisper/matting models,
clone sound/footage packs, install Node/HyperFrames or download Chrome.
The full `scripts/setup_local.sh` is unchanged and remains a different path.

CPU FFmpeg handles toolkit renders even on an NVIDIA laptop. This path does
not provide transcription, model-based matting or the older full AI pipeline.
The optional HyperFrames backend needs its own Node/Chrome installation.

## Fonts

The toolkit now includes an unmodified Cairo font (about600KB), with its
SIL Open Font License and pinned provenance in third_party/cairo. Title and
callout use that bundled font, so a fresh clone no longer needs the local
experimental font folder. The old caption experiments remain separate.

Source paths are entered locally. Output can be left blank for a unique file
beside the source. The server binds only to127.0.0.1. Close the server when done.
Outputs and temporary versions are separate from install size and can be large.

## Diagnose locally

```
python -m editmind.toolkit_doctor
python -m editmind.toolkit_doctor --smoke
```

Use the virtual-environment Python path above if it is not activated. The first
command reports dependency/filter availability. `--smoke` performs12real tiny
160x90 synthetic renders, checking streams/duration and reporting each failure;
it does not just announce success from installed imports. It covers selected
recent recipes, not all actions or every option. Temporary test media is removed.
No user footage, models or network access are needed. It is not a visual, speech,
GPU-performance or real-time quality test. A failure exits nonzero.

## Measured footprint

Measured on one Linux machine, Python 3.10.12, pip with network, from a fresh
`git clone` of this repository. Sizes are on-disk (`du -sh`). Your machine and
Python version will differ a little. Windows was not measured.

| What | Size | Notes |
| --- | --- | --- |
| Fresh clone (code, tests, docs, bundled font) | 23 MB | 15 MB of it is `.git` history |
| Toolkit venv (`requirements-toolkit.txt`) | 105 MB | numpy 68 MB, Pillow 18 MB, pip + setuptools 18 MB |
| Same packages without a venv (`pip install --target`) | 86 MB | pip and setuptools left out; run with `PYTHONPATH` |
| Full-pipeline venv (`requirements-local.txt` only) | 795 MB | faster-whisper stack, onnxruntime, opencv, scipy, av |

So the toolkit packages are about 87% smaller than the full-pipeline packages
(105 MB vs 795 MB). The 795 MB figure is only the Python packages in
`requirements-local.txt`. `scripts/setup_local.sh` also installs torch and
transformers, and downloads matting weights, a sound/transition library and ASR
models. Those were not measured, so the real full-install gap is larger and
unknown. FFmpeg is a system package and is not counted in any row.

A fresh clone with the 105 MB toolkit venv ran 170 toolkit tests (all the toolkit
and move tests), and `toolkit_doctor --smoke` passed with `ready: true`, with no
assets folder, model, or network. Peak memory of FFmpeg children on a 5 s
1280x720 clip stayed under 125 MB for `beat-zoom` and under 315 MB for
`audio-visualizer`. Those are upper bounds from the largest child process, not
a per-tool profile.

## What the small install costs

- No transcription, so no captions, no word timings and no caption accuracy
  checks. Cut-gaps stays, but it uses only audio level, not words.
- No model-based matting, face detection or OpenCV paths.
- No torch or CUDA. Renders use CPU FFmpeg.
- The remaining size is mostly NumPy (68 MB), which is used by cut-gaps, the
  loudness-driven moves and several temporal tools. Removing it would mean
  rewriting those; I did not, and I have no measurement of what that would save
  beyond that number.
