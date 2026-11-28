"""Coverage dashboard: reports/skill_coverage.json computed from the live
registry and test results (Phase 2 spec section 14). Every number comes
from the registry; nothing is hand-written."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from .skills.registry import SkillRegistry

REPORTS_DIR = Path(__file__).resolve().parent.parent / "reports"


def build_coverage() -> dict:
    registry = SkillRegistry()
    coverage = registry.coverage()
    # real test result for the suite
    proc = subprocess.run(
        ["python3", "-m", "pytest", "tests/", "-q", "--tb=no", "-p", "no:cacheprovider"],
        capture_output=True, text=True,
        cwd=Path(__file__).resolve().parent.parent)
    summary = proc.stdout.strip().splitlines()[-1] if proc.stdout else "unknown"
    report = {
        "generated_by": "editmind reporting.build_coverage",
        "coverage": coverage,
        "test_suite_summary": summary,
        "test_suite_exit": proc.returncode,
    }
    REPORTS_DIR.mkdir(exist_ok=True)
    (REPORTS_DIR / "skill_coverage.json").write_text(json.dumps(report, indent=2))
    status = {s["skill_id"]: s["implementation_status"]
              for s in registry.skills.values()}
    (REPORTS_DIR / "implementation_status.json").write_text(
        json.dumps(status, indent=2))
    return report
