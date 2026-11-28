"""Effect adapters, Director auto-discovery, and the preview gallery.

Auto-discovery: the Director never holds a hardcoded effect list. This
module derives the executable effect set from the registry at call time,
so any skill that reaches an executable status (with a resolvable
implementation_ref) becomes available without prompt or code edits.

Preview gallery: every visual executable skill gets a real rendered
preview on a synthetic source, so a human can see what the effect does
without supplying footage. Non-visual skills contribute their measured
report artifact instead. Nothing is marked preview-able without a
rendered file.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from .. import chromax
from ..media import MediaError, probe, require_tool
from ..timeline import Clip, Timeline

EXECUTABLE_STATUSES = ("UNIT_TESTED", "INTEGRATION_TESTED", "GPU_VALIDATED",
                       "HUMAN_REVIEWED")

FIXTURES = Path(__file__).resolve().parent.parent.parent / "tests" / "fixtures"

# his Effect Capability Matrix labels, mapped from registry statuses
MATRIX_LABELS = {
    "RESEARCHED": "Researched",
    "SPECIFIED": "Specified",
    "IMPLEMENTING": "Implemented",
    "IMPLEMENTED": "Implemented",
    "UNIT_TESTED": "Render tested",
    "INTEGRATION_TESTED": "Render tested",
    "GPU_VALIDATED": "GPU validated",
    "HUMAN_REVIEWED": "Human reviewed",
    "BLOCKED": "Blocked",
    "UNSUPPORTED": "Unsupported",
}


def discover_effects(registry) -> list[dict]:
    """Auto-discovery: every currently executable skill, straight from the
    registry. The Director calls this; new skills appear the moment their
    status becomes executable."""
    found = []
    for s in list(registry.skills.values()) + list(registry.extensions.values()):
        if s["implementation_status"] in EXECUTABLE_STATUSES and \
                s.get("implementation_ref"):
            found.append({
                "skill_id": s["skill_id"], "name": s["name"],
                "category": s["category"],
                "status": s["implementation_status"],
                "implementation_ref": s["implementation_ref"],
            })
    return sorted(found, key=lambda e: e["skill_id"])


def av_source(out: str, duration: float = 4.0, size: str = "640x360",
              fps: int = 24) -> str:
    """Synthetic AV preview source: testsrc2 video + tone audio with two
    real silence gaps (for silence/clipping/loudness previews)."""
    require_tool("ffmpeg")
    proc = subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
         "-f", "lavfi", "-i", f"testsrc2=size={size}:rate={fps}:duration={duration}",
         "-f", "lavfi", "-i",
         f"sine=frequency=440:duration={duration},"
         f"volume=enable='between(t,1.0,1.8)+between(t,2.6,3.2)':volume=0",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", out],
        capture_output=True, text=True)
    if proc.returncode != 0:
        raise MediaError(f"ffmpeg failed: {proc.stderr[-400:]}")
    return out


def _full_timeline(src: str) -> Timeline:
    info = probe(src)
    return Timeline(source_path=src,
                    clips=[Clip(source_start=0.0, source_end=info.duration)])


def render_preview(registry, skill_id: str, workdir: str) -> dict:
    """Render one skill's preview. Returns {artifacts, visual, note}.
    Raises KeyError for skills with no executable preview path."""
    from . import impl_basic, impl_chromax
    from ..captions import wrap_for_burn
    from ..render import render
    from ..roughcut import build_rough_cut
    from ..silence import detect_silences

    wd = Path(workdir)
    wd.mkdir(parents=True, exist_ok=True)
    av = str(wd / "preview_src.mp4")
    if not Path(av).exists():
        av_source(av)

    if skill_id == "SKILL_002":
        fx = FIXTURES / "egyptian_arabic_sample.mp3"
        from ..transcribe import transcribe
        tr = transcribe(str(fx), model_size="tiny")
        text = " ".join(w.word for s in tr.segments for w in s.words)
        out = wd / "SKILL_002_transcript.txt"
        out.write_text(text)
        return {"artifacts": [str(out)], "visual": False,
                "note": "transcript text of the licensed Egyptian Arabic fixture"}
    if skill_id == "SKILL_021":
        info = probe(av)
        silences = detect_silences(av)
        tl = build_rough_cut(av, info.duration, silences)
        out = str(wd / "SKILL_021_rough_cut.mp4")
        return {"artifacts": [render(tl, out)["output"]], "visual": True,
                "note": f"{len(silences)} silence gaps removed from the synthetic source"}
    if skill_id in ("SKILL_081", "SKILL_134", "SKILL_137", "SKILL_359",
                    "SKILL_424"):
        fn = {"SKILL_081": impl_basic.punch_in,
              "SKILL_134": impl_basic.speed_ramp,
              "SKILL_137": impl_basic.freeze_frame,
              "SKILL_359": impl_basic.loudness_normalize,
              "SKILL_424": impl_basic.convert_9_16}[skill_id]
        out = str(wd / f"{skill_id}_preview.mp4")
        ctx = {"input": av, "output": out}
        if skill_id == "SKILL_081":
            fn(ctx, start=1.0, end=2.0, zoom=1.5)
        elif skill_id == "SKILL_137":
            fn(ctx, at=1.5, hold=1.0)
        else:
            fn(ctx)
        return {"artifacts": [out], "visual": True, "note": "synthetic AV source"}
    if skill_id in ("SKILL_141", "SKILL_158"):
        arabic = skill_id == "SKILL_158"
        text = ("أهلاً بيك في EditMind دي تجربة حقيقية للترجمة"
                if arabic else "This is a real captions preview render.")
        wrapped = wrap_for_burn(text)
        srt = wd / f"{skill_id}.srt"
        srt.write_text("1\n00:00:00,500 --> 00:00:03,500\n" + wrapped + "\n")
        out = str(wd / f"{skill_id}_preview.mp4")
        tl = _full_timeline(av)
        render(tl, out, captions_srt=str(srt))
        return {"artifacts": [out], "visual": True,
                "note": ("Arabic bidi burn-in (RLE..PDF wrap)" if arabic
                         else "SRT burn-in")}
    if skill_id in ("SKILL_281", "SKILL_282", "SKILL_285"):
        green = str(wd / "preview_green.mp4")
        if not Path(green).exists():
            chromax.generate_synthetic_green(green, duration=2.0,
                                             size="320x180")
        if skill_id == "SKILL_281":
            out = str(wd / "SKILL_281_matte.mp4")
            impl_chromax.green_screen_removal({"input": green, "output": out})
        elif skill_id == "SKILL_282":
            mov = str(wd / "SKILL_282_foreground.mov")
            impl_chromax.chroma_key({"input": green, "output": mov})
            # checkerboard backdrop so the real alpha is visible in players
            out = str(wd / "SKILL_282_foreground_preview.mp4")
            subprocess.run(
                ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                 "-f", "lavfi", "-i",
                 "nullsrc=size=320x180:rate=24:duration=2,"
                 "geq=lum='if(mod(floor(X/20)+floor(Y/20),2),200,110)':cb=128:cr=128",
                 "-i", mov, "-filter_complex",
                 "[0:v][1:v]overlay=0:0:format=yuv420[v]", "-map", "[v]",
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", out],
                check=True)
        else:
            out = str(wd / "SKILL_285_composite.mp4")
            bg = str(wd / "preview_bg.mp4")
            if not Path(bg).exists():
                subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel",
                                "error", "-f", "lavfi", "-i",
                                "gradients=size=320x180:duration=2:rate=24",
                                "-c:v", "libx264", "-preset", "veryfast",
                                "-pix_fmt", "yuv420p", bg], check=True)
            impl_chromax.background_replacement(
                {"input": green, "background": bg, "output": out})
        return {"artifacts": [out], "visual": True,
                "note": "synthetic green-screen source"}
    if skill_id == "SKILL_901":
        out = str(wd / "SKILL_901_render.mp4")
        return {"artifacts": [render(_full_timeline(av), out)["output"]],
                "visual": True, "note": "validated MP4 render"}
    if skill_id == "SKILL_902":
        from ..hardware import doctor_json
        out = wd / "SKILL_902_hardware.json"
        out.write_text(doctor_json())
        return {"artifacts": [str(out)], "visual": False,
                "note": "hardware capability report (GPU unvalidated here)"}
    if skill_id == "SKILL_905":
        out = wd / "SKILL_905_clipping.json"
        out.write_text(json.dumps(
            impl_basic.clipping_report({"input": av,
                                        "output": str(wd / "unused.json")}),
            indent=1))
        return {"artifacts": [str(out)], "visual": False,
                "note": "audio clipping measurement report"}
    raise KeyError(f"no preview path for {skill_id}")


def render_gallery(registry, workdir: str) -> dict:
    """Render previews for every discoverable effect; write gallery.md.
    Skills without a preview path are listed as skipped with the reason."""
    wd = Path(workdir)
    wd.mkdir(parents=True, exist_ok=True)
    entries, skipped = [], []
    for e in discover_effects(registry):
        try:
            p = render_preview(registry, e["skill_id"], str(wd))
            entries.append({**e, **p})
        except KeyError as exc:
            skipped.append({**e, "reason": str(exc)})
        except Exception as exc:  # honest: record the failure, keep going
            skipped.append({**e, "reason": f"preview failed: {exc}"})
    lines = ["# Effect preview gallery", "",
             "Every entry is a real rendered artifact from the current "
             "registry. Non-visual skills ship their measured report.", ""]
    for e in entries:
        lines.append(f"## {e['skill_id']} — {e['name']} [{e['status']}]")
        lines.append(f"- {e['note']}")
        for a in e["artifacts"]:
            lines.append(f"- `{a}`")
        lines.append("")
    if skipped:
        lines += ["## Skipped", ""]
        for s in skipped:
            lines.append(f"- {s['skill_id']} {s['name']}: {s['reason']}")
    (wd / "gallery.md").write_text("\n".join(lines) + "\n")
    return {"rendered": entries, "skipped": skipped,
            "gallery": str(wd / "gallery.md")}


def capability_matrix(registry) -> str:
    """The Effect Capability Matrix with his status labels, computed from
    the live registry. Counts are always real."""
    rows = {}
    for s in list(registry.skills.values()) + list(registry.extensions.values()):
        label = MATRIX_LABELS.get(s["implementation_status"],
                                  s["implementation_status"])
        rows.setdefault(s["category"], {})[s["skill_id"]] = (
            s["name"], label)
    lines = ["# Effect Capability Matrix", "",
             "Statuses: Researched < Specified < Implemented < Render tested "
             "< GPU validated < Human reviewed. GPU rows are unvalidated "
             "until benchmarked on the user's RTX 4050.", ""]
    totals: dict[str, int] = {}
    for cat in sorted(rows):
        lines.append(f"## {cat}")
        for sid in sorted(rows[cat]):
            name, label = rows[cat][sid]
            lines.append(f"- {sid} {name} — {label}")
            totals[label] = totals.get(label, 0) + 1
        lines.append("")
    lines.append("## Totals")
    for label, n in sorted(totals.items(), key=lambda x: -x[1]):
        lines.append(f"- {label}: {n}")
    return "\n".join(lines) + "\n"
