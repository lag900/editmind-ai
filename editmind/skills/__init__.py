"""Skill framework: registry, routing, execution, composition.

Status honesty rule (Phase 2 spec section 3): a skill is callable only at
UNIT_TESTED or beyond, and its entry must name the test that proves it.
Everything else is metadata, never presented as capability.
"""

from .registry import SkillRegistry, SkillError  # noqa: F401
