"""Creative Director (Phase 5): semantic segmentation of the spoken content
and per-segment multimedia decisions, producing one unified executable
multi-track editing plan.

Generic by design: no per-video fixtures, no content hardcoded for one
recording. Segmentation is lexical (term-vector cosine between adjacent ASR
segments + measured pauses); visual decisions are editorial rules over
spoken-content signals (definition markers, code terminology, statistics);
sound selection is delegated to SoundX's measured library index. Every
decision records its reason so the manifest explains itself.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

# ---------------------------------------------------------------------------
# Semantic segmentation
# ---------------------------------------------------------------------------

_TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9_+#.-]*|[\u0600-\u06FF]+")

# Generic Arabic function words + English stopwords (language stoplists,
# not video-specific content).
_STOP = set("""في من على الى عن او ثم لا ما هو هي هذا هذه ذلك التي الذي كان
كانت يكون كل بعد قبل عند عندما اذا لو ان أن إن لن لم لما مع بين حتى منذ
ااا اه يعني طيب بس كده اهو
the a an and or of to in is are was were it this that with for on as at by
""".split())


def terms_of(text: str) -> list[str]:
    return [t.lower() for t in _TOKEN.findall(text)
            if t.lower() not in _STOP and len(t) > 1]


def _vec(terms: list[str]) -> dict[str, float]:
    v: dict[str, float] = {}
    for t in terms:
        v[t] = v.get(t, 0.0) + 1.0
    n = math.sqrt(sum(x * x for x in v.values())) or 1.0
    return {k: x / n for k, x in v.items()}


def _cos(a: dict[str, float], b: dict[str, float]) -> float:
    return sum(v * b.get(k, 0.0) for k, v in a.items())


@dataclass
class Segment:
    start: float              # source seconds
    end: float
    text: str
    terms: list[str]
    latin_terms: list[str]
    numbers: list[str]
    boundary_scores: list[float] = field(default_factory=list)

    @property
    def duration(self) -> float:
        return self.end - self.start


def segment_semantically(asr_segments: list[dict], *,
                         min_dur: float = 4.0, max_dur: float = 16.0,
                         pause_boundary: float = 0.9,
                         topic_threshold: float = 0.35) -> list[Segment]:
    """Group ASR segments into semantic segments. A boundary opens where a
    measured pause exceeds pause_boundary seconds OR the lexical cosine
    between adjacent ASR segments drops below topic_threshold (topic
    shift); segments are merged up to min_dur and split past max_dur."""
    out: list[Segment] = []
    cur: dict | None = None
    prev_vec: dict[str, float] | None = None
    prev_end = 0.0
    for s in asr_segments:
        terms = terms_of(s["text"])
        vec = _vec(terms)
        sim = _cos(prev_vec, vec) if prev_vec is not None else 1.0
        pause = s["start"] - prev_end
        boundary = (cur is not None and cur["end"] - cur["start"] >= min_dur
                    and (pause >= pause_boundary or sim < topic_threshold))
        force = (cur is not None and cur["end"] - cur["start"] >= max_dur
                 and (pause >= 0.25 or sim < 0.6))
        if boundary or force:
            out.append(cur)
            cur = None
        if cur is None:
            cur = {"start": s["start"], "end": s["end"],
                   "text": s["text"].strip(), "terms": list(terms),
                   "scores": [round(sim, 3)]}
        else:
            cur["end"] = s["end"]
            cur["text"] += " " + s["text"].strip()
            cur["terms"] += terms
            cur["scores"].append(round(sim, 3))
        prev_vec = _vec(cur["terms"][-24:])  # trailing window
        prev_end = s["end"]
    if cur is not None:
        out.append(cur)
    segs = []
    for c in out:
        lat = sorted({t for t in c["terms"] if re.fullmatch(r"[a-z0-9_+#.-]+", t)
                      and len(t) > 2}, key=c["terms"].index)
        nums = re.findall(r"\d[\d,]*", c["text"])
        segs.append(Segment(c["start"], c["end"], c["text"], c["terms"],
                            lat, nums, c["scores"]))
    return segs


# ---------------------------------------------------------------------------
# Per-segment editorial decisions (generic educational rules)
# ---------------------------------------------------------------------------

_DEFINITION_MARKERS = ("يعني", "اختصار", "تعريف", "هو عبارة", "هي عبارة",
                       "definition", "means")
_CODE_TERMS = {"function", "def", "return", "parameter", "parameters",
               "class", "loop", "variable", "array", "list", "dict",
               "dictionary", "string", "integer", "boolean", "lambda",
               "import", "module", "database", "query", "api", "compile"}

# Arabic-script transliterations of the same CS vocabulary (Egyptian
# educational speech code-switches BOTH ways; small ASR models often emit
# the Arabic-script form). A language resource, not video-specific content.
_CODE_TERMS_AR = {"فونكشن", "الفونكشن", "ديف", "ريترن", "الريترن",
                  "براميتر", "براميترز", "البراميتر", "براميترز",
                  "كلاس", "الكلاس", "لوب", "اللوب", "فاريابل", "اري",
                  "ليست", "الليست", "ديكشنري", "سترينج", "انتجر", "بوليان",
                  "لامبدا", "امبورت", "موديول", "داتابيز", "الداتابيز",
                  "كويري", "ايه", "باي", "كومبايل"}


@dataclass
class VisualDecision:
    kind: str            # speaker | term_card | code_card | stat_card
    reason: str
    title: str = ""
    body: str = ""
    camera: str = "none"  # none | punch_in
    sound: str = ""       # soundx type for the entrance


def decide_visual(seg: Segment, *, speaker_streak: int) -> VisualDecision:
    """One visual decision per semantic segment, with the reason recorded.
    Cards are chosen only when the spoken content carries a presentational
    payload (a definition, code terminology, or a statistic); otherwise the
    speaker stays, with an occasional measured punch-in for emphasis."""
    text_l = seg.text.lower()
    latin = [t for t in seg.latin_terms]
    code_hits = [t for t in latin if t in _CODE_TERMS]
    ar_hits = [t for t in seg.terms if t in _CODE_TERMS_AR]
    if seg.numbers and seg.duration >= 2.0:
        return VisualDecision(
            "stat_card", f"spoken statistic {seg.numbers} carries a number "
            "worth pinning on screen", title=seg.numbers[0],
            body=seg.text.strip(), sound="impact")
    if any(m in seg.text for m in _DEFINITION_MARKERS) and latin:
        return VisualDecision(
            "term_card", "definition marker with a named term - a term "
            "card aids recall", title=latin[0], body=seg.text.strip(),
            sound="whoosh")
    if code_hits or ar_hits:
        hits = code_hits[:3] if code_hits else ar_hits[:3]
        return VisualDecision(
            "code_card", f"code terminology spoken ({', '.join(hits)})"
            " - a code reference card supports the explanation",
            title=" / ".join(code_hits[:3]) if code_hits else hits[0],
            body=seg.text.strip(), sound="whoosh")
    camera = "punch_in" if speaker_streak >= 2 else "none"
    return VisualDecision(
        "speaker", "no presentational payload - the speaker carries this "
        "segment best" + ("; punch-in after long speaker streak for "
                          "emphasis" if camera == "punch_in" else ""),
        camera=camera)


def plan_visuals(segments: list[Segment], *,
                 max_card_fraction: float = 0.5) -> list[VisualDecision]:
    """Visual variety balance: cards never exceed max_card_fraction of
    segments - least-payload cards demote back to speaker."""
    decisions = []
    streak = 0
    for seg in segments:
        d = decide_visual(seg, speaker_streak=streak)
        streak = 0 if d.kind != "speaker" else streak + 1
        decisions.append(d)
    card_idx = [i for i, d in enumerate(decisions) if d.kind != "speaker"]
    cap = max(1, int(round(len(segments) * max_card_fraction)))
    if len(card_idx) > cap:
        rank = sorted(card_idx, key=lambda i: decisions[i].kind != "stat_card"
                      and len(decisions[i].title) < 3)
        for i in rank[cap:]:
            decisions[i] = VisualDecision(
                "speaker", f"variety cap {cap} cards per video - demoted")
    return decisions


# ---------------------------------------------------------------------------
# Unified plan
# ---------------------------------------------------------------------------

def source_to_output_map(clips: list[dict], transitioned: set[int],
                         d: float,
                         durations: dict[int, float] | None = None) -> list[tuple[float, float, float]]:
    """(source_start, source_end, output_start) per kept clip, accounting
    for transition segments the executor splices in (its exact assembly:
    clip minus tail d, transition d, next clip minus head d). Per-junction
    durations override d (short dissolves are 0.25s, GLSL scenes 0.6s)."""
    dur = durations or {}
    out = []
    t = 0.0
    n = len(clips)
    for i, c in enumerate(clips):
        start = c["source_start"] + (dur.get(i - 1, d) if i - 1 in transitioned else 0.0)
        end = c["source_end"] - (dur.get(i, d) if i in transitioned else 0.0)
        out.append((start, end, t))
        t += end - start
        if i in transitioned:
            t += dur.get(i, d)
    return out


def map_time(src_t: float, mapping: list[tuple[float, float, float]]) -> float | None:
    for s0, s1, o0 in mapping:
        if s0 <= src_t <= s1:
            return o0 + (src_t - s0)
    return None
