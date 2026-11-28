#!/usr/bin/env bash
# EditMind first-time setup (spec 29533819).
# Local-first: installs Python deps, checks ffmpeg, runs diagnostics.
# Downloads NO models: models install only via `editmind models download
# NAME --approve` after the licence and size are shown.
set -euo pipefail
cd "$(dirname "$0")"

echo "== EditMind setup =="
python3 --version

if ! command -v ffmpeg >/dev/null; then
  echo "ffmpeg not found. Install it first (Ubuntu: sudo apt install ffmpeg)." >&2
  exit 1
fi
echo "ffmpeg: $(ffmpeg -version | head -1)"

python3 -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate
pip install --upgrade pip >/dev/null
pip install -r requirements.txt

echo
echo "== diagnostics =="
python3 -m editmind.cli doctor

echo
echo "Setup done. Next:"
echo "  source .venv/bin/activate"
echo "  ./run_diagnostics.sh        # hardware report"
echo "  ./benchmark_gpu.sh          # CPU vs CUDA matting benchmark"
echo "  editmind models list        # see models; nothing downloads without --approve"
