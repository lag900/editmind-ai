"""TransitionX: gl-transitions integration (MIT / 2xBSD, verified).

CPU-testable now: GLSL metadata parsing (author/license/textures/uniforms)
and licence filtering. Rendering runs through ffmpeg's gltransition filter,
which needs an OpenGL context — GPU-UNVALIDATED until run on the user's
RTX 4050. No transition GLSL is vendored into this repo; the parser works
on files acquired per the acquisition plan.
"""

from __future__ import annotations

import re
from pathlib import Path

HEADER_RE = re.compile(r"^//\s*(Author|License|Description|Tags)\s*:\s*(.*)$",
                       re.MULTILINE | re.IGNORECASE)
UNIFORM_RE = re.compile(r"^uniform\s+(\w+)\s+(\w+)\s*;\s*(?://\s*(.*))?$",
                        re.MULTILINE)

KNOWN_LICENCES = {"MIT", "BSD", "BSD-2-Clause", "BSD-3-Clause"}


def parse_transition(text: str, name: str = "") -> dict:
    """Parse one gl-transitions .glsl file. The repo convention: missing
    License header means MIT (README). Returns metadata + uniform spec."""
    headers = {m.group(1).lower(): m.group(2).strip()
               for m in HEADER_RE.finditer(text)}
    uniforms = [{"type": m.group(1), "name": m.group(2),
                 "comment": (m.group(3) or "").strip()}
                for m in UNIFORM_RE.finditer(text)
                if m.group(2) not in ("from", "to")]  # samplers handled by host
    return {
        "name": name,
        "author": headers.get("author", ""),
        # repo rule: no License header -> MIT
        "license": headers.get("license", "MIT") or "MIT",
        "description": headers.get("description", ""),
        "tags": [t.strip() for t in headers.get("tags", "").split(",")
                 if t.strip()],
        "uniforms": uniforms,
        "has_transition_fn": bool(re.search(r"vec4\s+transition\s*\(", text)),
    }


def load_collection(directory: str) -> list[dict]:
    """Parse every .glsl in an acquired transitions directory."""
    out = []
    for p in sorted(Path(directory).glob("*.glsl")):
        out.append(parse_transition(p.read_text(encoding="utf-8",
                                                errors="replace"),
                                    name=p.stem))
    return out


def licence_report(entries: list[dict]) -> dict:
    """Real licence counts for an acquired collection."""
    report: dict[str, list[str]] = {}
    for e in entries:
        report.setdefault(e["license"], []).append(e["name"])
    return {lic: {"count": len(names), "transitions": sorted(names)}
            for lic, names in sorted(report.items())}


def render_command(transition_path: str, a: str, b: str, out: str,
                   duration: float = 1.0, offset: float = 0.0) -> list[str]:
    """The ffmpeg gltransition command for one transition between two
    videos. Returned, never executed here: gltransition needs OpenGL and
    stays GPU-UNVALIDATED until benchmarked on the user's machine."""
    return ["ffmpeg", "-y", "-i", a, "-i", b, "-filter_complex",
            f"gltransition=duration={duration}:offset={offset}:"
            f"source='{transition_path}'", "-c:v", "libx264", out]
