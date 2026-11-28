"""Skill execution engine + composition (Phase 2 spec sections 5-6).

An execution runs a skill's implementation_ref callable with validated
parameters and records a structured result. Compositions are named,
ordered lists (sequential today; conditional steps supported via
`when(signals)` predicates). Parallel execution is deliberately not
offered until hardware measurement proves it safe (spec: 'when hardware
permits'; 6 GB VRAM target means sequential by default).
"""

from __future__ import annotations

import importlib
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .deps import check_selection
from .registry import SkillError, SkillRegistry

COMPOSITIONS_DIR = Path(__file__).resolve().parent.parent.parent / "skills" / "compositions"


def _load_callable(ref: str) -> Callable:
    module_name, _, func_name = ref.partition(":")
    if not module_name or not func_name:
        raise SkillError(f"bad implementation_ref {ref!r}")
    module = importlib.import_module(module_name)
    fn = getattr(module, func_name, None)
    if not callable(fn):
        raise SkillError(f"{ref!r} is not callable")
    return fn


def validate_params(entry: dict, params: dict[str, Any]) -> dict[str, Any]:
    """Apply defaults, check types and min/max/enum limits."""
    declared = {p["name"]: p for p in entry["parameters"]}
    unknown = set(params) - set(declared)
    if unknown:
        raise SkillError(f"{entry['skill_id']}: unknown parameters {sorted(unknown)}")
    out: dict[str, Any] = {}
    for name, spec in declared.items():
        value = params.get(name, spec.get("default"))
        ptype = spec["type"]
        ok = (
            (ptype == "number" and isinstance(value, (int, float)))
            or (ptype == "integer" and isinstance(value, int))
            or (ptype == "string" and isinstance(value, str))
            or (ptype == "boolean" and isinstance(value, bool))
            or (ptype == "enum" and value in spec.get("values", []))
        )
        if not ok:
            raise SkillError(f"{entry['skill_id']}: parameter {name}={value!r} fails type {ptype}")
        if ptype in ("number", "integer"):
            if "min" in spec and value < spec["min"]:
                raise SkillError(f"{name}={value} below min {spec['min']}")
            if "max" in spec and value > spec["max"]:
                raise SkillError(f"{name}={value} above max {spec['max']}")
        out[name] = value
    return out


@dataclass
class ExecutionRecord:
    skill_id: str
    status: str            # success | failed | skipped
    seconds: float
    output: Any = None
    error: str | None = None


@dataclass
class ExecutionReport:
    records: list[ExecutionRecord] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(r.status != "failed" for r in self.records)

    def to_dict(self) -> dict:
        return {"ok": self.ok, "records": [r.__dict__ for r in self.records]}


def execute_skill(registry: SkillRegistry, skill_id: str,
                  params: dict[str, Any] | None = None,
                  context: dict[str, Any] | None = None) -> ExecutionRecord:
    """Run one skill. Only EXECUTABLE statuses may run (honest statuses)."""
    entry = registry.require_executable(skill_id)
    validated = validate_params(entry, params or {})
    fn = _load_callable(entry["implementation_ref"])
    start = time.perf_counter()
    try:
        output = fn(context or {}, **validated)
        return ExecutionRecord(skill_id, "success",
                               round(time.perf_counter() - start, 4), output)
    except Exception as exc:  # skill failures are data, not crashes
        return ExecutionRecord(skill_id, "failed",
                               round(time.perf_counter() - start, 4), None,
                               f"{type(exc).__name__}: {exc}")


def execute_plan(registry: SkillRegistry, skill_ids: list[str],
                 params_by_skill: dict[str, dict] | None = None,
                 context: dict[str, Any] | None = None,
                 stop_on_failure: bool = True) -> ExecutionReport:
    """Execute skills in dependency order with conflict checking."""
    order = check_selection(registry, skill_ids)
    report = ExecutionReport()
    for sid in order:
        rec = execute_skill(registry, sid,
                            (params_by_skill or {}).get(sid), context)
        report.records.append(rec)
        if rec.status == "failed" and stop_on_failure:
            break
    return report


def load_composition(name: str) -> dict:
    path = COMPOSITIONS_DIR / f"{name}.json"
    if not path.exists():
        raise SkillError(f"unknown composition {name!r}")
    return json.loads(path.read_text())


def execute_composition(registry: SkillRegistry, name: str,
                        signals: set[str] | None = None,
                        params_by_skill: dict[str, dict] | None = None,
                        context: dict[str, Any] | None = None) -> ExecutionReport:
    """Run a named composition. Steps may carry a `when` list of signals:
    a step runs only if at least one of its signals was observed
    (conditional execution, spec section 5)."""
    comp = load_composition(name)
    signals = signals or set()
    report = ExecutionReport()
    order = check_selection(registry, comp["skills"])
    for sid in order:
        step = next((st for st in comp.get("steps", []) if st.get("skill") == sid), None)
        if step and step.get("when"):
            if not (set(step["when"]) & signals):
                report.records.append(ExecutionRecord(sid, "skipped", 0.0,
                                                      None, "condition not met"))
                continue
        merged_params = dict(comp.get("defaults", {}).get(sid, {}))
        merged_params.update((params_by_skill or {}).get(sid, {}))
        rec = execute_skill(registry, sid, merged_params, context)
        report.records.append(rec)
        if rec.status == "failed":
            fallback = (step or {}).get("fallback")
            if fallback:
                report.records.append(execute_skill(
                    registry, fallback,
                    (params_by_skill or {}).get(fallback), context))
            else:
                break
    return report
