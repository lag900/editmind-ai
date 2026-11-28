"""Catalog migration tooling (user's integration note, Telegram 29404631).

Rules implemented from his note:
1. Backup before migration.
2. Match by SEMANTIC identity (normalized-name similarity + alias table),
   never numeric ID alone; ambiguous mappings are flagged for review.
3. Preserve handlers, params, status, evidence for matched entries; never
   upgrade a status because the catalog includes the skill. Unmatched new
   entries enter at SPECIFIED. Existing skills with no catalog match are
   kept as extensions (SKILL_9xx), reported separately.
4. Validate exactly 500 unique canonical IDs SKILL_001..500 in 25
   categories of 20 each, plus reference and alias integrity.
5/6. Report real status counts; run the test suite after migration.

Nothing here runs against the real registry until the catalog file
(editmind_500_skills.json) is actually present.
"""

from __future__ import annotations

import json
import re
import shutil
import time
from difflib import SequenceMatcher
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
REGISTRY = REPO_ROOT / "skills" / "registry.json"

AUTO_MATCH = 0.85     # above: map automatically
REVIEW_MATCH = 0.60   # between: flag for human review; below: no match

DEFAULTS = {
    "preconditions": [], "contraindications": [],
    "required_inputs": ["video"],
    "output_schema": {"type": "timeline_ops | media | analysis"},
    "parameters": [], "compatible_styles": [], "compatible_skills": [], "conflicting_skills": [],
    "dependencies": [], "execution_backend": ["ffmpeg"],
    "estimated_cost": "medium", "gpu_required": False, "gpu_validated": False,
    "cpu_fallback": True,
    "quality_checks": ["output re-probed and duration-validated"],
    "test_cases": [], "research_references": [],
    "implementation_status": "SPECIFIED",
    "status_evidence": "catalog entry; not yet implemented",
    "implementation_ref": "", "version": "0.1.0", "aliases": [],
}


def _norm(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^a-z0-9\u0600-\u06ff]+", " ", text)
    return " ".join(text.split())


def backup_registry(registry_path: Path = REGISTRY) -> Path:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    dest = registry_path.with_name(f"registry.backup-{stamp}.json")
    shutil.copy2(registry_path, dest)
    return dest


def load_catalog(path: str | Path) -> list[dict]:
    """Load the canonical catalog. Accepts a top-level list or
    {categories: {name: [skills]}} or {skills: [...]} shapes."""
    data = json.loads(Path(path).read_text())
    if isinstance(data, list):
        return data
    if isinstance(data, dict) and isinstance(data.get("skills"), list):
        return data["skills"]
    if isinstance(data, dict) and isinstance(data.get("categories"), dict):
        out = []
        for cat, entries in data["categories"].items():
            for e in entries:
                e = dict(e)
                e.setdefault("category", cat)
                out.append(e)
        return out
    raise ValueError("unrecognized catalog shape")


def map_entries(old_skills: list[dict], catalog: list[dict]) -> dict:
    """Semantic identity mapping old registry -> canonical catalog entries.

    Returns {mapping, review, unmatched_old, unmatched_new}. Mapping keys
    are old IDs, values are canonical indices into `catalog`.
    """
    mapping: dict[str, int] = {}
    review: list[dict] = []
    used: set[int] = set()

    def best(name: str, candidates: list[tuple[int, dict]]) -> tuple[int, float] | None:
        scored = [(i, SequenceMatcher(None, name, _norm(c.get("name", ""))).ratio())
                  for i, c in candidates]
        scored = [(i, r) for i, r in scored if i not in used]
        if not scored:
            return None
        return max(scored, key=lambda x: x[1])

    for old in old_skills:
        old_name = _norm(old["name"])
        # alias table: exact normalized-name equality first
        exact = [(i, c) for i, c in enumerate(catalog)
                 if _norm(c.get("name", "")) == old_name and i not in used]
        if exact:
            mapping[old["skill_id"]] = exact[0][0]
            used.add(exact[0][0])
            continue
        hit = best(old_name, list(enumerate(catalog)))
        if hit and hit[1] >= AUTO_MATCH:
            mapping[old["skill_id"]] = hit[0]
            used.add(hit[0])
        elif hit and hit[1] >= REVIEW_MATCH:
            review.append({"old_id": old["skill_id"], "old_name": old["name"],
                           "candidate_index": hit[0],
                           "candidate_name": catalog[hit[0]].get("name"),
                           "similarity": round(hit[1], 3)})
    unmatched_old = [s["skill_id"] for s in old_skills
                     if s["skill_id"] not in mapping
                     and all(r["old_id"] != s["skill_id"] for r in review)]
    unmatched_new = [i for i in range(len(catalog)) if i not in used]
    return {"mapping": mapping, "review": review,
            "unmatched_old": unmatched_old, "unmatched_new": unmatched_new}


def apply_migration(old_registry: dict, catalog: list[dict],
                    mapping: dict[str, int],
                    resolved_review: dict[str, int] | None = None) -> dict:
    """Build the migrated registry. Old matched skills are re-keyed to the
    canonical ID with the old ID kept as an alias; their status, evidence,
    handlers and parameters survive. Unmatched old skills become
    extensions. Catalog entries without a match enter at SPECIFIED."""
    resolved_review = resolved_review or {}
    old_by_id = {s["skill_id"]: s for s in old_registry["skills"]}
    effective = dict(mapping)
    effective.update(resolved_review)

    old_to_canonical: dict[str, str] = {}
    new_skills: list[dict] = []
    for idx, centry in enumerate(catalog):
        cid = centry.get("skill_id") or centry.get("id") or f"SKILL_{idx + 1:03d}"
        matched_old = next((oid for oid, ci in effective.items() if ci == idx), None)
        if matched_old:
            old = old_by_id[matched_old]
            entry = dict(old)
            entry["skill_id"] = cid
            # seed IDs collide with the canonical namespace, so aliases are
            # namespaced: SEED_SKILL_0xx is lookup-only, never a reference
            entry["aliases"] = sorted(set(entry.get("aliases", []) + [f"SEED_{matched_old}"]))
            entry["catalog_source"] = "editmind_500_skills.json"
            # catalog description enriches but never downgrades status
            if centry.get("description") and not old.get("catalog_source"):
                entry["description"] = centry["description"]
            entry["category"] = centry.get("category", old["category"])
        else:
            entry = {**DEFAULTS,
                     "skill_id": cid,
                     "name": centry.get("name", cid),
                     "category": centry.get("category", "uncategorized"),
                     "description": centry.get("description", ""),
                     "editorial_purpose": (centry.get("editorial_purpose")
                                          or centry.get("description")
                                          or f"Catalog capability specification: {centry.get('name', cid)}."),
                     "semantic_triggers": centry.get("semantic_triggers", []),
                     "catalog_source": "editmind_500_skills.json"}
        new_skills.append(entry)
        if matched_old:
            old_to_canonical[matched_old] = cid

    # re-point references through the mapping
    for entry in new_skills:
        for field in ("dependencies", "conflicting_skills", "compatible_skills"):
            entry[field] = [old_to_canonical.get(r, r) for r in entry[field]
                            if old_to_canonical.get(r, r) in {s["skill_id"] for s in new_skills} or old_to_canonical.get(r, r).startswith("SKILL_9")]

    # extensions: unmatched old skills keep working under sequential SKILL_9xx
    extensions = []
    for old in old_registry["skills"]:
        if old["skill_id"] not in old_to_canonical:
            ext = dict(old)
            ext_id = f"SKILL_{901 + len(extensions):03d}"
            ext["aliases"] = sorted(set(ext.get("aliases", []) + [f"SEED_{old['skill_id']}"]))
            ext["skill_id"] = ext_id
            extensions.append(ext)

    return {
        "registry_version": old_registry.get("registry_version", "0.1.0"),
        "migrated": time.strftime("%Y-%m-%d"),
        "provenance": ("Canonical 500-skill catalog (editmind_500_skills.json) "
                       "migrated per user integration note 2026-11-28. Seed "
                       "statuses preserved; no status was upgraded by inclusion."),
        "categories": sorted({s["category"] for s in new_skills}),
        "skills": new_skills,
        "extensions": extensions,
        "id_mapping": old_to_canonical,
    }


def validate_migrated(registry: dict) -> list[str]:
    """Hard validation per the note: 500 unique canonical IDs
    SKILL_001..500, 25 categories of 20 each, reference integrity."""
    errors: list[str] = []
    skills = registry["skills"]
    ids = [s["skill_id"] for s in skills]
    expected = {f"SKILL_{i:03d}" for i in range(1, 501)}
    if len(ids) != len(set(ids)):
        errors.append("duplicate skill IDs present")
    if set(ids) != expected:
        missing = sorted(expected - set(ids))[:5]
        extra = sorted(set(ids) - expected)[:5]
        errors.append(f"canonical ID set mismatch: missing={missing} extra={extra}")
    by_cat: dict[str, int] = {}
    for s in skills:
        by_cat[s["category"]] = by_cat.get(s["category"], 0) + 1
    if len(by_cat) != 25:
        errors.append(f"expected 25 categories, got {len(by_cat)}")
    for cat, count in sorted(by_cat.items()):
        if count != 20:
            errors.append(f"category {cat}: expected 20 skills, got {count}")
    known = set(ids) | {e["skill_id"] for e in registry.get("extensions", [])}
    aliases = {a for s in skills + registry.get("extensions", [])
               for a in s.get("aliases", [])}
    for s in skills:
        for field in ("dependencies", "conflicting_skills", "compatible_skills"):
            for ref in s[field]:
                if ref not in known:
                    errors.append(f"{s['skill_id']}: {field} -> unknown {ref}")
    if aliases & set(ids):
        errors.append("an alias collides with a canonical ID")
    if len(aliases) != len(set(aliases)):
        errors.append("duplicate aliases present")
    return errors
