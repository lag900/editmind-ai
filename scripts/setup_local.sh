#!/usr/bin/env bash
# EditMind AI — one-time setup on your own machine (Ubuntu, NVIDIA optional).
# Usage:  bash scripts/setup_local.sh
# Safe to re-run; existing pieces are skipped.
#
# Python: the ML stack needs 3.11 or 3.12 (3.13/3.14 lack wheels for
# onnxruntime/torch/faster-whisper today). We build .venv with the first of:
# uv, python3.12, python3.11, conda (used only to CREATE the env — the script
# never activates or touches your conda base).
set -euo pipefail
cd "$(dirname "$0")/.."

echo "== 1/5 system packages =="
missing=""
for cmd in ffmpeg git curl; do
  command -v "$cmd" >/dev/null || missing="$missing $cmd"
done
if [ -n "$missing" ]; then
  echo "Install first:  sudo apt update && sudo apt install -y$missing"
  exit 1
fi

echo "== 2/5 python 3.12 environment =="
VENV="$PWD/.venv"
PYBIN=""
if [ -x "$VENV/bin/python" ]; then
  PYBIN="$VENV/bin/python"
elif command -v uv >/dev/null; then
  uv venv --python 3.12 "$VENV" && PYBIN="$VENV/bin/python"
elif command -v python3.12 >/dev/null; then
  python3.12 -m venv "$VENV" && PYBIN="$VENV/bin/python"
elif command -v python3.11 >/dev/null; then
  python3.11 -m venv "$VENV" && PYBIN="$VENV/bin/python"
elif command -v conda >/dev/null; then
  conda create -y -q -p "$VENV" python=3.12 && PYBIN="$VENV/bin/python"
else
  echo "No Python 3.11/3.12 found. Install one:"
  echo "  sudo apt install -y python3.12 python3.12-venv   (or: brew/uv/conda)"
  exit 1
fi
PYVER=$("$PYBIN" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
case "$PYVER" in
  3.11|3.12) ;;
  *) echo "venv python is $PYVER — need 3.11 or 3.12; delete .venv and rerun"; exit 1 ;;
esac
echo "using $PYBIN (Python $PYVER)"

PIP() { "$PYBIN" -m pip "$@"; }
PIP install --quiet --upgrade pip
PIP install --quiet -r requirements-local.txt

GPU=0
if command -v nvidia-smi >/dev/null && nvidia-smi >/dev/null 2>&1; then GPU=1; fi
if [ "$GPU" = 1 ]; then
  echo "== GPU found: installing CUDA extras (onnxruntime-gpu, torch) =="
  PIP uninstall -y onnxruntime onnxruntime-gpu >/dev/null 2>&1 || true
  PIP install --quiet onnxruntime-gpu torch transformers accelerate
else
  echo "== no NVIDIA GPU found: CPU mode (slower, still works) =="
  PIP install --quiet torch transformers
fi

echo "== 3/5 BGMv2 matting weights (MIT, PeterL1n/BackgroundMattingV2 v1.0.0) =="
W=assets/library/weights/bgmv2
mkdir -p "$W"
if [ ! -f "$W/onnx_mobilenetv2_hd.onnx" ]; then
  curl -L --fail -o "$W/onnx_mobilenetv2_hd.onnx" \
    https://github.com/PeterL1n/BackgroundMattingV2/releases/download/v1.0.0/onnx_mobilenetv2_hd.onnx
  cat > "$W/LICENCE.txt" <<'LIC'
BackgroundMattingV2 (BGMv2) MobileNetV2 HD ONNX weights
Source: https://github.com/PeterL1n/BackgroundMattingV2/releases (v1.0.0)
Licence: MIT (repo + weights)
LIC
fi

echo "== 4/5 asset library (SFX + transitions, all CC0/Unlicense/MIT) =="
clone_once() { # url dest
  [ -d "$2" ] || git clone --quiet --depth 1 "$1" "$2"
}
clone_once https://github.com/gl-transitions/gl-transitions assets/library/transitionx/gl-transitions
clone_once https://github.com/code4fukui/sound-cc0 assets/library/soundx/sound-cc0
clone_once https://github.com/wyzowl/sfx-kit assets/library/soundx/sfx-kit
clone_once https://github.com/facebookincubator/Meta-open-sound assets/library/soundx/Meta-open-sound
"$PYBIN" - <<'PY'
from editmind.acquire import index_library
r = index_library()
print("assets indexed:", r.get("totals", r) if isinstance(r, dict) else r)
PY

echo "== 5/5 GPU check =="
"$PYBIN" - <<'PY'
try:
    import ctranslate2
    print("ctranslate2 CUDA devices:", ctranslate2.get_cuda_device_count())
except Exception as e:
    print("ctranslate2 check:", e)
try:
    import onnxruntime as ort
    print("onnxruntime providers:", ort.get_available_providers())
except Exception as e:
    print("onnxruntime check:", e)
PY

echo
echo "SETUP DONE. Run a clip with:"
echo "  .venv/bin/python scripts/run_local.py /path/to/clip.mp4"
