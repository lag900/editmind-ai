"""Dependency resolution and conflict detection over the registry."""

from __future__ import annotations

from .registry import SkillError, SkillRegistry


def resolve_order(registry: SkillRegistry, skill_ids: list[str]) -> list[str]:
    """Topologically sort skills so dependencies execute first.

    Unknown skills and cycles fail loudly. Deterministic: ties broken by ID.
    """
    resolved: list[str] = []
    visiting: set[str] = set()
    done: set[str] = set()

    def visit(sid: str, chain: tuple[str, ...]) -> None:
        if sid in done:
            return
        if sid in visiting:
            raise SkillError(f"dependency cycle: {' -> '.join(chain + (sid,))}")
        entry = registry.get(sid)
        visiting.add(sid)
        for dep in sorted(entry["dependencies"]):
            visit(dep, chain + (sid,))
        visiting.discard(sid)
        done.add(sid)
        resolved.append(sid)

    for sid in skill_ids:
        visit(sid, ())
    return resolved


def find_conflicts(registry: SkillRegistry, skill_ids: list[str]) -> list[tuple[str, str]]:
    """All conflicting pairs in the selection (declared in either direction)."""
    ids = set(skill_ids)
    pairs: list[tuple[str, str]] = []
    for sid in skill_ids:
        for other in registry.get(sid)["conflicting_skills"]:
            if other in ids:
                pairs.append((min(sid, other), max(sid, other)))
    return sorted(set(pairs))


def check_selection(registry: SkillRegistry, skill_ids: list[str]) -> list[str]:
    """Conflict-free execution order, or SkillError listing the conflicts."""
    conflicts = find_conflicts(registry, skill_ids)
    if conflicts:
        desc = ", ".join(f"{a} x {b}" for a, b in conflicts)
        raise SkillError(f"conflicting skills in selection: {desc}")
    return resolve_order(registry, skill_ids)
