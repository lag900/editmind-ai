#!/usr/bin/env bash
# Hardware Doctor (spec 29533819): what this machine actually has.
set -euo pipefail
cd "$(dirname "$0")"
[ -d .venv ] && source .venv/bin/activate || true

echo "== EditMind Hardware Doctor =="
python3 -m editmind.cli doctor

echo
echo "== NVENC test encode =="
if python3 -c "from editmind.media import has_nvenc; exit(0 if has_nvenc() else 1)"; then
  if ffmpeg -hide_banner -loglevel error -f lavfi -i testsrc2=duration=1:size=320x240 \
       -c:v h264_nvenc -f null - 2>/dev/null; then
    echo "NVENC: WORKS (real 1s test encode succeeded)"
  else
    echo "NVENC: build present but test encode FAILED (driver/GPU issue)"
  fi
else
  echo "NVENC: not available in this ffmpeg build (CPU-only encode)"
fi

echo
echo "== onnxruntime providers =="
python3 -c "import onnxruntime as ort; print(', '.join(ort.get_available_providers()))" \
  || echo "onnxruntime not installed"

echo
echo "Note: RTX 4050 results count only when this script runs ON that machine."
