"""SoundX router integration: context-driven sound selection.

Selection is measured-data-driven: type/feeling/intensity/duration filters
over the enriched library index, usage history to avoid repetition, and
attack-aware sync so a sound's transient lands exactly on the cut.
"""

from __future__ import annotations

import json
from pathlib import Path

DEFAULT_INDEX = Path(__file__).resolve().parent.parent / "assets" / "library" / "index.json"
HISTORY = Path(__file__).resolve().parent.parent / "assets" / "library" / "usage_history.json"


def load_index(path: str | Path = DEFAULT_INDEX) -> dict:
    return json.loads(Path(path).read_text())


def select_sound(index: dict, sound_type: str | None = None,
                 feeling: str | None = None, intensity: str | None = None,
                 max_duration: float | None = None,
                 min_duration: float | None = None,
                 exclude_ids: set[str] | None = None,
                 recent_ids: set[str] | None = None) -> dict | None:
    """Pick one sound by editorial context. Recently used sounds are only
    used if nothing else matches (no hard repetition ban deadlocks)."""
    exclude_ids = exclude_ids or set()
    recent_ids = recent_ids or set()
    candidates = []
    for a in index["assets"]:
        s = a.get("sound")
        if not s or not a.get("probe_ok"):
            continue
        if a["asset_id"] in exclude_ids:
            continue
        if sound_type and s["type"] != sound_type:
            continue
        if feeling and s["feeling"] != feeling:
            continue
        if intensity and s["intensity"] != intensity:
            continue
        dur = a.get("duration")
        if isinstance(dur, float):
            if max_duration and dur > max_duration:
                continue
            if min_duration and dur < min_duration:
                continue
        candidates.append(a)
    if not candidates:
        return None
    fresh = [c for c in candidates if c["asset_id"] not in recent_ids]
    pool = fresh or candidates
    # prefer the tightest duration fit for sync-critical use
    if max_duration:
        pool.sort(key=lambda c: abs((c.get("duration") or 0) - max_duration))
    return pool[0]


def sync_offset(sound: dict, cut_time: float) -> float:
    """Start time for the sound so its measured ATTACK peak lands exactly
    on the cut (frame-accurate sync evidence, not guesswork)."""
    attack = sound.get("attack_s", 0.0)
    if not isinstance(attack, (int, float)):
        attack = 0.0
    return round(cut_time - attack, 4)


def record_usage(asset_id: str, history_path: str | Path = HISTORY,
                 keep: int = 200) -> None:
    hp = Path(history_path)
    hist = json.loads(hp.read_text()) if hp.exists() else []
    hist.append(asset_id)
    hp.write_text(json.dumps(hist[-keep:]))


def recent_ids(history_path: str | Path = HISTORY, window: int = 50) -> set[str]:
    hp = Path(history_path)
    if not hp.exists():
        return set()
    return set(json.loads(hp.read_text())[-window:])


def ducking_filter(music_start: float, music_end: float,
                   duck_db: float = -12.0) -> str:
    """ffmpeg sidechain-free ducking expression: lower music while speech
    plays (volume automation between speech boundaries)."""
    return (f"volume='if(between(t,{music_start},{music_end}),"
            f"10^({duck_db}/20),1)':eval=frame")
