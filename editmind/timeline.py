"""Non-destructive timeline model.

Every editorial decision is a Clip referencing *source* time ranges. The
original recording is never modified (spec section 21). The timeline owns
source<->output timestamp mapping, which captions and the renderer rely on.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Clip:
    source_start: float
    source_end: float
    track: int = 0
    action: str = "keep"          # keep | cut | broll | graphic (later phases)
    asset_id: str | None = None
    confidence: float = 1.0
    justification: str = ""

    @property
    def duration(self) -> float:
        return self.source_end - self.source_start

    def to_dict(self) -> dict:
        return {
            "source_start": round(self.source_start, 6),
            "source_end": round(self.source_end, 6),
            "track": self.track,
            "action": self.action,
            "asset_id": self.asset_id,
            "confidence": self.confidence,
            "justification": self.justification,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Clip":
        return cls(
            source_start=float(d["source_start"]),
            source_end=float(d["source_end"]),
            track=int(d.get("track", 0)),
            action=d.get("action", "keep"),
            asset_id=d.get("asset_id"),
            confidence=float(d.get("confidence", 1.0)),
            justification=d.get("justification", ""),
        )


@dataclass
class Timeline:
    source_path: str
    clips: list[Clip] = field(default_factory=list)
    version: int = 1

    @property
    def output_duration(self) -> float:
        return sum(c.duration for c in self.clips)

    def source_to_output(self, t: float) -> float | None:
        """Map a source timestamp to output time, or None if it was cut."""
        out = 0.0
        for c in self.clips:
            if c.source_start <= t <= c.source_end:
                return out + (t - c.source_start)
            out += c.duration
        return None

    def map_interval(self, start: float, end: float) -> list[tuple[float, float]]:
        """Map a source interval to the output intervals it survives as.

        An interval spanning a cut boundary yields multiple output pieces;
        an interval fully inside a cut yields none.
        """
        pieces: list[tuple[float, float]] = []
        out = 0.0
        for c in self.clips:
            s = max(start, c.source_start)
            e = min(end, c.source_end)
            if s < e:
                pieces.append((out + (s - c.source_start), out + (e - c.source_start)))
            out += c.duration
        return pieces

    def to_dict(self) -> dict:
        return {
            "editmind_timeline_version": 1,
            "source_path": self.source_path,
            "project_version": self.version,
            "output_duration": round(self.output_duration, 6),
            "clips": [c.to_dict() for c in self.clips],
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Timeline":
        return cls(
            source_path=d["source_path"],
            clips=[Clip.from_dict(c) for c in d["clips"]],
            version=int(d.get("project_version", 1)),
        )

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), indent=2))

    @classmethod
    def load(cls, path: str | Path) -> "Timeline":
        return cls.from_dict(json.loads(Path(path).read_text()))
