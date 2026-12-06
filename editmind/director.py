"""AI Director: autonomous editing decisions from measured content (spec 29524945).

The Director watches the footage (probe + silence + audio + chroma stats),
DECIDES, and records every decision with its evidence. Nothing is decided
by hardcoding to a specific video: thresholds come from the style and the
measured stats. Outputs: edited video, editable timeline JSON, decision
report (JSON + Markdown).

Honestly scoped today:
- cuts, captions, music selection with ducking, chroma detection: WIRED
  and produce real output.
- transition selection: decisions are recorded with rationale; rendering
  of GLSL transitions into the edit is SPECIFIED, not yet wired into
  render(). The report says so per decision.
"""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

from . import soundx
from .audio_intel import analyze_audio
from .captions import write_captions
from .chromax_hybrid import analyze_frame, decode_frames, estimate_key_color
from .ffutil import ffpath
from .media import probe, require_tool
from .roughcut import build_rough_cut, removed_ranges
from .silence import detect_silences
from .timeline import Timeline

VERIFIED_TRANSITIONS = [
    # verified-safe subset of the 54 (see reports/transitionx_compatibility.json);
    # weak-test artifacts (Bounce, Buffering, CameraShake, CirclePacking) and the
    # real defect (CircleIris) are excluded.
    "fade", "crosswarp", "dreamy", "directionalwipe", "wind", "waterdrop",
    "simplezoom", "radial", "pixelize", "morph",
]


class Director:
    def __init__(self, style: dict | None = None):
        self.style = style or {}
        self.decisions: list[dict] = []

    def decide(self, category: str, choice, rationale: str, evidence: dict):
        self.decisions.append({
            "category": category, "choice": choice,
            "rationale": rationale, "evidence": evidence,
        })

    # -- measured scene analysis -------------------------------------------
    def analyze(self, path: str) -> dict:
        info = probe(path)
        stats = {"duration": info.duration, "has_audio": info.has_audio,
                 "width": info.width, "height": info.height}
        if info.has_audio:
            stats["audio"] = analyze_audio(path, loudness=True)
            stats["silences"] = [
                {"start": s.start, "end": s.end}
                for s in detect_silences(
                    path,
                    noise_db=self.style.get("noise_db", -35.0),
                    min_duration=self.style.get("min_silence", 0.5))]
        # chroma detection on 3 sampled frames (start/middle/end; measured)
        coverages = []
        for off in (0.0, stats["duration"] / 2, max(stats["duration"] - 1, 0)):
            for frame in decode_frames(path, start=off, duration=0.2,
                                       max_frames=1, scale=0.25):
                key = estimate_key_color(frame)
                st = analyze_frame(frame, None, key)
                coverages.append(st.chroma_coverage)
        stats["chroma_coverage_samples"] = coverages
        stats["chroma_detected"] = bool(coverages) and (
            sum(coverages) / len(coverages) > 0.35)
        return stats

    # -- decisions ----------------------------------------------------------
    def plan(self, path: str) -> dict:
        stats = self.analyze(path)
        dur = stats["duration"]

        silences = stats.get("silences", [])
        cut_silence = self.style.get("cut_silence", 0.8)
        keep = [s for s in silences if s["end"] - s["start"] >= cut_silence]
        self.decide(
            "cuts",
            f"remove {len(keep)} silent ranges (>= {cut_silence}s)",
            "silences shorter than the style threshold are kept for natural pacing",
            {"silences_found": len(silences), "removed": len(keep),
             "threshold_s": cut_silence})

        n_cuts = len(keep)
        self.decide(
            "transitions", f"per-cut selection at execution over {n_cuts} cuts",
            "the Execution Bridge measures each cut (scene-change score, clip "
            "lengths, min gap) and renders the chosen software-GL-verified "
            "GLSL transition at edit resolution; cuts that fail validation "
            "stay hard cuts. Applied-vs-skipped is in the execution report.",
            {"cuts": n_cuts, "rendered": True})

        # strict audio categories (Phase 4A item 5): a MUSIC request is
        # satisfied only by music/musical assets. Ambience, SFX, foley or
        # room tone NEVER count as music; with no real music bed the edit
        # gets silence and the decision says why.
        music = None
        tried = []
        try:
            index = soundx.load_index()
            for want in ("music", "musical"):
                tried.append(want)
                music = soundx.select_sound(
                    index, sound_type=want, min_duration=20,
                    recent_ids=soundx.recent_ids())
                if music:
                    break
        except Exception as exc:  # library missing etc.
            self.decide("music", None, f"library unavailable: {exc}", {})
        if music:
            self.decide(
                "music", music.get("path"),
                "first match from the licensed library trying types "
                f"{tried} (>=20s bed), ducked -12dB under speech "
                "(measured ducking windows)",
                {"asset_id": music.get("asset_id"),
                 "type": music.get("sound", {}).get("type"),
                 "duration": music.get("duration"),
                 "licence": music.get("licence")})
        else:
            self.decide("music", None,
                        f"SILENCE: no asset of type {tried} with >=20s "
                        "duration in the library; ambience/SFX are not music "
                        "(strict categories), so no bed was laid. Real music "
                        "needs the licensed music manifest (pending his "
                        "approval).", {})

        self.decide(
            "chroma_key", bool(stats["chroma_detected"]),
            "mean chroma coverage over sample frames vs 0.35 threshold",
            {"coverage": stats["chroma_coverage_samples"]})

        want_captions = bool(self.style.get("transcribe", False))
        self.decide(
            "captions", want_captions and stats["has_audio"],
            "style requests captions and the source has speech audio",
            {"has_audio": stats["has_audio"]})
        return {"stats": stats, "music": music}

    # -- execution ----------------------------------------------------------
    def execute(self, path: str, output: str, device: str = "cpu") -> dict:
        t0 = time.time()
        plan = self.plan(path)
        stats = plan["stats"]
        info = probe(path)

        cut_profile = self.style.get("smartcut_profile")
        smartcut_words: list[dict] | None = None
        _pacing_problem = None
        if cut_profile:
            # SmartCut X (user spec 30209217 section 3): speech-aware cuts
            # need word timings, so transcribe before cutting.
            from .transcribe import transcribe as _tr
            from .smartcutx import analyze_and_plan, build_timeline
            t_early = _tr(path, model_size=self.style.get("model", "small"),
                          device=device)
            smartcut_words = [{"start": w.start, "end": w.end, "word": w.word}
                              for s in t_early.segments for w in s.words]
            sc_plan = analyze_and_plan(path, smartcut_words, cut_profile)
            timeline = build_timeline(path, sc_plan)
            self.decide("smartcut_profile", cut_profile,
                        "breath/micropause/filler/repetition-aware cuts; "
                        "silence-only is the legacy path",
                        {"removed_seconds": sc_plan["removed_seconds"],
                         "gap_stats": sc_plan["gap_stats"],
                         "output_duration": sc_plan["output_duration"]})
            Path(output + ".smartcut.json").write_text(json.dumps(
                {**sc_plan, "clips": [c.to_dict() for c in sc_plan["clips"]]},
                indent=2, ensure_ascii=False))
            if sc_plan.get("pacing_gate") not in (None, "pass"):
                # pacing gate (voice note 30318152): a cut that rushes the
                # viewer is a reject-level quality problem
                self.decide("pacing_gate", sc_plan["pacing_gate"],
                            "cut rejected on pacing: faster than the "
                            "allowed margin vs the original",
                            sc_plan.get("pacing", {}))
                _pacing_problem = dict(sc_plan["pacing_gate"])
            else:
                _pacing_problem = None
        else:
            timeline = build_rough_cut(
                path, info.duration, _silences(stats),
                min_silence=self.style.get("cut_silence", 0.8))
        timeline_path = output + ".timeline.json"
        timeline.save(timeline_path)

        from .executor import Executor
        burn = None
        if self.style.get("transcribe") and stats["has_audio"]:
            from .transcribe import transcribe
            t = (t_early if smartcut_words is not None
                 else transcribe(path,
                                 model_size=self.style.get("model", "small"),
                                 device=device))
            profile = self.style.get("caption_profile")
            if self.style.get("burn_captions"):
                burn = output + ".burn.ass"
            cues = write_captions(
                t, timeline, srt_path=output + ".srt",
                play_res=(probe(path).width, probe(path).height))
            if burn:
                # TypeX production captions (user P0 30168649): real paired
                # fonts, resolution-aware sizing, word-by-word timing.
                from .captions import (LEGACY_PROFILE_MAP, to_ass_typex,
                                       pick_keywords)
                preset = self.style.get("typex_preset")
                category = (LEGACY_PROFILE_MAP.get(profile, profile)
                            or "educational")
                full_text = " ".join(s.text for s in t.segments)
                Path(burn).write_text(to_ass_typex(
                    cues,
                    play_res=(probe(path).width, probe(path).height),
                    preset=preset, category=category,
                    keywords=pick_keywords(full_text)))
            from .captions import validate_captions
            problems = validate_captions(cues)
            self.decide("captions_quality", "clean" if not problems else problems,
                        "cue overlap/over-length check on the burn captions",
                        {"cues": len(cues)})
            if burn and burn.endswith(".ass") and cues:
                # render-level text gate (user 30374046): burn a solid-bg
                # proof of the first cues and OCR + ink-verify it against
                # the intended strings. A failure is a quality problem,
                # never silently shipped.
                from .textgate import proof_burn_check
                verdicts = proof_burn_check(burn, cues, play_res=(
                    probe(path).width, probe(path).height))
                bad = [v for v in verdicts if not v.ok]
                self.decide("caption_text_gate",
                            "pass" if not bad else [
                                {"missing": v.missing_words,
                                 "order_ok": v.order_ok,
                                 "clipped": v.clipped} for v in bad],
                            "OCR + per-word ink check of the real burn vs "
                            "intended text (first cues)",
                            {"cues_checked": len(verdicts)})
                if bad:
                    problems.append(
                        f"caption_text_gate: {len(bad)} cue(s) failed the "
                        "render check")

            # Subtitle Awareness (user steering 29952477): coexist with
            # burned-in subtitles instead of stacking a second layer
            if burn:
                from .subtitle_awareness import (
                    tesseract_available, detect_text_overlays,
                    decide_caption_strategy)
                if tesseract_available():
                    try:
                        awareness = detect_text_overlays(path)
                        strategy = decide_caption_strategy(awareness, cues)
                        Path(output + ".subtitles.json").write_text(
                            json.dumps({"awareness": awareness,
                                        "strategy": strategy}, indent=2,
                                       ensure_ascii=False))
                        self.decide("subtitle_awareness",
                                    strategy["strategy"], strategy["reason"],
                                    {"agreement": strategy.get("agreement")})
                        if strategy["strategy"] == "preserve":
                            burn = None          # never duplicate subtitles
                            Path(output + ".burn.ass").unlink(missing_ok=True)
                            Path(output + ".burn.srt").unlink(missing_ok=True)
                        elif (strategy["placement"] == "top"
                              and burn.endswith(".ass")):
                            from .captions import (LEGACY_PROFILE_MAP,
                                                   to_ass_typex,
                                                   pick_keywords)
                            full_text = " ".join(s.text for s in t.segments)
                            Path(burn).write_text(to_ass_typex(
                                cues,
                                play_res=(probe(path).width,
                                          probe(path).height),
                                preset=self.style.get("typex_preset"),
                                category=LEGACY_PROFILE_MAP.get(
                                    profile, profile) or "educational",
                                keywords=pick_keywords(full_text),
                                placement="top"))
                    except Exception as exc:     # OCR must never kill a render
                        self.decide("subtitle_awareness", "unavailable",
                                    f"OCR check failed, burning normally: "
                                    f"{type(exc).__name__}: {exc}", {})
        executor = Executor(
            transition_duration=self.style.get("transition_duration", 0.6))
        result = executor.render_with_transitions(
            timeline, output, output + ".work",
            encoder=self.style.get("encoder", "libx264"))
        if burn:
            self._burn_captions(output, burn)
        if self.style.get("fusionx_overlay"):
            # FusionX (audit 30209217): overlay fusion was implemented but
            # never invoked by the auto flow; now a real Director stage.
            from .fusionx import apply_overlay
            ov = self.style["fusionx_overlay"]
            fused = output.replace(".mp4", ".fused.mp4")
            apply_overlay(output, ov["path"], fused,
                          mode=ov.get("mode", "screen"),
                          opacity=ov.get("opacity", 0.6))
            Path(fused).replace(output)
            self.decide("fusionx", f"{ov.get('mode', 'screen')} @ "
                        f"{ov.get('opacity', 0.6)}",
                        "light-leak/film-burn overlay fused into the render",
                        {"overlay": ov["path"]})
        execution_report = executor.report()

        music = plan["music"]
        music_out = None
        if music:
            music_out = self._mix_music(output, music, timeline, stats)

        # Quality Inspector (Phase 4B #6): measure the RENDERED video
        from .inspector import inspect, caption_gate
        final_video = music_out or output
        quality = inspect(final_video, source=path,
                          execution_report=execution_report)
        if _pacing_problem:
            quality["problems"].append(_pacing_problem)
            quality["problem_count"] = len(quality["problems"])
            quality["verdict"] = "problems found"
        # Caption Quality Gate (user P0 30168649): the burned ASS itself
        # must pass - size, safe area, real font, Arabic coverage, timing.
        if burn and Path(burn).exists():
            gate = caption_gate(
                burn, cues=cues,
                play_res=(probe(path).width, probe(path).height))
            for p in gate:
                quality["problems"].append(p)
            quality["problem_count"] = len(quality["problems"])
            quality["verdict"] = ("clean" if not quality["problems"]
                                  else "problems found")
            self.decide("caption_gate", "clean" if not gate else gate,
                        "TypeX caption quality gate on burned ASS", {})
        # When Subtitle Awareness PRESERVED embedded subtitles, the lower
        # band text is intentional - not an obstruction we caused.
        subs_path = Path(output + ".subtitles.json")
        if subs_path.exists():
            strat = json.loads(subs_path.read_text()).get("strategy", {})
            if strat.get("strategy") == "preserve":
                quality["problems"] = [
                    p for p in quality["problems"]
                    if p["check"] != "caption_obstruction"]
                quality["problem_count"] = len(quality["problems"])
                quality["verdict"] = ("clean" if not quality["problems"]
                                      else "problems found")
                quality["note"] = ("embedded subtitles preserved by "
                                   "subtitle-awareness decision; not an "
                                   "obstruction")
        Path(output + ".quality.json").write_text(
            json.dumps(quality, indent=2, ensure_ascii=False))
        self.decide("quality_inspection", quality["verdict"],
                    "rendered-video checks: black artifacts, brightness "
                    "flash, clipping, flicker, embedded captions, missing "
                    "effects",
                    {"by_check": quality["by_check"],
                     "report": output + ".quality.json"})

        report = {
            "input": path, "output": output,
            "music_mix": music_out,
            "timeline": timeline_path,
            "decisions": self.decisions,
            "execution_report": execution_report,
            "quality": quality,
            "render": result,
            "stats_keys": sorted(stats.keys()),
            "wall_seconds": round(time.time() - t0, 1),
            "device": device,
            "timing_label": "CPU (sandbox); GPU-UNVALIDATED on RTX 4050"
                            if device == "cpu" else "GPU run on user machine",
        }
        rp = output + ".director.json"
        Path(rp).write_text(json.dumps(report, indent=2, ensure_ascii=False))
        Path(output + ".director.md").write_text(self._markdown(report))
        report["report_json"] = rp
        self._write_manifest(path, output, plan, burn, music_out, device,
                             quality, execution_report)
        return report

    def _write_manifest(self, path: str, output: str, plan: dict,
                        burn: str | None, music_out: str | None,
                        device: str, quality: dict,
                        execution_report: dict) -> None:
        """Production execution manifest (user audit 30209217 section 1):
        the ACTUAL engine/model/font/preset/backend behind every operation
        in this run, plus engines that exist but were never invoked."""
        import re
        info = probe(path)
        manifest: dict = {
            "input": {"path": path, "width": info.width,
                      "height": info.height, "duration": info.duration},
            "device": device,
            "operations": [],
            "engines_not_invoked": [],
        }
        ops = manifest["operations"]
        sc = self.style.get("smartcut_profile")
        ops.append({"stage": "speech_cut",
                    "engine": "SmartCut X" if sc else "roughcut+silence",
                    "profile": sc or "legacy silence-only",
                    "backend": "numpy waveform analysis + word timestamps"
                               if sc else
                               "ffmpeg silencedetect (threshold-based)",
                    "note": "breath/micropause/filler/repetition aware"
                            if sc else
                            "silence-only; no breath/hesitation/filler "
                            "detection (legacy path)"})
        if self.style.get("transcribe") and plan["stats"].get("has_audio"):
            ops.append({"stage": "transcription", "engine": "faster-whisper",
                        "model": self.style.get("model", "small"),
                        "compute_type": "int8 (legacy default - Arabic "
                                        "garbling measured; float32 pending)",
                        "backend": "CTranslate2", "device": device})
        if burn and Path(burn).exists():
            ass = Path(burn).read_text()
            m = re.search(r"^Style: \w+,([^,]+),([0-9.]+),", ass, re.M)
            lat = sorted(set(re.findall(r"\{\\fn([^}]+)\}", ass)))
            ops.append({"stage": "captions", "engine": "TypeX (production)",
                        "backend": "libass via ffmpeg subtitles filter",
                        "arabic_font": m.group(1) if m else None,
                        "base_fontsize": float(m.group(2)) if m else None,
                        "latin_fonts_used": lat,
                        "fontselect_log": burn + ".fontselect.log"})
        trans = [e for e in (execution_report.get("applied") or [])
                 if "transition" in (e.get("category") or "").lower()]
        if trans:
            ops.append({"stage": "transitions", "engine": "TransitionX",
                        "backend": "GLSL (gl-transitions) via ffmpeg glslang "
                                   "or llvmpipe fallback",
                        "count": len(trans),
                        "names": [t.get("label") for t in trans]})
        if music_out:
            ops.append({"stage": "music", "engine": "SoundX",
                        "backend": "ffmpeg sidechain/amix",
                        "output": music_out})
        ops.append({"stage": "quality", "engine": "Quality Inspector",
                    "checks": sorted(quality.get("by_check", {}).keys()),
                    "verdict": quality.get("verdict")})
        manifest["engines_not_invoked"] = [
            {"engine": "MotionX", "status": "NOT IMPLEMENTED (no module)"},
            {"engine": "ColorX", "status": "NOT IMPLEMENTED (no module)"},
            {"engine": "FusionX",
             "status": "implemented (overlay blend) but never invoked by "
                       "the Director auto flow"},
            {"engine": "ChromaX",
             "status": "two implementations: skills/chromax.py (CLI skills "
                       "flow) and chromax_hybrid.py (Director); keying only "
                       "runs when the source needs it"},
            {"engine": "typex_effects",
             "status": "built (12 effect fns) but only keyword_highlight/"
                       "karaoke wired into production captions"},
        ]
        Path(output + ".manifest.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False))

    def _mix_music(self, video: str, music: dict, timeline, stats) -> str | None:
        """Real ducking mix: music bed lowered -12dB while speech plays."""
        require_tool("ffmpeg")
        music_path = Path(__file__).resolve().parent.parent / "assets" / "library" / music["path"]
        if not music_path.exists():
            self.decide("music_mix", None, "music file missing on disk",
                        {"path": str(music_path)})
            return None
        speech = [(c.source_start, c.source_end) for c in timeline.clips]
        # adaptive ducking (Phase 4A item 5): duck depth is MEASURED from
        # dialogue loudness vs music-bed loudness - music sits 12 LU under
        # the dialogue, clamped to a sane 4..24 dB range. Falls back to
        # 12 dB only when a measurement is unavailable, and says so.
        duck_db = 12.0
        duck_measured = False
        try:
            from .audio_intel import analyze_audio
            speech_lufs = (stats.get("audio") or {}).get("integrated_lufs")
            music_lufs = analyze_audio(str(music_path), loudness=True)[
                "integrated_lufs"]
            if speech_lufs is not None:
                duck_db = float(min(max(music_lufs - (speech_lufs - 12.0),
                                        4.0), 24.0))
                duck_measured = True
        except Exception:
            pass
        gain = f"10^(-{duck_db:.1f}/20)"
        # duck everywhere speech plays (clip ranges are the kept speech);
        # nested if() because commas are filter separators in ffmpeg
        vol = "1"
        for s, e in speech[:60]:  # expression length bound
            vol = f"if(between(t,{s:.3f},{e:.3f}),{gain},{vol})"
        if not vol:
            vol = "1"
        out = video.replace(".mp4", ".mixed.mp4")
        proc = subprocess.run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", video, "-stream_loop", "-1", "-i", str(music_path),
            "-filter_complex",
            f"[1:a]volume='{vol}':eval=frame[mx];"
            f"[0:a][mx]amix=inputs=2:duration=first:weights='1 0.5'[aout]",
            "-map", "0:v", "-map", "[aout]", "-c:v", "copy",
            "-c:a", "aac", "-shortest", out],
            capture_output=True, text=True)
        if proc.returncode != 0:
            self.decide("music_mix", None, f"ffmpeg mix failed",
                        {"stderr": proc.stderr[-400:]})
            return None
        soundx.record_usage(music["asset_id"])
        self.decide("music_mix", out,
                    (f"music ducked {duck_db:.1f}dB "
                     f"({'measured from LUFS of both signals' if duck_measured else 'fallback: loudness measurement unavailable'}), "
                     "looped to duration, amix weights 1:0.5"),
                    {"clips_ducked": len(speech), "duck_db": duck_db,
                     "duck_measured": duck_measured})
        return out

    def _burn_captions(self, video: str, srt: str) -> None:
        # ffpath keeps separators as forward slashes and escapes a Windows
        # drive colon; the filter parser would end the option name there.
        tmp = video.replace(".mp4", ".capped.mp4")
        proc = subprocess.run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "info",
            "-i", video, "-vf", f"subtitles='{ffpath(srt)}'",
            "-c:v", "libx264", "-crf", "20", "-preset", "veryfast",
            "-c:a", "copy", tmp], capture_output=True, text=True)
        # Fail loud on silent font fallback (user rule): parse the libass
        # fontselect lines and verify every font the style named resolved.
        if srt.endswith(".ass"):
            import re as _re
            from .typex import verify_fontselect
            m = _re.search(r"^Style: \w+,([^,]+),", Path(srt).read_text(),
                           _re.M)
            expected = [m.group(1).strip()] if m else []
            lat = _re.findall(r"\{\\fn([^}]+)\}", Path(srt).read_text())
            expected += sorted(set(lat))
            Path(srt + ".fontselect.log").write_text(proc.stderr)
            verify_fontselect(proc.stderr, expected)
        if proc.returncode == 0:
            Path(tmp).replace(video)

    def _markdown(self, report: dict) -> str:
        lines = ["# AI Director decision report", "",
                 f"- input: `{report['input']}`",
                 f"- output: `{report['output']}`",
                 f"- wall time: {report['wall_seconds']}s ({report['timing_label']})",
                 "", "## Decisions", ""]
        for d in self.decisions:
            choice = d["choice"]
            if isinstance(choice, (list, dict)):
                choice = json.dumps(choice, ensure_ascii=False)
            lines += [f"### {d['category']}", f"- decision: {choice}",
                      f"- why: {d['rationale']}",
                      f"- evidence: `{json.dumps(d['evidence'], ensure_ascii=False)}`",
                      ""]
        er = report.get("execution_report")
        if er:
            s = er["summary"]
            lines += ["## Execution report (applied vs skipped)", "",
                      f"- applied (VERIFIED): {s['applied']}",
                      f"- skipped: {s['skipped']}",
                      f"- failed: {s['failed']}", ""]
            for group in ("applied", "skipped", "failed"):
                for r in er[group]:
                    lines.append(f"- **{r['state']}** {r['category']}: "
                                 f"{r['label']} - "
                                 f"{r['history'][-1]['note']}")
            lines.append("")
        return "\n".join(lines)


def _silences(stats: dict):
    from .silence import Silence
    return [Silence(start=s["start"], end=s["end"])
            for s in stats.get("silences", [])]
