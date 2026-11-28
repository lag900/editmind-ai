"""Hardware capability detection (`editmind doctor`).

Reports what THIS machine actually has. Nothing here is assumed from the
spec's target profile; the RTX 4050 plan lives in docs/HARDWARE_PLAN.md and
stays labeled GPU-unvalidated until run on that machine.
"""

from __future__ import annotations

import json
import platform
import shutil
import subprocess

from .media import ffmpeg_version, has_nvenc


def _read_meminfo_kb() -> dict:
    out = {}
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                key, _, rest = line.partition(":")
                out[key.strip()] = int(rest.strip().split()[0])
    except (OSError, ValueError, IndexError):
        pass
    return out


def _detect_nvidia() -> dict:
    smi = shutil.which("nvidia-smi")
    if not smi:
        return {"present": False, "detail": "nvidia-smi not found (no NVIDIA driver visible)"}
    proc = subprocess.run(
        [smi, "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"],
        capture_output=True, text=True,
    )
    if proc.returncode != 0:
        return {"present": False, "detail": proc.stderr.strip() or "nvidia-smi failed"}
    gpus = []
    for line in proc.stdout.strip().splitlines():
        name, mem, drv = [p.strip() for p in line.split(",")]
        gpus.append({"name": name, "vram": mem, "driver": drv})
    return {"present": True, "gpus": gpus}


def doctor() -> dict:
    mem = _read_meminfo_kb()
    disk = shutil.disk_usage(".")
    report = {
        "environment_note": (
            "Facts about the machine this command ran on. Values needed for "
            "the RTX 4050 target are a plan, not measurements, until doctor "
            "runs there."
        ),
        "os": platform.platform(),
        "python": platform.python_version(),
        "cpu": platform.processor() or "see /proc/cpuinfo",
        "cpu_cores": None,
        "ram_gb": round(mem.get("MemTotal", 0) / 1024 / 1024, 1),
        "ram_available_gb": round(mem.get("MemAvailable", 0) / 1024 / 1024, 1),
        "disk_free_gb": round(disk.free / 1024**3, 1),
        "gpu": _detect_nvidia(),
        "ffmpeg": ffmpeg_version(),
        "ffmpeg_nvenc_build": has_nvenc(),
    }
    try:
        import os
        report["cpu_cores"] = os.cpu_count()
    except Exception:
        pass
    return report


def doctor_json() -> str:
    return json.dumps(doctor(), indent=2)
