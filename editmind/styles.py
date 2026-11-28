"""Named edit styles (spec 29533819).

A style is a JSON file in styles/ whose parameters are actually consumed
by the pipeline. Unknown keys are rejected so a style can never pretend
to do something the pipeline does not implement.
"""

from __future__ import annotations

import json
from pathlib import Path

STYLES_DIR = Path(__file__).resolve().parent.parent / "styles"

# parameters the edit pipeline can genuinely apply today
CONSUMED_KEYS = {
    "noise_db", "min_silence", "cut_silence",
    "transcribe", "burn_captions", "model", "encoder",
    "caption_profile",
}


class StyleError(Exception):
    pass


def available() -> list[str]:
    if not STYLES_DIR.is_dir():
        return []
    return sorted(p.stem for p in STYLES_DIR.glob("*.json"))


def load(name: str) -> dict:
    path = STYLES_DIR / f"{name}.json"
    if not path.exists():
        raise StyleError(
            f"unknown style '{name}'; available: {', '.join(available()) or '(none)'}")
    data = json.loads(path.read_text())
    unknown = set(data) - CONSUMED_KEYS - {"description"}
    if unknown:
        raise StyleError(
            f"style '{name}' declares parameters the pipeline does not "
            f"implement: {sorted(unknown)} (CONSUMED_KEYS is the honest set)")
    return {k: v for k, v in data.items() if k in CONSUMED_KEYS}
