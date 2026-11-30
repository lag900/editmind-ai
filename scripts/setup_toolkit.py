#!/usr/bin/env python3
"""Toolkit-only setup for Python 3.10+ on Windows, macOS or Linux.

Installs only requirements-toolkit.txt (NumPy + Pillow) into .venv-toolkit.
FFmpeg/ffprobe must already run from PATH. This script never edits PATH.
"""
from pathlib import Path
import shutil
import subprocess
import sys
import venv

RECOMMENDED = "3.12 or 3.13"
WIN_FFMPEG_HELP = (
    "Install FFmpeg on Windows with:  winget install Gyan.FFmpeg\n"
    "then CLOSE and reopen the terminal so PATH updates, and run: ffmpeg -version"
)


def python_advice(version=None):
    version = tuple(version or sys.version_info[:2])
    if version < (3, 10):
        return "Python %d.%d is older than 3.10. Install %s." % (version[0], version[1], RECOMMENDED)
    return ""


def _run_text(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)


def check_ffmpeg():
    """Return (problems, notes). Runs the binaries, not just which()."""
    problems, notes = [], []
    for name in ("ffmpeg", "ffprobe"):
        exe = shutil.which(name)
        if not exe:
            problems.append(name + " not found on PATH")
            continue
        try:
            out = _run_text([exe, "-version"])
        except (OSError, subprocess.SubprocessError) as error:
            problems.append("%s found at %s but did not run: %s" % (name, exe, error))
            continue
        if out.returncode != 0:
            problems.append("%s at %s exited with code %s" % (name, exe, out.returncode))
        else:
            notes.append("%s: %s" % (name, (out.stdout.splitlines() or [""])[0]))
    if not problems:
        enc = _run_text([shutil.which("ffmpeg"), "-hide_banner", "-encoders"]).stdout
        flt = _run_text([shutil.which("ffmpeg"), "-hide_banner", "-filters"]).stdout
        for needed in ("libx264", "aac"):
            if needed not in enc:
                problems.append("this FFmpeg build has no %s encoder (use the Gyan.FFmpeg build)" % needed)
        for needed in ("sendcmd", "xfade", "showwaves", "geq", "drawbox"):
            if needed not in flt:
                problems.append("this FFmpeg build lacks the %s filter (use a full build)" % needed)
    return problems, notes


def _fail_text(step, error):
    return "%s failed (exit %s). Scroll up for pip/venv output." % (step, getattr(error, "returncode", "?"))


def setup(root=None):
    root = Path(root or Path(__file__).resolve().parents[1])
    advice = python_advice()
    if advice:
        raise RuntimeError(advice)
    print("Python", sys.version.split()[0], "(recommended: %s)" % RECOMMENDED)
    problems, notes = check_ffmpeg()
    for line in notes:
        print(line)
    if problems:
        hint = ("\n" + WIN_FFMPEG_HELP) if sys.platform == "win32" else ""
        raise RuntimeError("FFmpeg check failed:\n  - " + "\n  - ".join(problems) + hint)
    target = root / ".venv-toolkit"
    try:
        venv.EnvBuilder(with_pip=True).create(str(target))
    except (OSError, subprocess.SubprocessError) as error:
        raise RuntimeError("Could not create the virtual environment at %s: %s" % (target, error))
    python = target / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    base = [str(python), "-m", "pip", "--disable-pip-version-check"]
    try:
        subprocess.run(base + ["install", "-r", str(root / "requirements-toolkit.txt")], check=True, cwd=str(root))
    except subprocess.CalledProcessError as error:
        raise RuntimeError(_fail_text("pip install", error) + " Check your internet connection and try again.")
    try:
        subprocess.run([str(python), "-m", "editmind.toolkit_doctor"], check=True, cwd=str(root))
    except subprocess.CalledProcessError as error:
        raise RuntimeError(_fail_text("toolkit_doctor", error))
    print("Start local toolkit: \"%s\" -m editmind.toolkit_ui" % python)
    print("Only NumPy/Pillow installed. No GPU frameworks, models, media packs, Node or Chrome downloads.")


if __name__ == "__main__":
    try:
        setup()
    except (RuntimeError, OSError) as error:
        print("Toolkit setup failed:", error, file=sys.stderr)
        sys.exit(1)
