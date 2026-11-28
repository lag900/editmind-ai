"""Skill registry: load, strictly validate, query.

Validation is real: every entry is checked against skills/schema.json
(jsonschema), IDs must be unique, and dependency/conflict references must
point at existing skills.
"""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema

REGISTRY_PATH = Path(__file__).resolve().parent.parent.parent / "skills" / "registry.json"
SCHEMA_PATH = Path(__file__).resolve().parent.parent.parent / "skills" / "schema.json"

EXECUTABLE_STATUSES = ("UNIT_TESTED", "INTEGRATION_TESTED", "GPU_VALIDATED",
                       "HUMAN_REVIEWED")
STATUS_ORDER = ["RESEARCHED", "SPECIFIED", "IMPLEMENTING", "IMPLEMENTED",
                "UNIT_TESTED", "INTEGRATION_TESTED", "GPU_VALIDATED",
                "HUMAN_REVIEWED", "BLOCKED", "UNSUPPORTED"]


class SkillError(RuntimeError):
    pass


class SkillRegistry:
    def __init__(self, path: str | Path = REGISTRY_PATH):
        self.path = Path(path)
        data = json.loads(self.path.read_text())
        self.provenance = data.get("provenance", "")
        self.categories = data.get("categories", [])
        self.skills: dict[str, dict] = {}
        schema = json.loads(SCHEMA_PATH.read_text())
        for entry in data["skills"]:
            jsonschema.validate(entry, schema)
            sid = entry["skill_id"]
            if sid in self.skills:
                raise SkillError(f"duplicate skill_id {sid}")
            self.skills[sid] = entry
        # extensions: capabilities kept outside the canonical catalog
        # (user integration note, step 3). Same validation, SKILL_9xx IDs.
        self.extensions: dict[str, dict] = {}
        for entry in data.get("extensions", []):
            jsonschema.validate(entry, schema)
            self.extensions[entry["skill_id"]] = entry
        self._check_references()

    def _check_references(self) -> None:
        known = set(self.skills) | set(self.extensions)
        for sid, entry in list(self.skills.items()) + list(self.extensions.items()):
            for field in ("dependencies", "conflicting_skills", "compatible_skills"):
                for ref in entry[field]:
                    if ref not in known:
                        raise SkillError(f"{sid}: {field} references unknown {ref}")

    def get(self, skill_id: str) -> dict:
        if skill_id in self.skills:
            return self.skills[skill_id]
        if skill_id in self.extensions:
            return self.extensions[skill_id]
        # alias lookup (SEED_SKILL_0xx), lookup-only per migration rules
        for entry in list(self.skills.values()) + list(self.extensions.values()):
            if skill_id in entry.get("aliases", []):
                return entry
        raise SkillError(f"unknown skill {skill_id}")

    def by_category(self, category: str) -> list[dict]:
        return [s for s in self.skills.values() if s["category"] == category]

    def by_status(self, status: str) -> list[dict]:
        return [s for s in self.skills.values()
                if s["implementation_status"] == status]

    def executable(self) -> list[dict]:
        """Skills whose status permits real execution (never SPECIFIED)."""
        return [s for s in list(self.skills.values()) + list(self.extensions.values())
                if s["implementation_status"] in EXECUTABLE_STATUSES
                and s.get("implementation_ref")]

    def require_executable(self, skill_id: str) -> dict:
        entry = self.get(skill_id)
        if entry["implementation_status"] not in EXECUTABLE_STATUSES:
            raise SkillError(
                f"{skill_id} status is {entry['implementation_status']}: "
                f"metadata exists but it is not a tested capability")
        if not entry.get("implementation_ref"):
            raise SkillError(f"{skill_id} has no implementation_ref")
        return entry

    def coverage(self) -> dict:
        """Coverage numbers computed from the registry itself (spec s.14)."""
        by_status: dict[str, int] = {}
        for s in self.skills.values():
            by_status[s["implementation_status"]] = \
                by_status.get(s["implementation_status"], 0) + 1
        by_cat: dict[str, dict] = {}
        for s in self.skills.values():
            c = by_cat.setdefault(s["category"], {"total": 0, "executable": 0})
            c["total"] += 1
            if s["implementation_status"] in EXECUTABLE_STATUSES:
                c["executable"] += 1
        ext_status: dict[str, int] = {}
        for s in self.extensions.values():
            ext_status[s["implementation_status"]] = ext_status.get(s["implementation_status"], 0) + 1
        return {
            "note": self.provenance,
            "total_registered": len(self.skills),
            "by_status": by_status,
            "by_category": by_cat,
            "executable_total": len(self.executable()),
            "extensions_total": len(self.extensions),
            "extensions_by_status": ext_status,
        }
