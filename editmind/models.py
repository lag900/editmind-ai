"""Model Manager (spec 29533819).

A registry of every downloadable model EditMind can use, with verified
licence and real download size. Nothing downloads without explicit
approval: on the CLI that approval is the user typing --approve after
seeing the licence and size. The manager never asks for keys and never
downloads silently. Downloads resume after interruption (HTTP Range).

Statuses are honest: a model is "installed" only if the file exists with
the recorded byte size; partial downloads are reported as partial.
"""

from __future__ import annotations

import json
import urllib.request
from dataclasses import dataclass, asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "assets" / "library" / "weights" / "manifest.json"


@dataclass(frozen=True)
class ModelSpec:
    name: str
    url: str
    dest: str           # relative to repo root
    size_bytes: int
    licence: str
    licence_url: str
    purpose: str
    gpu_fit: str        # honest note about the RTX 4050 6GB target


REGISTRY: dict[str, ModelSpec] = {s.name: s for s in [
    ModelSpec(
        name="bgmv2_onnx_mobilenetv2_hd",
        url="https://github.com/PeterL1n/BackgroundMattingV2/releases/download/v1.0.0/onnx_mobilenetv2_hd.onnx",
        dest="assets/library/weights/bgmv2/onnx_mobilenetv2_hd.onnx",
        size_bytes=20_007_646,
        licence="MIT",
        licence_url="https://github.com/PeterL1n/BackgroundMattingV2/blob/main/LICENSE",
        purpose="ChromaX AI matting stage (background plate required)",
        gpu_fit="fits easily in 6GB VRAM (FP16 or FP32)",
    ),
    ModelSpec(
        name="tesseract_ara",
        url="https://github.com/tesseract-ocr/tessdata/raw/main/ara.traineddata",
        dest="assets/library/weights/tessdata/ara.traineddata",
        size_bytes=2_494_806,
        licence="Apache-2.0",
        licence_url="https://github.com/tesseract-ocr/tessdata/blob/main/LICENSE",
        purpose="Subtitle Awareness: Arabic OCR of burned-in subtitles/text overlays",
        gpu_fit="CPU-only OCR, no VRAM",
    ),
    ModelSpec(
        name="whisper_tiny",
        url="https://openaipublic.azureedge.net/main/whisper/models/65147644a518d12f04e32d6f3b26facc3f8bb46d8f0ad0a1ba25d0a55f0f79e5/tiny.pt",
        dest="assets/library/weights/whisper/tiny.pt",
        size_bytes=77_643_264,
        licence="MIT",
        licence_url="https://github.com/openai/whisper/blob/main/LICENSE",
        purpose="fast draft transcription; weak for Egyptian Arabic",
        gpu_fit="~1GB VRAM",
    ),
    ModelSpec(
        name="whisper_base",
        url="https://openaipublic.azureedge.net/main/whisper/models/ed3a0b6b1c0edf879ad9b11b1af5a0e6ab5db9205f891f668f8b0f6c6e194c5b/base.pt",
        dest="assets/library/weights/whisper/base.pt",
        size_bytes=147_951_616,
        licence="MIT",
        licence_url="https://github.com/openai/whisper/blob/main/LICENSE",
        purpose="balanced transcription",
        gpu_fit="~1GB VRAM",
    ),
    ModelSpec(
        name="whisper_small",
        url="https://openaipublic.azureedge.net/main/whisper/models/9ecf779972d90ba49c06d968637d720dd632c55bbf19d2fbee92eb82bd7b27072/small.pt",
        dest="assets/library/weights/whisper/small.pt",
        size_bytes=487_601_664,
        licence="MIT",
        licence_url="https://github.com/openai/whisper/blob/main/LICENSE",
        purpose="best local option short of medium for Arabic dialects",
        gpu_fit="~2GB VRAM, fits 6GB",
    ),
]}


def _dest(spec: ModelSpec) -> Path:
    return ROOT / spec.dest


def status(name: str) -> dict:
    spec = REGISTRY[name]
    dest = _dest(spec)
    part = dest.with_suffix(dest.suffix + ".part")
    if dest.exists():
        actual = dest.stat().st_size
        state = "installed" if actual == spec.size_bytes else f"corrupt ({actual} bytes, expected {spec.size_bytes})"
    elif part.exists():
        state = f"partial ({part.stat().st_size}/{spec.size_bytes} bytes, resumable)"
    else:
        state = "not installed"
    d = asdict(spec)
    d["status"] = state
    d["size_mb"] = round(spec.size_bytes / 1024 / 1024, 1)
    return d


def list_models() -> list[dict]:
    return [status(n) for n in REGISTRY]


def download(name: str, approve: bool = False,
             progress=None) -> dict:
    """Download a model. Requires approve=True after the caller has shown
    the user the licence and size. Resumes a .part file via HTTP Range.
    """
    spec = REGISTRY[name]
    dest = _dest(spec)
    part = dest.with_suffix(dest.suffix + ".part")
    if dest.exists() and dest.stat().st_size == spec.size_bytes:
        return {"name": name, "result": "already installed"}
    if not approve:
        return {
            "name": name, "result": "approval required",
            "licence": spec.licence, "licence_url": spec.licence_url,
            "size_mb": round(spec.size_bytes / 1024 / 1024, 1),
            "purpose": spec.purpose,
        }

    dest.parent.mkdir(parents=True, exist_ok=True)
    have = part.stat().st_size if part.exists() else 0
    req = urllib.request.Request(spec.url)
    if have:
        req.add_header("Range", f"bytes={have}-")
    with urllib.request.urlopen(req, timeout=60) as resp:
        mode = "ab" if have and resp.status == 206 else "wb"
        if mode == "wb":
            have = 0
        with open(part, mode) as fh:
            while True:
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                fh.write(chunk)
                have += len(chunk)
                if progress:
                    progress(have, spec.size_bytes)

    actual = part.stat().st_size
    if actual != spec.size_bytes:
        return {"name": name, "result": "incomplete",
                "bytes": actual, "expected": spec.size_bytes,
                "note": "rerun the same command to resume"}
    part.rename(dest)
    _record_manifest(spec)
    return {"name": name, "result": "installed", "bytes": actual}


def _record_manifest(spec: ModelSpec) -> None:
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    data = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
    data[spec.name] = {
        "dest": spec.dest, "size_bytes": spec.size_bytes,
        "licence": spec.licence, "licence_url": spec.licence_url,
        "source_url": spec.url,
    }
    MANIFEST.write_text(json.dumps(data, indent=2))
