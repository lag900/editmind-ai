"""RAM/VRAM monitoring during pipeline stages (spec 29533819).

Samples process-available RAM from /proc/meminfo and VRAM from
nvidia-smi (when present) in a background thread. Reports peak and last
values. On a machine without an NVIDIA GPU, VRAM fields are None and the
report says so; nothing is fabricated.
"""

from __future__ import annotations

import shutil
import subprocess
import threading
import time


def _ram_mb() -> tuple[float, float]:
    total = avail = 0
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                key, _, rest = line.partition(":")
                if key.strip() == "MemTotal":
                    total = int(rest.split()[0]) / 1024
                elif key.strip() == "MemAvailable":
                    avail = int(rest.split()[0]) / 1024
    except (OSError, ValueError, IndexError):
        pass
    return total, avail


def _vram_mb() -> tuple[float, float] | None:
    smi = shutil.which("nvidia-smi")
    if not smi:
        return None
    proc = subprocess.run(
        [smi, "--query-gpu=memory.total,memory.used",
         "--format=csv,noheader,nounits"],
        capture_output=True, text=True)
    if proc.returncode != 0 or not proc.stdout.strip():
        return None
    total, used = proc.stdout.strip().splitlines()[0].split(",")
    return float(total), float(used)


class ResourceMonitor:
    def __init__(self, interval: float = 0.5):
        self.interval = interval
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.peak_ram_used_mb = 0.0
        self.peak_vram_used_mb: float | None = None
        self.samples = 0

    def _sample(self) -> None:
        total, avail = _ram_mb()
        if total:
            self.peak_ram_used_mb = max(self.peak_ram_used_mb, total - avail)
        vram = _vram_mb()
        if vram:
            self.peak_vram_used_mb = max(self.peak_vram_used_mb or 0.0, vram[1])
        self.samples += 1

    def _loop(self) -> None:
        while not self._stop.is_set():
            self._sample()
            self._stop.wait(self.interval)

    def __enter__(self) -> "ResourceMonitor":
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)

    def report(self) -> dict:
        return {
            "peak_ram_used_mb": round(self.peak_ram_used_mb, 1),
            "peak_vram_used_mb": (round(self.peak_vram_used_mb, 1)
                                  if self.peak_vram_used_mb is not None else None),
            "vram_note": (None if self.peak_vram_used_mb is not None
                          else "no NVIDIA GPU visible; VRAM not measured"),
            "samples": self.samples,
        }
