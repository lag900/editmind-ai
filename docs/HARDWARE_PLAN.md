# Hardware Plan

Target machine (from the project owner, not yet measured by us):
HP Victus 16, Ubuntu, NVIDIA RTX 4050 Laptop 6 GB VRAM, 16 GB RAM.

**Everything GPU-related below is a PLAN, labeled GPU-unvalidated until
`editmind doctor` and the benchmark suite run on that machine.**
Verified-where-noted refers to measurements taken in our CI sandbox
(CPU-only, 16 GB RAM, FFmpeg 4.4.2, Python 3.10).

## What runs where

| Stage | Model/tool | Memory (planned, GPU-unvalidated) | Fallback |
|-------|-----------|----------------------------------|----------|
| Probe/silence/render | FFmpeg | RAM-only | n/a (CPU, tested) |
| Transcription | faster-whisper `small` int8 | ~1–2 GB VRAM (CTranslate2 int8_float16) | CPU int8 (tested: `tiny` transcribes correctly on CPU) |
| VAD | Silero VAD (bundled in faster-whisper) | negligible | CPU |
| Content understanding | local LLM via llama.cpp/Ollama, Q4 quant | ~4–5 GB VRAM for 7–8B Q4 | CPU (slow but functional) |
| Semantic search | sentence-transformers + FAISS | <1 GB | CPU |
| Vision tagging (later) | CLIP/SigLIP ONNX | <1 GB | CPU |
| Noise suppression (later) | DeepFilterNet | <1 GB | CPU |

Sequential loading rule (spec section 7): exactly one heavy model resident
at a time; explicit unload between stages; chunked processing for long
videos; disk-cached intermediates. 6 GB VRAM cannot hold whisper + LLM +
vision models simultaneously; the architecture assumes it never tries.

## Model selection reasoning

- **faster-whisper over openai/whisper**: CTranslate2 runtime is
  significantly faster at equal accuracy with lower memory (project README,
  verified 2026-11-28, https://github.com/SYSTRAN/faster-whisper).
  `small` is the planned default for Egyptian Arabic + English; `large-v3`
  is the quality option (VRAM-tight on 6 GB, GPU-unvalidated; CPU fallback
  works but is slow). Arabic dialect WER for whisper large-v3 is documented
  in the Casablanca benchmark (arXiv:2410.04527, found 2026-11-28);
  dialectal Arabic remains an accuracy risk; scenario test 29-B exists for
  exactly this reason.
- **whisperX not default**: its alignment/diarization pipeline depends on
  pyannote models gated behind HuggingFace terms, and its licensing had a
  BSD-4-Clause dispute (issue #778, closed; repo now reports BSD-2-Clause,
  verified 2026-11-28). Re-evaluate if diarization becomes a requirement.
- **LLM**: llama.cpp or Ollama serving a Q4 7–8B instruct model for
  Egyptian-Arabic-capable reasoning (e.g. Qwen-family multilingual models;
  specific model pinned only after benchmarking on the target GPU).

## Doctor

`editmind doctor` reports OS, CPU, RAM, disk, GPU (nvidia-smi), FFmpeg
build, NVENC availability on the machine where it runs. The sandbox report
shows CPU-only; the target machine must re-run it before any GPU claim is
un-labeled.
