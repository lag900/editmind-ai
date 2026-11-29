#!/usr/bin/env bash
# Minimal local toolkit. Does not modify the full/GPU installer.
set -euo pipefail
cd "$(dirname "$0")/.."
for cmd in python3 ffmpeg ffprobe; do
  if ! command -v "$cmd" >/dev/null; then
    echo "Missing $cmd. Install Python3 with venv support and FFmpeg first."
    exit 1
  fi
done
python3 -m venv .venv-toolkit
.venv-toolkit/bin/python -m pip install -r requirements-toolkit.txt
".venv-toolkit/bin/python" -c "from PIL import features; print('Arabic label shaping (RAQM):', features.check('raqm'))"
echo "Toolkit ready. Start with: .venv-toolkit/bin/python -m editmind.toolkit_ui"
echo "No GPU frameworks, transcription models, sound packs or video assets downloaded."
echo "Title/callout font is bundled with its OFL licence."
