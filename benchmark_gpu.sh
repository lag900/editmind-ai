#!/usr/bin/env bash
# GPU benchmark (spec 29533819). Measures BGMv2 matting on CPU and, when
# onnxruntime sees it, CUDA. Run ON the RTX 4050 machine; only those
# numbers upgrade GPU paths to GPU_VALIDATED.
set -euo pipefail
cd "$(dirname "$0")"
[ -d .venv ] && source .venv/bin/activate || true

python3 scripts/benchmark_chromax.py --frames 60 "$@"
