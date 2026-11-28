"""Professional Editing Director (deterministic baseline).

Turns an analysis context into an editing plan: ordered skill IDs,
parameters, and a per-skill editorial justification answering the spec
section 7 questions. The Director can and must return an empty plan when
no edit is justified. An LLM can later write the justifications; the
selection mechanics and the justification requirement stay.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .registry import SkillRegistry
from .router import RoutingContext, route


@dataclass
class PlannedEdit:
    skill_id: str
    params: dict = field(default_factory=dict)
    justification: str = ""


@dataclass
class EditingPlan:
    edits: list[PlannedEdit]
    style: str
    note: str

    def to_dict(self) -> dict:
        return {
            "style": self.style,
            "note": self.note,
            "edits": [
                {"skill_id": e.skill_id, "params": e.params,
                 "justification": e.justification}
                for e in self.edits
            ],
        }


_JUSTIFICATION = {
    "SKILL_001": "Measured silences longer than the threshold carry no information; removing them tightens pacing while short pauses (rhythm, emphasis) are preserved by construction.",
    "SKILL_002": "A word-level transcript is required for captions, concept detection and meaning-safe cuts.",
    "SKILL_003": "Captions improve comprehension and accessibility; they are remapped through the cut so they never describe removed footage.",
    "SKILL_004": "Arabic and mixed captions must render with correct RTL direction or they mislead the reader (measured 2026-11-28).",
    "SKILL_005": "The plan is not real until it is a validated render; duration and streams are re-probed.",
}


def direct(registry: SkillRegistry, ctx: RoutingContext,
           signals_description: str = "") -> EditingPlan:
    result = route(registry, ctx)
    if not result.selected:
        return EditingPlan([], ctx.style,
                           f"NO-OP decision: {result.note}. No skill had a "
                           f"justified trigger in this context ({signals_description}).")
    edits = [
        PlannedEdit(sid, {},
                    _JUSTIFICATION.get(sid,
                        f"Triggered by observed signals {sorted(set(registry.get(sid)['semantic_triggers']) & ctx.signals)}; "
                        f"purpose: {registry.get(sid)['editorial_purpose']}"))
        for sid in result.selected
    ]
    return EditingPlan(edits, ctx.style, result.note)
