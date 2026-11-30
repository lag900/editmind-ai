# Toolkit-only install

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
