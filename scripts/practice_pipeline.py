#!/usr/bin/env python3
"""Practice-clip pipeline driver (one clip end to end, all local).

  1. normalize the screen recording to constant 30fps (VFR 250fps breaks
     frame-count math downstream)
  2. wait for small + drone-v4 transcripts, run the hybrid alignment
  3. SmartCut X professional plan (silence/breath trims)
  4. creative render: cuts + transitions, measured audio cleanup, speaker
     reframe (matte-tracked pan), measured lighting, captions, cards,
     SFX, auto text-behind-subject, loudness master gate
  5. frame extraction for the eyeball check

Usage: practice_pipeline.py TAG RAW_VIDEO
"""
import hashlib
import dataclasses
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

NB = Path(os.environ.get("PRACTICE_DIR", "/tmp/nb"))
NB.mkdir(parents=True, exist_ok=True)
REPO = Path(__file__).resolve().parent.parent


def wait_file(p: Path, timeout: int = 7200) -> bool:
    t0 = time.time()
    while not p.exists():
        if time.time() - t0 > timeout:
            return False
        time.sleep(20)
    return True


def main() -> int:
    tag, raw = sys.argv[1], sys.argv[2]
    norm = NB / f"{tag}_norm.mp4"
    source_hash = hashlib.sha256()
    with open(raw, "rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            source_hash.update(chunk)
    source_key = source_hash.hexdigest()
    source_marker = NB / f"{tag}_source_sha256.txt"
    if not norm.exists() or not source_marker.exists() or source_marker.read_text() != source_key:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", raw,
                        "-vf", "fps=30", "-c:v", "libx264", "-crf", "18",
                        "-preset", "medium", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-b:a", "192k", str(norm)],
                       check=True)
        source_marker.write_text(source_key)

    draft = os.environ.get("PRACTICE_DRAFT") == "1"
    small = NB / f"{tag}_transcript_small.json"
    dref = NB / f"{tag}_drone_ref.json"
    corr = NB / f"{tag}_transcript_corrected.json"
    audit = NB / f"{tag}_transcript_audit.json"
    existing_reviewed = (json.loads(corr.read_text()).get("caption_reviewed") is True
                         if corr.exists() else False)
    if existing_reviewed:
        # Manual review is more authoritative than either ASR model. Never
        # overwrite it just because a developer reruns with --draft.
        pass
    elif draft and not dref.exists():
        # fast draft: whisper-small words straight through, labeled draft
        corr.write_text(small.read_text())
        audit.write_text(json.dumps({"draft": True, "mode": "whisper-small",
                                     "note": "no drone-v4 reference; captions are draft quality"},
                                    ensure_ascii=False, indent=1))
    else:
        if not wait_file(dref):
            print(f"FATAL: {dref} never arrived")
            return 2
        if not corr.exists():
            subprocess.run([sys.executable, str(REPO / "scripts/asr_hybrid.py"),
                            str(small), str(dref), str(corr), str(audit)],
                           check=True)

    sc_path = NB / f"{tag}_sc.json"
    # Plans created before the quiet-speech guard must never be reused.
    plan_key = hashlib.sha256((source_key + corr.read_text() + "activity-veto-60db-v1").encode()).hexdigest()
    old_key = json.loads(sc_path.read_text()).get("cache_key") if sc_path.exists() else None
    if old_key != plan_key:
        from editmind import smartcutx
        tr = json.loads(corr.read_text())
        words = [w for sg in tr["segments"] for w in sg.get("words", [])]
        plan = smartcutx.analyze_and_plan(str(norm), words, "professional")
        plan["cache_key"] = plan_key

        def _ser(o):
            if hasattr(o, "to_dict"):
                return o.to_dict()
            if dataclasses.is_dataclass(o):
                return dataclasses.asdict(o)
            raise TypeError(type(o).__name__)
        sc_path.write_text(json.dumps(plan, ensure_ascii=False, indent=1,
                                      default=_ser))

    from editmind import av_enhance
    from editmind.media import probe
    info = probe(str(norm))
    pf_path = NB / f"{tag}_prefilter.txt"
    light_marker = NB / f"{tag}_lighting_source.txt"
    if not pf_path.exists() or not light_marker.exists() or light_marker.read_text() != source_key:
        filt, lstats = av_enhance.lighting_filter(str(norm), info.duration)
        pf_path.write_text(filt)
        (NB / f"{tag}_lighting.json").write_text(json.dumps(lstats))
        light_marker.write_text(source_key)
    prefilter = pf_path.read_text().strip()

    reviewed = json.loads(corr.read_text()).get("caption_reviewed") is True
    env = dict(os.environ)
    env.update({
        "CD_VIDEO": str(norm),
        "CD_SC_PLAN": str(sc_path),
        "CD_TRANSCRIPT": str(corr),
        "CD_BASE": str(NB / f"{tag}_base.mp4"),
        "CD_FINAL": str(NB / f"{tag}_final.mp4"),
        "CD_MANIFEST": str(NB / f"{tag}_manifest.json"),
        "CD_WORKDIR": str(NB / f"{tag}_work"),
        "CD_CARDS": str(NB / f"{tag}_cards"),
        "CD_ENHANCE_AUDIO": "1",
        "CD_RESTRAINED": "1" if draft or not reviewed else "0",
        "CD_REFRAME": "1" if os.environ.get("PRACTICE_VERIFIED_SPEAKER") == "1" else "0",
        "CD_TEXT_BEHIND_SEGMENTS": "" if draft or not reviewed else "auto",
        "CD_PREFILTER": prefilter,
    })
    r = subprocess.run([sys.executable, str(REPO / "scripts/creative_render.py")],
                       env=env, capture_output=True, text=True)
    (NB / f"{tag}_render.log").write_text(r.stdout[-8000:] + "\n=== STDERR ===\n"
                                          + r.stderr[-8000:])
    if r.returncode != 0:
        print(f"RENDER FAILED for {tag}; see {tag}_render.log")
        return 1

    # frame checks: emerge moment + hold + two general frames
    man = json.loads((NB / f"{tag}_manifest.json").read_text())
    tbs = man["tracks"].get("V7", {}).get("plan", [])
    final = NB / f"{tag}_final.mp4"
    fdur = probe(str(final)).duration
    shots = {"start": 1.0, "mid": fdur / 2, "late": fdur * 0.8}
    if tbs:
        shots["emerge_mid"] = (tbs[0]["emerge_start"]
                               + tbs[0]["emerge_end"]) / 2
        shots["hold"] = min(tbs[0]["hold_until"] - 0.3, fdur - 0.3)
    for name, t in shots.items():
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error",
                        "-ss", f"{t:.2f}", "-i", str(final),
                        "-frames:v", "1", str(NB / f"{tag}_check_{name}.png")],
                       check=True)
    print(json.dumps({"tag": tag, "final": str(final),
                      "duration": info.duration,
                      "tbs": tbs and tbs[0]["term"],
                      "shots": {k: round(v, 2) for k, v in shots.items()}},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
