"""editmind CLI - functional commands only (spec section 27)."""

from __future__ import annotations

import argparse
import json
import sys

from . import __version__
from .captions import write_captions
from .hardware import doctor_json
from .media import MediaError, probe
from .render import render
from .roughcut import build_rough_cut, removed_ranges
from .silence import detect_silences
from .timeline import Timeline


def _cmd_doctor(_args) -> int:
    print(doctor_json())
    return 0


def _cmd_analyze(args) -> int:
    info = probe(args.input)
    result = {"media": info.to_dict()}
    if info.has_audio:
        silences = detect_silences(
            args.input, noise_db=args.noise_db, min_duration=args.min_silence
        )
        result["silences"] = [
            {"start": s.start, "end": s.end, "duration": s.duration} for s in silences
        ]
        result["total_silence_s"] = round(sum(s.duration for s in silences), 3)
    else:
        result["silences"] = []
        result["note"] = "no audio stream; silence detection skipped"
    if args.transcribe:
        if not info.has_audio:
            print("cannot transcribe: no audio stream", file=sys.stderr)
            return 2
        from .transcribe import transcribe
        t = transcribe(args.input, model_size=args.model, device=args.device)
        result["transcript"] = t.to_dict()
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def _cmd_edit(args) -> int:
    from .job import Job
    from .monitor import ResourceMonitor
    from .styles import StyleError, load as load_style

    style_name = args.style
    if style_name:
        try:
            style = load_style(style_name)
        except StyleError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        for key, val in style.items():
            attr = key.replace("-", "_")
            if hasattr(args, attr):
                setattr(args, attr, val)

    job = Job.for_output(args.output)
    if args.no_resume and job.path.exists():
        job.path.unlink()
        job = Job.for_output(args.output)
    resume = job.matches(args.input, style_name)
    if resume and job.state["stages"]:
        done = [s for s in job.state["stages"] if job.done(s)]
        if done:
            print(f"resuming job: skipping completed stages: {', '.join(done)}")
    job.begin(args.input, style_name)

    info = probe(args.input)
    if not info.has_audio:
        print("edit currently requires an audio stream for silence analysis",
              file=sys.stderr)
        return 2

    with ResourceMonitor() as mon:
        timeline_path = args.timeline or (args.output + ".timeline.json")
        silences_path = args.output + ".silences.json"

        if job.done("analyze"):
            silences_raw = json.loads(open(silences_path).read())
            from .silence import Silence
            silences = [Silence(**s) for s in silences_raw]
        else:
            silences = detect_silences(
                args.input, noise_db=args.noise_db, min_duration=args.min_silence
            )
            with open(silences_path, "w") as fh:
                json.dump([{"start": s.start, "end": s.end} for s in silences], fh)
            job.mark("analyze", artifact=silences_path,
                     silences=len(silences))

        if job.done("roughcut"):
            timeline = Timeline.load(timeline_path)
        else:
            timeline = build_rough_cut(
                args.input, info.duration, silences,
                min_silence=args.cut_silence,
            )
            timeline.save(timeline_path)
            job.mark("roughcut", artifact=timeline_path,
                     clips=len(timeline.clips))

        cut = removed_ranges(timeline, info.duration)
        print(f"source {info.duration:.2f}s -> output {timeline.output_duration:.2f}s "
              f"({len(timeline.clips)} clips, {len(cut)} ranges removed)")
        for s, e in cut:
            print(f"  cut {s:8.2f}s - {e:8.2f}s  ({e - s:.2f}s)")
        print(f"timeline: {timeline_path}")

        burn_path = None
        if args.transcribe:
            srt_path = args.output + ".srt"
            if job.done("transcribe"):
                burn_path = (args.output + ".burn.srt") if args.burn_captions else None
            else:
                from .transcribe import transcribe
                t = transcribe(args.input, model_size=args.model, device=args.device)
                if args.burn_captions:
                    burn_path = args.output + ".burn.srt"
                write_captions(t, timeline, srt_path=srt_path, burn_srt_path=burn_path)
                job.mark("transcribe", artifact=srt_path)
            print(f"captions: {args.output}.srt (remapped to output time)")

        result = render(timeline, args.output, encoder=args.encoder,
                        captions_srt=burn_path)
        job.mark("render", artifact=args.output)

    job.set_metrics(**mon.report())
    result["resources"] = mon.report()
    result["style"] = style_name
    result["resumed"] = resume
    print(json.dumps(result, indent=2))
    return 0


def _cmd_auto(args) -> int:
    from .director import Director
    from .styles import StyleError, load as load_style
    style = {}
    if args.style:
        try:
            style = load_style(args.style)
        except StyleError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    report = Director(style=style).execute(args.input, args.output,
                                           device=args.device)
    print(json.dumps({"output": report["output"],
                      "music_mix": report["music_mix"],
                      "timeline": report["timeline"],
                      "report_json": report["report_json"],
                      "decisions": len(report["decisions"]),
                      "wall_seconds": report["wall_seconds"]}, indent=2))
    return 0


def _cmd_models(args) -> int:
    from .models import REGISTRY, download, list_models
    if args.models_command == "list":
        for m in list_models():
            print(f"{m['name']:32s} [{m['status']}] {m['size_mb']}MB "
                  f"{m['licence']}  {m['purpose']}")
        return 0
    if args.name not in REGISTRY:
        print(f"unknown model '{args.name}'; known: {', '.join(REGISTRY)}",
              file=sys.stderr)
        return 2
    result = download(args.name, approve=args.approve)
    print(json.dumps(result, indent=2))
    if result.get("result") == "approval required":
        print("\nNo download happened. Re-run with --approve if you accept "
              "the licence and size above.")
        return 2
    return 0


def _cmd_skills(args) -> int:
    from .skills.registry import SkillRegistry
    reg = SkillRegistry()
    if args.skills_command == "list":
        for s in reg.skills.values():
            print(f"{s['skill_id']}  [{s['implementation_status']:<19}] "
                  f"{s['category']:<24} {s['name']}")
    elif args.skills_command == "show":
        print(json.dumps(reg.get(args.skill_id), indent=2, ensure_ascii=False))
    elif args.skills_command == "coverage":
        print(json.dumps(reg.coverage(), indent=2, ensure_ascii=False))
    return 0


def _cmd_report(args) -> int:
    from .reporting import build_coverage
    report = build_coverage()
    print(json.dumps(report["coverage"], indent=2, ensure_ascii=False))
    print(f"test suite: {report['test_suite_summary']}")
    print("reports/skill_coverage.json + implementation_status.json written")
    return 0


def _cmd_assets(args) -> int:
    from .skills import librarian
    if args.assets_command == "stats":
        print(json.dumps(librarian.stats(), indent=2))
    elif args.assets_command == "search":
        print(json.dumps(librarian.search(args.query), indent=2, ensure_ascii=False))
    elif args.assets_command == "acquire":
        if args.provider != "commons":
            print("only provider 'commons' is implemented; others are SPECIFIED",
                  file=sys.stderr)
            return 2
        imported = librarian.acquire_from_commons(args.titles, args.category)
        print(json.dumps(imported, indent=2, ensure_ascii=False))
    return 0


def _cmd_render(args) -> int:
    timeline = Timeline.load(args.timeline)
    result = render(timeline, args.output, encoder=args.encoder)
    print(json.dumps(result, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="editmind", description=__doc__)
    p.add_argument("--version", action="version", version=f"editmind {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    d = sub.add_parser("doctor", help="inspect this machine")
    d.set_defaults(func=_cmd_doctor)

    a = sub.add_parser("analyze", help="probe + silence map (+ optional transcript)")
    a.add_argument("input")
    a.add_argument("--noise-db", type=float, default=-35.0)
    a.add_argument("--min-silence", type=float, default=0.5,
                   help="minimum measured silence to report (s)")
    a.add_argument("--transcribe", action="store_true")
    a.add_argument("--model", default="small")
    a.add_argument("--device", default="cpu", choices=["cpu", "cuda", "auto"])
    a.set_defaults(func=_cmd_analyze)

    e = sub.add_parser("edit", help="rough cut + optional captions + render")
    e.add_argument("input")
    e.add_argument("-o", "--output", required=True)
    e.add_argument("--noise-db", type=float, default=-35.0)
    e.add_argument("--min-silence", type=float, default=0.5)
    e.add_argument("--cut-silence", type=float, default=0.8,
                   help="only silences at least this long are removed (s)")
    e.add_argument("--transcribe", action="store_true")
    e.add_argument("--burn-captions", action="store_true")
    e.add_argument("--model", default="small")
    e.add_argument("--device", default="cpu", choices=["cpu", "cuda", "auto"])
    e.add_argument("--encoder", default="libx264", choices=["libx264", "nvenc"],
                   help="nvenc is GPU-unvalidated on the target machine")
    e.add_argument("--timeline", help="write timeline JSON here")
    e.add_argument("--style", help="named style from styles/ (supplies parameters)")
    e.add_argument("--auto", action="store_true",
                   help="run the full pipeline without pausing (the spec's "
                        "one-command form; editing is already non-interactive)")
    e.add_argument("--no-resume", action="store_true",
                   help="discard saved job state and start over")
    e.set_defaults(func=_cmd_edit)

    au = sub.add_parser("auto", help="AI Director: fully autonomous edit with decision report")
    au.add_argument("input")
    au.add_argument("-o", "--output", required=True)
    au.add_argument("--style", default="signature-tech")
    au.add_argument("--device", default="cpu", choices=["cpu", "cuda", "auto"])
    au.set_defaults(func=_cmd_auto)

    mo = sub.add_parser("models", help="model manager: list, status, approved downloads")
    mo_sub = mo.add_subparsers(dest="models_command", required=True)
    mo_sub.add_parser("list").set_defaults(func=_cmd_models)
    md = mo_sub.add_parser("download",
                           help="shows licence + size; downloads ONLY with --approve")
    md.add_argument("name")
    md.add_argument("--approve", action="store_true",
                    help="I have read the licence and size shown and approve this download")
    md.set_defaults(func=_cmd_models)

    sk = sub.add_parser("skills", help="skill registry operations")
    sk_sub = sk.add_subparsers(dest="skills_command", required=True)
    sk_sub.add_parser("list").set_defaults(func=_cmd_skills)
    sh = sk_sub.add_parser("show")
    sh.add_argument("skill_id")
    sh.set_defaults(func=_cmd_skills)
    sk_sub.add_parser("coverage").set_defaults(func=_cmd_skills)

    rep = sub.add_parser("report", help="compute coverage dashboard from live registry + tests")
    rep.set_defaults(func=_cmd_report)

    ass = sub.add_parser("assets", help="asset library operations")
    ass_sub = ass.add_subparsers(dest="assets_command", required=True)
    ass_sub.add_parser("stats").set_defaults(func=_cmd_assets)
    se = ass_sub.add_parser("search")
    se.add_argument("query")
    se.set_defaults(func=_cmd_assets)
    ac = ass_sub.add_parser("acquire")
    ac.add_argument("--category", required=True)
    ac.add_argument("--provider", default="commons")
    ac.add_argument("titles", nargs="+", help="Commons file titles (File:... without prefix)")
    ac.set_defaults(func=_cmd_assets)

    r = sub.add_parser("render", help="render a saved timeline JSON")
    r.add_argument("timeline")
    r.add_argument("-o", "--output", required=True)
    r.add_argument("--encoder", default="libx264", choices=["libx264", "nvenc"])
    r.set_defaults(func=_cmd_render)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except MediaError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
