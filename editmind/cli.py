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
    info = probe(args.input)
    if not info.has_audio:
        print("edit currently requires an audio stream for silence analysis",
              file=sys.stderr)
        return 2
    silences = detect_silences(
        args.input, noise_db=args.noise_db, min_duration=args.min_silence
    )
    timeline = build_rough_cut(
        args.input, info.duration, silences,
        min_silence=args.cut_silence,
    )
    cut = removed_ranges(timeline, info.duration)
    print(f"source {info.duration:.2f}s -> output {timeline.output_duration:.2f}s "
          f"({len(timeline.clips)} clips, {len(cut)} ranges removed)")
    for s, e in cut:
        print(f"  cut {s:8.2f}s - {e:8.2f}s  ({e - s:.2f}s)")

    timeline_path = args.timeline or (args.output + ".timeline.json")
    timeline.save(timeline_path)
    print(f"timeline: {timeline_path}")

    srt_path = None
    burn_path = None
    if args.transcribe:
        from .transcribe import transcribe
        t = transcribe(args.input, model_size=args.model, device=args.device)
        srt_path = args.output + ".srt"
        if args.burn_captions:
            burn_path = args.output + ".burn.srt"
        write_captions(t, timeline, srt_path=srt_path, burn_srt_path=burn_path)
        print(f"captions: {srt_path} (remapped to output time)")

    result = render(timeline, args.output, encoder=args.encoder,
                    captions_srt=burn_path)
    print(json.dumps(result, indent=2))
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
    e.set_defaults(func=_cmd_edit)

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
