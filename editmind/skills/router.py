"""Semantic skill router (Phase 2 spec section 4).

Deterministic baseline router: matches observed context signals (from
transcript, analyses, user intent) against each skill's semantic_triggers
and ranks candidates. Restraint is a first-class outcome: with no
justified match, route() returns an empty plan and the reason. An
LLM-backed ranker can replace _score later; the contract stays the same.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .deps import check_selection, find_conflicts
from .registry import SkillRegistry


@dataclass
class RoutingContext:
    signals: set[str] = field(default_factory=set)   # observed triggers
    style: str = "signature-tech"
    available_inputs: set[str] = field(default_factory=set)
    only_executable: bool = True
    max_cost: str = "high"


@dataclass
class RouteResult:
    selected: list[str]           # conflict-free, dependency-ordered
    rejected: dict[str, str]      # skill_id -> why not
    note: str


_COST_RANK = {"negligible": 0, "low": 1, "medium": 2, "high": 3, "very_high": 4}


def _score(entry: dict, signals: set[str]) -> float:
    """Overlap of observed signals with declared triggers, weighted by cost."""
    triggers = set(entry["semantic_triggers"])
    overlap = len(triggers & signals)
    if overlap == 0:
        return 0.0
    return overlap * 2.0 - _COST_RANK[entry["estimated_cost"]] * 0.1


def route(registry: SkillRegistry, ctx: RoutingContext) -> RouteResult:
    candidates = registry.executable() if ctx.only_executable \
        else list(registry.skills.values())
    scored: list[tuple[float, dict]] = []
    rejected: dict[str, str] = {}

    for entry in candidates:
        sid = entry["skill_id"]
        if ctx.style not in entry["compatible_styles"]:
            rejected[sid] = f"style {ctx.style} not compatible"
            continue
        missing = set(entry["required_inputs"]) - ctx.available_inputs
        if missing:
            rejected[sid] = f"missing inputs: {sorted(missing)}"
            continue
        if _COST_RANK[entry["estimated_cost"]] > _COST_RANK[ctx.max_cost]:
            rejected[sid] = f"cost {entry['estimated_cost']} exceeds {ctx.max_cost}"
            continue
        score = _score(entry, ctx.signals)
        if score <= 0:
            rejected[sid] = "no semantic trigger matched the observed context"
            continue
        scored.append((score, entry))

    scored.sort(key=lambda x: (-x[0], x[1]["skill_id"]))
    selected = [e["skill_id"] for _, e in scored]

    # drop lower-ranked members of conflicting pairs (deterministic policy)
    for a, b in find_conflicts(registry, selected):
        drop = b if selected.index(a) < selected.index(b) else a
        selected.remove(drop)
        rejected[drop] = f"conflicts with higher-ranked {a if drop == b else b}"

    if not selected:
        return RouteResult([], rejected,
                           "no justified edit: leaving the footage unchanged "
                           "is the correct action for this context")
    ordered = check_selection(registry, selected)
    return RouteResult(ordered, rejected,
                       f"{len(ordered)} skills selected by trigger relevance")
