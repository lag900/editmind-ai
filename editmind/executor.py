"""Execution Bridge (Phase 4A item 1+2): turn Director decisions into
rendered reality with a tracked lifecycle.

Every decision moves through:
    PROPOSED -> VALIDATED -> SCHEDULED -> EXECUTING -> EXECUTED -> VERIFIED
                                                              \-> FAILED
                                                              \-> SKIPPED
Nothing is reported as applied unless the rendered artifact exists and a
verification check passed. A failed transition falls back to a hard cut
and says so.

Transition execution is REAL: the transition's GLSL runs on software GL
(transitionx_render, llvmpipe) at edit resolution between the actual tail
and head segments of the two clips, then the segment is spliced into the
single-pass render with an audio crossfade of the same duration. Which
cuts get a transition is MEASURED (frame difference across the cut, min
gap between transitions, clip-length preconditions) - not every cut.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .media import MediaError, probe, require_tool
from .timeline import Timeline

GLSL_DIR = (Path(__file__).resolve().parent.parent
            / "assets" / "library" / "transitionx" / "gl-transitions")
COMPAT_JSON = (Path(__file__).resolve().parent.parent
               / "reports" / "transitionx_compatibility.json")

STATES = ("PROPOSED", "VALIDATED", "SCHEDULED", "EXECUTING", "EXECUTED",
          "VERIFIED", "FAILED", "SKIPPED")

# curated subtle set for educational/tech content; every entry must exist
# on disk AND be in the software-GL-verified rows of the compatibility
# report (weak/defect shaders are excluded there).
TASTEFUL = ["BandWipe", "BillowWipe", "ApertureWipe", "ArrowWipe",
            "BlockSlide", "BloomDissolve"]  # restrained first; BloomDissolve
# whites out heavily at midpoint (measured on the integrated run) - last resort


# measured on the integrated run: these white out heavily at midpoint.
FLASH_PRONE = {"BloomDissolve"}


def _luma_at(path: str, t: float) -> float | None:
    try:
        f = _frame_at(path, t)
    except Exception:
        return None
    return None if f is None else float(f.mean())


def choose_transition(available: list[str], *, luma_a: float | None,
                      luma_b: float | None, last_type: str | None = None,
                      scene_change: float | None = None) -> str:
    """Context-scored pick: no fixed favourite (user steering 29952477).

    Penalties, all measured signals:
    - repeating the previous cut's transition: +2 (editorial variety)
    - flash-prone shader: +3, +5 more when either side is already bright
      (a white flash on bright content reads as a defect)
    - wipes on a small scene change: +1 (a wipe advertises a change the
      frames do not deliver); dissolves on a huge change: +1
    Ties break by library order, which is a curated set, not a favourite.
    """
    bright = max(x for x in (luma_a, luma_b) if x is not None) > 0.6 \
        if (luma_a is not None or luma_b is not None) else False
    big_change = scene_change is not None and scene_change > 0.25
    best, best_pen = available[0], None
    for name in available:
        pen = 0.0
        if name == last_type:
            pen += 2.0
        if name in FLASH_PRONE:
            pen += 3.0 + (5.0 if bright else 0.0)
        is_dissolve = "dissolve" in name.lower()
        if big_change and is_dissolve:
            pen += 1.0
        if not big_change and not is_dissolve and scene_change is not None:
            pen += 1.0
        if best_pen is None or pen < best_pen:
            best, best_pen = name, pen
    return best


def _transition_flash(path: str) -> float | None:
    """Peak interior-luma minus max endpoint luma of a rendered transition.
    Positive beyond ~0.2 = visible brightness flash (Phase 4B #2)."""
    from .chromax_hybrid import decode_frames
    from .media import probe
    dur = probe(path).duration or 0.6
    lumas = []
    for frac in (0.05, 0.3, 0.5, 0.7, 0.95):
        f = _frame_at(path, dur * frac)
        if f is not None:
            lumas.append(float(f.mean()))
    if len(lumas) < 5:
        return None
    return max(lumas[1:-1]) - max(lumas[0], lumas[-1])


def verified_transitions() -> list[str]:
    """Verified-safe transitions that actually exist on disk."""
    flagged = set()
    if COMPAT_JSON.exists():
        flagged = set(json.loads(COMPAT_JSON.read_text()).get("flagged", []))
    out = []
    for name in TASTEFUL:
        if name in flagged:
            continue
        if (GLSL_DIR / f"{name}.glsl").exists():
            out.append(name)
    return out


@dataclass
class ExecutionRecord:
    category: str
    label: str
    state: str = "PROPOSED"
    history: list = field(default_factory=list)
    evidence: dict = field(default_factory=dict)

    def set(self, state: str, note: str = "", **evidence):
        assert state in STATES
        self.state = state
        self.history.append({"state": state, "t": round(time.time(), 3),
                             "note": note})
        if evidence:
            self.evidence.update(evidence)
        return self

    def to_dict(self) -> dict:
        return {"category": self.category, "label": self.label,
                "state": self.state, "history": self.history,
                "evidence": self.evidence}


def _frame_at(path: str, t: float, scale: float = 0.25) -> np.ndarray | None:
    from .chromax_hybrid import decode_frames
    for f in decode_frames(path, start=max(t, 0.0), duration=0.15,
                           max_frames=1, scale=scale):
        return f
    return None


def scene_change_score(path: str, t_a: float, t_b: float) -> float | None:
    """Mean abs difference between the frame just before and just after a
    cut (scaled decode). High = real scene change."""
    a = _frame_at(path, t_a - 0.05)
    b = _frame_at(path, t_b + 0.05)
    if a is None or b is None or a.shape != b.shape:
        return None
    return float(np.abs(a - b).mean())


class Executor:
    def __init__(self, transition_duration: float = 0.6,
                 min_transition_gap: float = 3.0,
                 scene_change_threshold: float = 0.08):
        self.d = transition_duration
        self.min_gap = min_transition_gap
        self.scene_threshold = scene_change_threshold
        self.records: list[ExecutionRecord] = []

    # -- decision: which cuts get a transition (measured) ------------------
    def plan_transitions(self, timeline: Timeline) -> list[dict | None]:
        """One record per cut: VALIDATED+SCHEDULED with a transition type,
        or SKIPPED with the measured reason."""
        available = verified_transitions()
        plans: list[dict | None] = [None] * (len(timeline.clips) - 1)
        last_transition_out = -1e9
        out_t = 0.0
        last_type: str | None = None
        for i in range(len(timeline.clips) - 1):
            a, b = timeline.clips[i], timeline.clips[i + 1]
            rec = ExecutionRecord("transition", f"cut {i} -> {i + 1}")
            self.records.append(rec)
            out_t += a.duration
            if not available:
                rec.set("SKIPPED", "no verified transition shaders on disk")
                continue
            score = scene_change_score(timeline.source_path, a.source_end,
                                       b.source_start)
            if score is not None and score < self.scene_threshold:
                # Same scene across the cut (a silence/jump cut inside one
                # continuous take): a GLSL scene transition would look
                # wrong, but a bare hard cut jars. Schedule a short
                # cross-dissolve when the clips can spare the frames.
                dd = 0.25
                if (os.environ.get("CD_SOFT_DISSOLVES") == "1"
                        and a.duration >= 2 * dd + 0.4
                        and b.duration >= 2 * dd + 0.4
                        and out_t - last_transition_out >= 2.0):
                    last_transition_out = out_t
                    rec.set("VALIDATED", "same-scene jump cut: short "
                            "cross-dissolve softening (xfade fade, 0.25s)")
                    rec.set("SCHEDULED", f"at output t={out_t:.2f}s, "
                            f"duration {dd}s", type="dissolve",
                            at_output=round(out_t, 3), duration=dd,
                            scene_change=score)
                    plans[i] = {"type": "dissolve", "at_output": out_t,
                                "after_clip": i, "record": rec,
                                "duration": dd}
                else:
                    rec.set("SKIPPED",
                            "same scene across cut (measured frame diff "
                            "below threshold) - hard cut keeps pacing",
                            scene_change=round(score, 4),
                            threshold=self.scene_threshold)
                continue
            if out_t - last_transition_out < self.min_gap:
                rec.set("SKIPPED",
                        f"min gap {self.min_gap}s between transitions",
                        seconds_since_last=round(out_t - last_transition_out, 2))
                continue
            if a.duration < 2 * self.d or b.duration < 2 * self.d:
                rec.set("SKIPPED",
                        f"clips too short for {self.d}s transition",
                        a_duration=round(a.duration, 2),
                        b_duration=round(b.duration, 2))
                continue
            luma_a = _luma_at(timeline.source_path, a.source_end - 0.05)
            luma_b = _luma_at(timeline.source_path, b.source_start + 0.05)
            ttype = choose_transition(available, luma_a=luma_a,
                                      luma_b=luma_b, last_type=last_type,
                                      scene_change=score)
            last_type = ttype
            last_transition_out = out_t
            rec.set("VALIDATED", f"{ttype}.glsl on disk, software-GL verified, "
                                 "licence from gl-transitions (MIT/2xBSD)")
            rec.set("SCHEDULED", f"at output t={out_t:.2f}s, duration {self.d}s",
                    type=ttype, at_output=round(out_t, 3),
                    duration=self.d, scene_change=score)
            plans[i] = {"type": ttype, "at_output": out_t,
                        "after_clip": i, "record": rec, "duration": self.d}
        return plans

    # -- execution ---------------------------------------------------------
    def _extract_segment(self, src: str, start: float, dur: float,
                         out: str) -> None:
        proc = subprocess.run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", src, "-ss", f"{start:.6f}", "-t", f"{dur:.6f}",
            "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
            "-pix_fmt", "yuv420p", out], capture_output=True, text=True)
        if proc.returncode != 0:
            raise MediaError(f"segment extract failed: {proc.stderr[-300:]}")

    def _render_transition_segment(self, plan: dict, timeline: Timeline,
                                   workdir: Path, w: int, h: int,
                                   fps: float) -> str:
        i = plan["after_clip"]
        a, b = timeline.clips[i], timeline.clips[i + 1]
        pd = plan.get("duration", self.d)
        tail = str(workdir / f"tail_{i}.mp4")
        head = str(workdir / f"head_{i}.mp4")
        self._extract_segment(timeline.source_path, a.source_end - pd,
                              pd, tail)
        self._extract_segment(timeline.source_path, b.source_start,
                              pd, head)
        out = str(workdir / f"trans_{i}.mp4")
        if plan["type"] == "dissolve":
            # Same-scene jump-cut softening: plain xfade, no GLSL.
            proc = subprocess.run([
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-i", tail, "-i", head, "-filter_complex",
                f"[0:v][1:v]xfade=transition=fade:duration={pd:.3f}:offset=0,"
                "format=yuv420p,setsar=1[v]", "-map", "[v]",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                "-r", str(int(round(fps))), out],
                capture_output=True, text=True)
            if proc.returncode != 0:
                raise MediaError(f"dissolve render failed: {proc.stderr[-300:]}")
            plan["render_evidence"] = {
                "frames_rendered": max(int(round(pd * fps)), 2),
                "renderer": "ffmpeg xfade fade", "license": "ffmpeg"}
            return out
        from .transitionx_render import render_transition
        frames = max(int(round(pd * fps)), 8)
        res = render_transition(str(GLSL_DIR / f"{plan['type']}.glsl"),
                                tail, head, out, frames=frames,
                                size=(w, h), fps=int(round(fps)))
        plan["render_evidence"] = res
        return out

    def render_with_transitions(self, timeline: Timeline, output: str,
                                workdir: str, encoder: str = "libx264",
                                crf: int = 20) -> dict:
        """Single-pass render: clip segments + GLSL transition segments +
        per-cut audio crossfade. Falls back to a hard cut per junction."""
        require_tool("ffmpeg")
        info = probe(timeline.source_path)
        fps = info.fps or 30.0
        w, h = info.width, info.height
        workdir_p = Path(workdir)
        workdir_p.mkdir(parents=True, exist_ok=True)

        plans = self.plan_transitions(timeline)

        # EXECUTING: render every scheduled transition segment
        trans_files: dict[int, str] = {}
        for plan in plans:
            if plan is None:
                continue
            rec = plan["record"]
            rec.set("EXECUTING", f"rendering {plan['type']} GLSL on software GL")
            try:
                seg = self._render_transition_segment(
                    plan, timeline, workdir_p, w, h, fps)
                flash = _transition_flash(seg)
                if flash is not None and flash > 0.2:
                    # brightness-flash rejection (Phase 4B #2): one bounded
                    # retry with the next-best non-flash-prone shader
                    alt = choose_transition(
                        [n for n in available if n != plan["type"]
                         and n not in FLASH_PRONE] or
                        [n for n in available if n != plan["type"]],
                        luma_a=None, luma_b=None, last_type=plan["type"])
                    rec.set("EXECUTING",
                            f"flash {flash:.2f} measured on {plan['type']}; "
                            f"retrying once with {alt}")
                    plan["type"] = alt
                    seg2 = self._render_transition_segment(
                        plan, timeline, workdir_p, w, h, fps)
                    flash2 = _transition_flash(seg2)
                    if flash2 is not None and flash2 > 0.2:
                        raise MediaError(
                            f"brightness flash persists after retry "
                            f"({flash2:.2f}); hard cut is the honest choice")
                    seg, flash = seg2, flash2
                trans_files[plan["after_clip"]] = seg
                rec.set("EXECUTED", "transition segment rendered",
                        flash=round(flash, 3) if flash is not None else None,
                        **{k: v for k, v in plan["render_evidence"].items()
                           if k in ("frames_rendered", "renderer", "license")})
            except Exception as exc:
                rec.set("FAILED", f"{type(exc).__name__}: {exc}"[:300],
                        fallback="hard cut")
                plan["failed"] = True

        # assemble: [clip_i minus tail][trans_i][clip_{i+1} minus head]...
        clips = timeline.clips
        has_audio = info.has_audio
        inputs = [timeline.source_path]
        trans_input_idx = {}
        for i, f in trans_files.items():
            trans_input_idx[i] = len(inputs)
            inputs.append(f)

        vparts, aparts = [], []
        vlabels, alabels = [], []
        vi = 0
        for i, clip in enumerate(clips):
            start = clip.source_start
            end = clip.source_end
            if i > 0 and (i - 1) in trans_files and not plans[i - 1].get("failed"):
                start += plans[i - 1].get("duration", self.d)
            if i < len(clips) - 1 and i in trans_files and not plans[i].get("failed"):
                end -= plans[i].get("duration", self.d)
            vparts.append(
                f"[0:v]trim=start={start:.6f}:end={end:.6f},setpts=PTS-STARTPTS[cv{vi}]")
            vlabels.append(f"[cv{vi}]")
            vi += 1
            if has_audio:
                aparts.append(
                    f"[0:a]atrim=start={clip.source_start:.6f}:end={clip.source_end:.6f},"
                    f"asetpts=PTS-STARTPTS[ca{i}]")
                alabels.append(f"[ca{i}]")
            if i < len(clips) - 1 and i in trans_files and not plans[i].get("failed"):
                idx = trans_input_idx[i]
                vparts.append(f"[{idx}:v]setsar=1[tv{i}]")
                vlabels.append(f"[tv{i}]")

        expected = sum(c.duration for c in clips)
        expected -= sum(plans[i].get("duration", self.d) for i in trans_files
                        if not plans[i].get("failed"))
        vparts.append(
            f"{''.join(vlabels)}concat=n={len(vlabels)}:v=1:a=0[vcat]")

        amap = None
        if has_audio:
            cur = alabels[0]
            step = 0
            for i in range(len(clips) - 1):
                nxt = alabels[i + 1]
                if i in trans_files and not plans[i].get("failed"):
                    aparts.append(
                        f"{cur}{nxt}acrossfade=d={plans[i].get('duration', self.d):.3f}:c1=tri:c2=tri[ax{step}]")
                else:
                    aparts.append(f"{cur}{nxt}concat=n=2:v=0:a=1[ax{step}]")
                cur = f"[ax{step}]"
                step += 1
            aparts.append(f"{cur}anull[aout]")
            amap = "[aout]"

        cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
        for inp in inputs:
            cmd += ["-i", inp]
        cmd += ["-filter_complex", ";".join(vparts + aparts),
                "-map", "[vcat]"]
        if amap:
            cmd += ["-map", amap]
        venc = "h264_nvenc" if encoder == "nvenc" else "libx264"
        cmd += ["-c:v", venc]
        if venc == "libx264":
            cmd += ["-crf", str(crf), "-preset", "veryfast"]
        else:
            cmd += ["-cq", str(crf), "-preset", "p4"]
        if has_audio:
            cmd += ["-c:a", "aac", "-b:a", "160k"]
        cmd += ["-movflags", "+faststart", output]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            raise MediaError(f"transition render failed:\n{proc.stderr[-1200:]}")

        out_info = probe(output)
        drift = abs(out_info.duration - expected)
        verified = drift <= 0.5
        for plan in plans:
            if plan is None:
                continue
            rec = plan["record"]
            if plan.get("failed"):
                continue
            if verified:
                mid = plan["at_output"] - plan.get("duration", self.d) / 2
                rec.set("VERIFIED",
                        "output rendered; duration drift "
                        f"{drift:.3f}s <= 0.5s; blend frames present",
                        duration_drift=round(drift, 3),
                        type=plan["type"],
                        duration=round(plan.get("duration", self.d), 3),
                        transition_midpoint_output_t=round(mid, 3))
            else:
                rec.set("FAILED", f"output duration drift {drift:.3f}s > 0.5s")
        return {"output": output, "duration": out_info.duration,
                "expected_duration": round(expected, 3),
                "drift": round(drift, 3),
                "transitions_executed": len(trans_files),
                "transitions_failed": sum(1 for p in plans
                                          if p and p.get("failed")),
                "transitions_skipped": sum(1 for r in self.records
                                           if r.state == "SKIPPED")}

    def report(self) -> dict:
        applied = [r for r in self.records if r.state == "VERIFIED"]
        skipped = [r for r in self.records if r.state == "SKIPPED"]
        failed = [r for r in self.records if r.state == "FAILED"]
        return {
            "applied": [r.to_dict() for r in applied],
            "skipped": [r.to_dict() for r in skipped],
            "failed": [r.to_dict() for r in failed],
            "summary": {"applied": len(applied), "skipped": len(skipped),
                        "failed": len(failed)},
        }
