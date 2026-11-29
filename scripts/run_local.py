#!/usr/bin/env python3
"""Run EditMind AI on one clip. Heavy steps (ASR, matting) use the GPU when
one is available, CPU otherwise. Prints the results folder at the end.

Usage:
    python3 scripts/run_local.py path/to/clip.mp4 [out_dir] [--draft]

    --safe-preview  preserve the full source, no ASR/captions/crops/cuts;
                    mildly level audio and write an honest review manifest

    --draft   skip the drone-v4 reference pass (faster, captions are
              whisper-small draft quality)
"""
import json
import hashlib
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))


def pick_device() -> str:
    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count() > 0:
            return "cuda"
    except Exception:
        pass
    return "cpu"


def main() -> int:
    args = [a for a in sys.argv[1:] if a not in ("--draft", "--safe-preview")]
    draft = "--draft" in sys.argv
    if not args or "--help" in args or "-h" in args:
        print(__doc__)
        return 2
    clip = Path(args[0]).expanduser().resolve()
    if not clip.exists():
        print(f"no such file: {clip}")
        return 2
    out = Path(args[1]).expanduser() if len(args) > 1 else Path("output") / clip.stem
    if not out.is_absolute():
        out = (Path.cwd() / out).resolve()
    out.mkdir(parents=True, exist_ok=True)

    if "--safe-preview" in sys.argv:
        return subprocess.run([sys.executable, str(REPO / "scripts/preserve_preview.py"),
                               str(clip), str(out / "clip_preserved.mp4")]).returncode

    device = pick_device()
    print(f"[run_local] device: {device}")
    print(f"[run_local] output: {out}")

    digest = hashlib.sha256()
    with clip.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    source_key = digest.hexdigest()
    marker = out / "source_sha256.txt"
    if not marker.exists() or marker.read_text() != source_key:
        import time
        # Preserve old evidence, but do not reuse another source's audio/text.
        stamp = time.time_ns()
        for old in [out / "audio.wav", *out.glob("clip_*.json")]:
            if old.exists():
                old.rename(old.with_name(old.name + f".source-change-{stamp}.bak"))
        marker.write_text(source_key)

    wav = out / "audio.wav"
    if not wav.exists():
        print("[run_local] extracting audio")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(clip),
                        "-ac", "1", "-ar", "16000", str(wav)], check=True)

    small = out / "clip_transcript_small.json"
    previous = json.loads(small.read_text()) if small.exists() else {}
    if previous.get("settings", {}).get("vad_filter") is not False:
        print("[run_local] whisper-small transcript (word timings)")
        from editmind.transcribe import transcribe
        tr = transcribe(str(wav), language="ar", device=device,
                        compute_type="float16" if device == "cuda" else "int8")
        small.write_text(json.dumps(tr.to_dict(), ensure_ascii=False, indent=1))
        # Derived text and cuts must not retain the old incomplete VAD result.
        corrected = out / "clip_transcript_corrected.json"
        reviewed = (json.loads(corrected.read_text()).get("caption_reviewed") is True
                    if corrected.exists() else False)
        # On the same source, reviewed words outrank regenerated ASR. The
        # source-change block above already archives reviews from other media.
        suffixes = ("sc.json",) if reviewed else (
            "transcript_corrected.json", "transcript_audit.json", "sc.json")
        for suffix in suffixes:
            stale = out / f"clip_{suffix}"
            if stale.exists():
                import time
                stale.rename(stale.with_name(stale.name + f".pre-quiet-fix-{time.time_ns()}.bak"))

    dref = out / "clip_drone_ref.json"
    if not draft and not dref.exists():
        print("[run_local] drone-v4 reference transcript "
              "(AbdelrhmanX2/drone-transcripter-4)")
        from transformers import pipeline
        asr = pipeline("automatic-speech-recognition",
                       model="AbdelrhmanX2/drone-transcripter-4",
                       model_kwargs={"subfolder": "drone-transcripter-v4"},
                       device=0 if device == "cuda" else -1)
        text = asr(str(wav),
                   generate_kwargs={"language": "ar", "task": "transcribe"})["text"]
        dref.write_text(json.dumps(
            {"text": text, "model": "AbdelrhmanX2/drone-transcripter-4 (transformers)"},
            ensure_ascii=False))

    env = dict(os.environ)
    env["PRACTICE_DIR"] = str(out)
    if draft:
        env["PRACTICE_DRAFT"] = "1"
    print("[run_local] editing pipeline (cuts, audio, lighting, reframe, "
          "captions, render)")
    r = subprocess.run([sys.executable,
                        str(REPO / "scripts" / "practice_pipeline.py"),
                        "clip", str(clip)], env=env)
    if r.returncode != 0:
        print(f"[run_local] FAILED — see {out}/clip_render.log")
        return r.returncode

    final = out / "clip_final.mp4"
    print()
    print("=" * 60)
    print(f"DONE.  Result video:  {final}")
    print(f"Manifest (proof):   {out}/clip_manifest.json")
    print(f"Check frames:       {out}/clip_check_*.png")
    print("All files:")
    for p in sorted(out.glob("clip_*")):
        print(f"  {p.stat().st_size / 1e6:8.1f} MB  {p.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
