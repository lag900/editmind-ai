"""Job state for resumable pipeline runs (spec 29533819).

`editmind edit` writes a job file next to the output. Each completed
stage is marked with the artifact it produced. A rerun with the same
input/output skips finished stages; a crash or Ctrl-C leaves a resumable
job. Stage artifacts are validated for existence before being trusted.
"""

from __future__ import annotations

import json
import time
from pathlib import Path


class Job:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        if self.path.exists():
            self.state = json.loads(self.path.read_text())
        else:
            self.state = {
                "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "stages": {},
                "metrics": {},
            }

    @staticmethod
    def for_output(output: str) -> "Job":
        return Job(str(output) + ".job.json")

    def matches(self, input_path: str, style: str | None) -> bool:
        return (self.state.get("input") == input_path
                and self.state.get("style") == style)

    def begin(self, input_path: str, style: str | None) -> None:
        self.state["input"] = input_path
        self.state["style"] = style
        self.save()

    def done(self, stage: str) -> bool:
        entry = self.state["stages"].get(stage)
        if not entry:
            return False
        artifact = entry.get("artifact")
        if artifact and not Path(artifact).exists():
            return False  # artifact lost; stage must rerun
        return True

    def mark(self, stage: str, artifact: str | None = None, **extra) -> None:
        self.state["stages"][stage] = {
            "done": True, "artifact": artifact,
            "at": time.strftime("%Y-%m-%dT%H:%M:%S"), **extra,
        }
        self.save()

    def set_metrics(self, **kv) -> None:
        self.state["metrics"].update(kv)
        self.save()

    def save(self) -> None:
        self.path.write_text(json.dumps(self.state, indent=2))
