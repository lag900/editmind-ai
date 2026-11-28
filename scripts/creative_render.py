#!/usr/bin/env python3
"""Phase 5 first multi-track output: Creative Director plan -> real render.

Pipeline (everything measured, everything in the manifest):
  1. SmartCut X professional timeline (existing measured plan).
  2. Executor renders V1 concat + TransitionX GLSL transitions + A1
     crossfades; its report says which junctions ACTUALLY executed.
  3. Creative Director: semantic segmentation of the transcript,
     per-segment visual decision, SoundX entrance sounds for graphic
     events and transition sounds where TransitionX fired.
  4. Post-pass: V3 generated cards (original local graphics, verified
     fonts) + V5 TypeX captions + A3 sfx mixed under speech.
  5. Manifest: every track entry with source, licence, timing, and the
     executor's per-cut records as render proof.

Output: /tmp/cd_final.mp4 + /tmp/cd_manifest.json
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/home/sandbox/editmind-ai")

from editmind import creative_director as cd
from editmind import gfx, soundx
from editmind.captions import _chunk_words, to_ass_typex
from editmind.render_reliable import render_chunked
from editmind.executor import Executor
from editmind.media import probe
from editmind.timeline import Clip, Timeline

VIDEO = "/tmp/hashmap_raw.mp4"
SC_PLAN = "/tmp/smartcut_professional.json"
TRANSCRIPT = "/tmp/cd_transcript.json"
BASE = "/tmp/cd_base.mp4"
FINAL = "/tmp/cd_final.mp4"
MANIFEST = "/tmp/cd_manifest.json"
WORKDIR = "/tmp/cd_work"
CARDS = Path("/tmp/cd_cards")


def speaker_side(video: str, t0: float, t1: float) -> str:
    """Measured composition: skin-tone centroid over sampled frames in the
    card window -> card goes to the OPPOSITE side (never cover the face).
    Generic YCbCr skin mask, no model, no download."""
    import numpy as np
    from PIL import Image
    xs = []
    for t in (t0 + 0.5, (t0 + t1) / 2, max(t0 + 0.5, t1 - 0.5)):
        p = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss",
                            f"{t:.2f}", "-i", video, "-frames:v", "1",
                            "-f", "image2pipe", "-vcodec", "png", "-"],
                           capture_output=True)
        if p.returncode != 0 or not p.stdout:
            continue
        im = np.asarray(Image.open(__import__("io").BytesIO(p.stdout))
                        .convert("YCbCr"), dtype=np.int16)
        cb, cr = im[..., 1], im[..., 2]
        mask = (cr >= 140) & (cr <= 175) & (cb >= 80) & (cb <= 125)
        if mask.mean() > 0.005:
            ys, xs_ = np.nonzero(mask)
            xs.append(float(xs_.mean()) / im.shape[1])
    if not xs:
        return "right"
    return "left" if sum(xs) / len(xs) > 0.5 else "right"


def main():
    sc = json.load(open(SC_PLAN))
    clips = [Clip.from_dict(c) for c in sc["clips"]]
    timeline = Timeline(source_path=VIDEO, clips=clips)
    info = probe(VIDEO)

    # --- 1+2: V1 + TransitionX + A1 --------------------------------------
    RCACHE = "/tmp/cd_base.report.json"
    if Path(BASE).exists() and Path(RCACHE).exists():
        cached = json.load(open(RCACHE))
        res, exec_report = cached["res"], cached["report"]
    else:
        ex = Executor(transition_duration=0.6)
        res = ex.render_with_transitions(timeline, BASE, WORKDIR)
        exec_report = ex.report()
        json.dump({"res": res, "report": exec_report,
                   "transition_duration": ex.transition_duration if hasattr(ex, "transition_duration") else 0.6}, open(RCACHE, "w"))
    applied = exec_report["applied"]
    junctions = {}  # clip index -> transition midpoint output t
    for r in applied:
        i = int(r["name"].split("->")[0].replace("cut", "").strip())
        junctions[i] = r["data"].get("transition_midpoint_output_t")

    # --- 3: Creative Director plan ---------------------------------------
    tr = json.load(open(TRANSCRIPT))
    segments = cd.segment_semantically(tr["segments"])
    decisions = cd.plan_visuals(segments)
    transitioned = set(junctions)
    mapping = cd.source_to_output_map(sc["clips"], transitioned, 0.6)
    dur = res["duration"]

    index = soundx.load_index()
    LIB = Path("/home/sandbox/editmind-ai/assets/library")
    def _abs(sp):
        return sp if Path(sp).is_absolute() else str(LIB / sp)
    recent = soundx.recent_ids()
    cards, sfx = [], []
    for si, (seg, dec) in enumerate(zip(segments, decisions)):
        pieces = _map_interval(seg.start, seg.end, mapping)
        o0 = pieces[0][0] if pieces else None
        o1 = pieces[-1][1] if pieces else None
        entry = {"segment": si, "source_span": [round(seg.start, 2),
                 round(seg.end, 2)], "output_span": [o0 and round(o0, 2),
                 o1 and round(o1, 2)], "text": seg.text,
                 "latin_terms": seg.latin_terms,
                 "boundary_scores": seg.boundary_scores,
                 "visual": dec.kind, "reason": dec.reason,
                 "camera": dec.camera}
        if dec.kind != "speaker" and o0 is not None and o1 is not None:
            start = o0 + 0.25
            end = min(o1 - 0.15, start + 8.0)
            if end - start >= 1.8:
                card_path = CARDS / f"card_{si}_{dec.kind}.png"
                side = speaker_side(BASE, start, end)
                g = gfx.make_card(dec.kind, dec.title, dec.body, card_path,
                                  size=(info.width, info.height), side=side)
                # rawvideo RGBA copy: ffmpeg decodes it per looped frame at
                # memcpy cost instead of a full PNG decode per frame
                raw = card_path.with_suffix(".mov")
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i",
                                str(card_path), "-c:v", "rawvideo",
                                "-pix_fmt", "rgba", str(raw)], check=True)
                g["path"] = str(raw)
                snd = soundx.select_sound(
                    index, sound_type=dec.sound, feeling="calm",
                    max_duration=1.6, recent_ids=recent)
                if snd is None:
                    snd = soundx.select_sound(index, sound_type=dec.sound,
                                              max_duration=2.0,
                                              recent_ids=recent)
                cards.append({"segment": si, **g, "start": round(start, 3),
                              "end": round(end, 3), "title": dec.title,
                              "reason": dec.reason})
                if snd:
                    recent.add(snd["asset_id"])
                    sfx.append({"event": f"card_{si}_entrance",
                                "sound": dec.sound, "at": round(start, 3),
                                "asset_id": snd["asset_id"],
                                "path": _abs(snd["path"]),
                                "licence": snd.get("licence")})
                entry["card"] = cards[-1]["path"]
        seg_out = entry.pop("output_span")
        entry["output_span"] = seg_out
    for i, mid in junctions.items():
        snd = soundx.select_sound(index, sound_type="whoosh",
                                  max_duration=1.2, recent_ids=recent)
        if snd:
            recent.add(snd["asset_id"])
            sfx.append({"event": f"transition_cut_{i}", "sound": "whoosh",
                        "at": round(max(0.0, mid - 0.15), 3),
                        "asset_id": snd["asset_id"], "path": _abs(snd["path"]),
                        "licence": snd.get("licence")})

    # --- V5 captions (TypeX positioned emitter, real word timings) -------
    words = []
    for s in tr["segments"]:
        for w in s.get("words", []):
            pieces = _map_interval(w["start"], w["end"], mapping)
            if not pieces:
                continue
            # A word straddling a SmartCut boundary maps to TWO pieces;
            # emitting both prints the word twice at adjacent positions
            # (garbled overlap). Keep it once, anchored at its start.
            ws = pieces[0][0]
            we = pieces[0][1] if len(pieces) == 1 else pieces[0][0] + max(
                0.08, (w["end"] - w["start"]) * 0.5)
            words.append({"start": ws, "end": we, "word": w["word"]})
    cues = _chunk_words(sorted(words, key=lambda x: x["start"]))
    ass_path = Path("/tmp/cd_captions.ass")
    ass_path.write_text(to_ass_typex(cues, (info.width, info.height),
                                     category="educational"))

    # --- 4: post-pass render ---------------------------------------------
    inputs = [BASE]
    fc = []
    chain = "[0:v]"
    loop_inputs = set()
    for ci, card in enumerate(cards):
        inputs.append(card["path"])
        loop_inputs.add(len(inputs) - 1)
        idx = ci + 1
        st, en = card["start"], card["end"]
        fc.append(f"[{idx}:v]format=rgba,fade=t=in:st={st}:d=0.35:alpha=1,"
                  f"fade=t=out:st={en - 0.3}:d=0.3:alpha=1,"
                  f"setpts=PTS-STARTPTS[c{ci}]")
        fc.append(f"{chain}[c{ci}]overlay=0:0:enable='between(t,{st},{en})'"
                  f"[v{ci}]")
        chain = f"[v{ci}]"
    fc.append(f"{chain}subtitles='{ass_path}':fontsdir=/home/sandbox/.fonts"
              f"[vout]")
    sfx_inputs = []
    for se in sfx:
        inputs.append(se["path"])
        sfx_inputs.append((len(inputs) - 1, se["at"]))
    abase = "[0:a]"
    if sfx_inputs:
        mix_in = ["[0:a]"]
        for si_, (idx, at) in enumerate(sfx_inputs):
            ms = int(round(at * 1000))
            fc.append(f"[{idx}:a]volume=0.30,adelay={ms}|{ms}[s{si_}]")
            mix_in.append(f"[s{si_}]")
        fc.append("".join(mix_in) +
                  f"amix=inputs={len(mix_in)}:duration=first:normalize=0"
                  f"[aout]")
        amap = "[aout]"
    else:
        amap = abase
    in_args = []
    for ii, ip in enumerate(inputs):
        in_args += (["-stream_loop", "-1"]
                    if ii in loop_inputs else []) + ["-i", ip]
    cmd = (["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
           + in_args
           + ["-filter_complex", ";".join(fc), "-map", "[vout]",
              "-map", amap, "-c:v", "libx264", "-crf", "20",
              "-preset", "ultrafast", "-c:a", "aac", "-b:a", "160k",
              "-movflags", "+faststart", FINAL])
    json.dump(cmd, open("/tmp/cd_cmd.json", "w"))
    # Chunked, validated render (Phase 5B section 10): the graph has
    # infinite -stream_loop inputs, so an unbounded output never
    # terminates; and a sandbox kill mid-write must never pass as final.
    report = render_chunked(
        lambda s_, e_, out_: _chunk_cmd(cmd, str(ass_path), s_, e_, out_),
        FINAL, res["duration"], info.fps or 30.0, WORKDIR + "/chunks")
    if not report.ok:
        print("render failed integrity validation")
        sys.exit(1)
    fin = probe(FINAL)

    # --- 5: manifest ------------------------------------------------------
    manifest = {
        "video": VIDEO, "output": FINAL,
        "duration": fin.duration, "resolution": [fin.width, fin.height],
        "tracks": {
            "V1": {"content": "original footage, SmartCut X professional",
                   "clips": len(clips), "rendered": True},
            "V3": {"content": "generated graphic cards (original local "
                              "graphics, verified fonts)",
                   "cards": cards, "rendered": bool(cards)},
            "V5": {"content": "TypeX positioned captions",
                   "ass": str(ass_path), "cues": len(cues), "rendered": True},
            "A1": {"content": "original speech + per-cut crossfades",
                   "rendered": True},
            "A3": {"content": "SoundX events tied to visual events",
                   "events": sfx, "rendered": bool(sfx)},
            "A2": {"content": "music bed", "rendered": False,
                   "reason": "strict categories: no licensed music bed "
                             ">=20s in the library (3 'musical' assets are "
                             "stingers); silence is the honest choice"},
        },
        "semantic_segments": [
            {"segment": si, "source_span": [round(s.start, 2), round(s.end, 2)],
             "text": s.text, "latin_terms": s.latin_terms,
             "boundary_scores": s.boundary_scores,
             "visual": d.kind, "reason": d.reason, "camera": d.camera}
            for si, (s, d) in enumerate(zip(segments, decisions))],
        "transitions": {"executor": res, "report": exec_report},
        "smartcut": {"profile": sc["profile"],
                     "removed_seconds": sc["removed_seconds"],
                     "pacing_gate": sc["pacing_gate"]},
        "base_render": {"file": BASE, "drift": res["drift"]},
    }
    json.dump(manifest, open(MANIFEST, "w"), ensure_ascii=False, indent=1)
    print("OK", FINAL, f"{fin.duration:.1f}s",
          f"cards={len(cards)} sfx={len(sfx)} transitions={res['transitions_executed']}")


def _chunk_cmd(full_cmd: list, ass_path: str, start: float, end: float,
               out: str) -> list:
    """Rebase the full post-pass command to [start, end): input-seek the
    base video, shift every time-based filter expression and the ASS cue
    times by -start, and bound the output with -t (mandatory: the looped
    card inputs are infinite, so the graph never EOFs on its own)."""
    import re
    from pathlib import Path
    cmd = list(full_cmd)
    i = cmd.index(BASE)
    cmd = cmd[:i - 1] + ["-ss", f"{start:.3f}"] + cmd[i - 1:]
    fc_i = cmd.index("-filter_complex") + 1
    fc = cmd[fc_i]
    fc = re.sub(r"st=([0-9.]+)",
                lambda m: f"st={max(0.0, float(m.group(1)) - start):.3f}", fc)
    fc = re.sub(r"between\(t,([0-9.]+),([0-9.]+)\)",
                lambda m: (f"between(t,{float(m.group(1)) - start:.3f},"
                           f"{float(m.group(2)) - start:.3f})"), fc)
    fc = re.sub(r"adelay=(\d+)\|(\d+)",
                lambda m: (f"adelay={max(0, int(m.group(1)) - int(start * 1000))}"
                           f"|{max(0, int(m.group(2)) - int(start * 1000))}"), fc)

    def _shift(t: str) -> float:
        h, m, rest = t.split(":")
        sec, cs = rest.split(".")
        return int(h) * 3600 + int(m) * 60 + int(sec) + int(cs) / 100 - start

    def _fmt(v: float) -> str:
        cs = int(round((v - int(v)) * 100))
        v = int(v)
        return f"{v // 3600}:{v % 3600 // 60:02d}:{v % 60:02d}.{cs:02d}"

    lines = []
    for ln in Path(ass_path).read_text().splitlines():
        if ln.startswith("Dialogue:"):
            parts = ln.split(",", 9)
            a, b = _shift(parts[1]), _shift(parts[2])
            if b <= 0:
                continue
            parts[1], parts[2] = _fmt(max(0.0, a)), _fmt(b)
            ln = ",".join(parts)
        lines.append(ln)
    ass2 = Path(ass_path).with_name(
        Path(ass_path).stem + f"_chunk{int(start)}.ass")
    ass2.write_text("\n".join(lines) + "\n")
    fc = fc.replace(ass_path, str(ass2))
    cmd[fc_i] = fc
    while "+faststart" in cmd:
        j = cmd.index("+faststart")
        del cmd[j - 1:j + 1]
    return cmd[:-1] + ["-t", f"{end - start:.3f}", out]


def _map_interval(s, e, mapping):
    out = []
    for s0, s1, o0 in mapping:
        a, b = max(s, s0), min(e, s1)
        if a < b:
            out.append((o0 + a - s0, o0 + b - s0))
    return out


if __name__ == "__main__":
    main()
