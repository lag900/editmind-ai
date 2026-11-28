"""TransitionX real execution: render gl-transitions GLSL on software GL.

Uses moderngl over Mesa llvmpipe (EGL, headless). This REALLY runs each
transition's GLSL — on CPU software rasterization here. Label honestly:
SOFTWARE-GL-VALIDATED in this sandbox; the GPU path (his RTX 4050) stays
GPU-unvalidated until he benchmarks it.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from .media import MediaError, probe, require_tool
from .transitionx import parse_transition

FRAG_TEMPLATE = """#version 330 core
precision highp float;
uniform sampler2D from_tex;
uniform sampler2D to_tex;
{host_uniforms}
vec4 getFromColor(vec2 uv) {{ return texture(from_tex, uv); }}
vec4 getToColor(vec2 uv) {{ return texture(to_tex, uv); }}
{source}
out vec4 fragColor;
void main() {{
    vec2 uv = gl_FragCoord.xy / resolution;
    fragColor = transition(uv);
}}
"""

# host-provided uniforms; skipped when a transition declares its own
HOST_DECLS = {"progress": "uniform float progress;",
              "ratio": "uniform float ratio;",
              "resolution": "uniform vec2 resolution;"}


def _host_decls(source: str) -> str:
    return "\n".join(decl for name, decl in HOST_DECLS.items()
                     if not re.search(rf"uniform\s+\w+\s+{name}\s*;", source))

VERT = """#version 330 core
in vec2 in_pos;
void main() { gl_Position = vec4(in_pos, 0.0, 1.0); }
"""

_HOST_UNIFORMS = {"from_tex", "to_tex", "from", "to", "progress", "ratio",
                  "resolution"}


def _defaults(meta: dict) -> dict:
    """Uniform defaults from gl-transitions comment convention (= value)."""
    out = {}
    for u in meta["uniforms"]:
        m = re.match(r"=\s*(.+)", u["comment"])
        if m:
            out[u["name"]] = (u["type"], m.group(1).strip())
    return out


def _frame_reader(path: str, width: int, height: int, fps: int,
                  frames: int) -> list[bytes]:
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", path,
         "-vf", f"scale={width}:{height},fps={fps}", "-frames:v",
         str(frames), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True)
    if proc.returncode != 0 or not proc.stdout:
        raise MediaError(f"could not decode frames from {path}")
    size = width * height * 3
    data = proc.stdout
    return [data[i:i + size] for i in range(0, len(data), size)
            if len(data[i:i + size]) == size]


def render_transition(glsl_path: str, src_a: str, src_b: str, out: str,
                      frames: int = 24, size: tuple[int, int] = (320, 180),
                      fps: int = 24) -> dict:
    """Render one transition preview video between two real sources."""
    import moderngl  # local import: GL is an optional dependency

    w, h = size
    source = Path(glsl_path).read_text(encoding="utf-8", errors="replace")
    meta = parse_transition(source, name=Path(glsl_path).stem)
    if not meta["has_transition_fn"]:
        raise MediaError(f"{glsl_path}: no transition function")
    sampler_extras = [u["name"] for u in meta["uniforms"]
                      if u["type"] == "sampler2D"
                      and u["name"] not in _HOST_UNIFORMS]
    if sampler_extras:
        raise MediaError(f"needs extra textures: {sampler_extras}")

    ctx = moderngl.create_context(standalone=True, backend="egl")
    prog = ctx.program(vertex_shader=VERT,
                       fragment_shader=FRAG_TEMPLATE.format(
                           host_uniforms=_host_decls(source), source=source))
    # host uniforms
    prog["from_tex"].value = 0
    prog["to_tex"].value = 1
    if "ratio" in prog:      # stripped by the compiler when unused
        prog["ratio"].value = w / h
    if "resolution" in prog:
        prog["resolution"].value = (float(w), float(h))
    # parsed defaults for custom uniforms
    for name, (utype, expr) in _defaults(meta).items():
        if name not in prog:
            continue
        try:
            if utype == "float":
                prog[name].value = float(expr)
            elif utype == "int":
                prog[name].value = int(float(expr))
            elif utype == "vec2":
                nums = [float(x) for x in
                        re.findall(r"-?[\d.]+", expr)][:2]
                prog[name].value = tuple(nums)
            elif utype in ("vec3", "vec4"):
                nums = [float(x) for x in
                        re.findall(r"-?[\d.]+", expr)][:int(utype[-1])]
                prog[name].value = tuple(nums)
            elif utype in ("ivec2", "ivec3", "ivec4"):
                nums = [int(float(x)) for x in
                        re.findall(r"-?[\d.]+", expr)][:int(utype[-1])]
                prog[name].value = tuple(nums)
            elif utype == "bool":
                prog[name].value = expr.lower() == "true"
        except (ValueError, moderngl.Error):
            pass  # leave the driver's default; the frame still renders

    fa, fb = _frame_reader(src_a, w, h, fps, frames), \
        _frame_reader(src_b, w, h, fps, frames)
    n = min(len(fa), len(fb), frames)
    if n < 2:
        raise MediaError("not enough source frames")

    import array as _array
    quad = ctx.buffer(_array.array(
        "f", [-1, -1, 1, -1, -1, 1, 1, 1]).tobytes())
    vao = ctx.vertex_array(prog, [(quad, "2f", "in_pos")])
    fbo = ctx.framebuffer([ctx.texture((w, h), 3)])
    tex_a, tex_b = ctx.texture((w, h), 3), ctx.texture((w, h), 3)
    tex_a.use(0)
    tex_b.use(1)

    require_tool("ffmpeg")
    enc = subprocess.Popen(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
         "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset",
         "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", out],
        stdin=subprocess.PIPE)
    for i in range(n):
        # gl-transitions convention (repo README): progress runs 0 -> 1,
        # 0 = from clip, 1 = to clip
        prog["progress"].value = i / (n - 1)
        tex_a.write(fa[i])
        tex_b.write(fb[i])
        fbo.use()
        vao.render(moderngl.TRIANGLE_STRIP)
        raw = fbo.read(components=3)
        # moderngl's fbo.read returns rows top-to-bottom already (measured:
        # red-top/blue-bottom bars source rendered upside down when an
        # extra flip was applied; regression test covers this)
        enc.stdin.write(raw)
    enc.stdin.close()
    if enc.wait() != 0:
        raise MediaError("encoder failed")
    info = probe(out)
    return {"output": out, "transition": meta["name"],
            "license": meta["license"], "frames_rendered": n,
            "width": info.width, "height": info.height,
            "renderer": "llvmpipe (software GL)",
            "gpu_status": "GPU-unvalidated (software GL only)"}
