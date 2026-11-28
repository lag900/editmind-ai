"""ChromaX skill handlers: SKILL_281 / SKILL_282 / SKILL_285.

Traditional CPU keying via editmind.chromax. Every handler renders real
output and returns probed facts plus pixel-measured metrics.
"""

from __future__ import annotations

from .. import chromax


def green_screen_removal(context: dict, key_color: str = chromax.DEFAULT_KEY,
                         similarity: float = 0.10, blend: float = 0.05) -> dict:
    """SKILL_281: remove the green screen; deliver the alpha matte video
    plus numeric matte statistics measured from decoded pixels."""
    src, out = context["input"], context["output"]
    facts = chromax.extract_matte(src, out, key_color, similarity, blend)
    facts["matte"] = chromax.matte_stats(out)
    return facts


def chroma_key(context: dict, key_color: str = chromax.DEFAULT_KEY,
               similarity: float = 0.10, blend: float = 0.05,
               despill: bool = True) -> dict:
    """SKILL_282: keyed foreground with a real alpha channel (argb .mov),
    despilled by default."""
    src, out = context["input"], context["output"]
    return chromax.key_foreground(src, out, key_color, similarity, blend,
                                  despill)


def background_replacement(context: dict, key_color: str = chromax.DEFAULT_KEY,
                           similarity: float = 0.10,
                           blend: float = 0.05) -> dict:
    """SKILL_285: key the subject and composite it over a replacement
    background (context must include "background")."""
    src, out = context["input"], context["output"]
    bg = context.get("background")
    if not bg:
        raise chromax.MediaError("background_replacement needs context['background']")
    facts = chromax.composite_over(src, bg, out, key_color, similarity, blend)
    facts["residual_spill"] = chromax.residual_spill(out)
    return facts
