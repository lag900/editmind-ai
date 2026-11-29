# Toolkit-only install

On Ubuntu with Python3, venv support and FFmpeg already installed:

```
bash scripts/setup_toolkit.sh
.venv-toolkit/bin/python -m editmind.toolkit_ui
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
