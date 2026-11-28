#!/usr/bin/env python3
"""Word-level alignment of a corrected transcript (no timings) onto a
timed ASR transcript (worse text, real word timings).

Use case: a small ASR gives word timestamps but mishears; a stronger
model gives better text without timings. Needleman-Wunsch on normalized
word forms maps every corrected word to a real timestamp (matched /
substituted pairs take the ASR timing; inserted words interpolate
between their aligned neighbours). Speech is never rewritten beyond
what the correction model supplies: matched words keep the ASR surface
form, substitutions are recorded one-to-one in the report so every
changed word is auditable.
"""
from __future__ import annotations

import re

_ALEF = dict.fromkeys(map(ord, "أإآٱ"), "ا")
_DIAC = re.compile(r"[ً-ْٰـ]")
_PUNCT = re.compile(r"[^\w ]+", re.UNICODE)


def normalize(w: str) -> str:
    w = _DIAC.sub("", w).translate(_ALEF).replace("ى", "ي")
    w = _PUNCT.sub("", w).strip().lower()
    return w


def _cost(a: str, b: str) -> float:
    if a == b:
        return 0.0
    # shared prefix of >= 3 chars (Arabic roots) counts as near-match
    n = 0
    for ca, cb in zip(a, b):
        if ca != cb:
            break
        n += 1
    return 0.6 if n >= 3 else 1.0


def _anchor_blocks(a: list[str], b: list[str],
                   min_run: int = 2) -> list[tuple[int, int, int]]:
    """Exact-match anchor runs (normalized forms) between the two word
    sequences. Runs of >= min_run identical words are trusted as hard
    anchors: a long reference (e.g. drone-v4's 122 words vs small's 90)
    otherwise drifts a global alignment off by whole phrases (measured:
    البايس aligned onto اختاروا)."""
    import difflib
    sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    return [(x, y, z) for x, y, z in sm.get_matching_blocks() if z >= min_run]


def align(asr_words: list[dict], ref_words: list[str], use_anchors: bool = True):
    """asr_words: [{word,start,end}]; ref_words: corrected surface forms.
    Anchor-constrained by default: each inter-anchor gap is aligned
    independently (NW), so a long insertion/deletion can never pull
    distant matches out of place. Returns (aligned_words, ops, subs, dels)
    where aligned words carry source in {match, sub, ins}; subs and dels
    are auditable (old, new, t) / (word, t) lists."""
    a = [normalize(w["word"]) for w in asr_words]
    b = [normalize(w) for w in ref_words]
    anchors = _anchor_blocks(a, b) if use_anchors else []
    # split into independent segments: (asr_lo, asr_hi, ref_lo, ref_hi)
    segments = []
    ai = bi = 0
    for x, y, z in anchors + [(len(a), len(b), 0)]:
        segments.append((ai, x, bi, y))
        for k in range(z):  # the anchor run itself aligns 1:1
            segments.append((x + k, x + k + 1, y + k, y + k + 1))
        ai, bi = x + z, y + z

    out = []
    subs = []
    dels = []
    for a0, a1, b0, b1 in segments:
        seg_out, seg_ops, seg_subs, seg_dels = _align_span(
            asr_words[a0:a1], ref_words[b0:b1], a[a0:a1], b[b0:b1])
        out.extend(seg_out)
        subs.extend(seg_subs)
        dels.extend(seg_dels)

    # interpolate timings for inserted words from aligned neighbours
    last_end = None
    for k, w in enumerate(out):
        if w["start"] is not None:
            last_end = w["end"]
            continue
        nxt = next((x for x in out[k + 1:] if x["start"] is not None), None)
        t0 = last_end if last_end is not None else (
            nxt["start"] if nxt else 0.0)
        t1 = nxt["start"] if nxt else t0 + 0.25
        mid = (t0 + t1) / 2
        w["start"], w["end"] = round(t0, 3), round(max(t0 + 0.05, mid), 3)
        if nxt:
            nxt["start"] = max(nxt["start"], w["end"])
    ops = {"match": sum(1 for w in out if w["source"] == "match"),
           "sub": len(subs),
           "ins": sum(1 for w in out if w["source"] == "ins"),
           "del": len(dels)}
    return out, ops, subs, dels


def _align_span(asr_words, ref_words, a, b):
    n, m = len(a), len(b)
    SUB_OK, GAP = 1.0, 1.2
    dp = [[0.0] * (m + 1) for _ in range(n + 1)]
    bt = [[None] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        dp[i][0] = i * GAP
        bt[i][0] = "del"
    for j in range(1, m + 1):
        dp[0][j] = j * GAP
        bt[0][j] = "ins"
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            sub = dp[i - 1][j - 1] + (_cost(a[i - 1], b[j - 1])
                                      if a[i - 1] and b[j - 1] else SUB_OK)
            dele = dp[i - 1][j] + GAP
            ins = dp[i][j - 1] + GAP
            best = min(sub, dele, ins)
            dp[i][j] = best
            bt[i][j] = "sub" if best == sub else ("del" if best == dele
                                                  else "ins")
    # traceback
    pairs = []  # (asr_idx or None, ref_idx or None)
    i, j = n, m
    while i > 0 or j > 0:
        op = bt[i][j]
        if op == "sub":
            pairs.append((i - 1, j - 1))
            i, j = i - 1, j - 1
        elif op == "del":
            pairs.append((i - 1, None))
            i -= 1
        else:
            pairs.append((None, j - 1))
            j -= 1
    pairs.reverse()

    out = []
    subs = []
    dels = []
    for ai, ri in pairs:
        if ai is not None and ri is not None:
            w = dict(asr_words[ai])
            if _cost(a[ai], b[ri]) == 0.0:
                w["source"] = "match"          # keep ASR surface form
            else:
                subs.append((asr_words[ai]["word"], ref_words[ri],
                             w["start"]))
                w["word"] = ref_words[ri]      # corrected form
                w["source"] = "sub"
            out.append(w)
        elif ri is not None:
            out.append({"word": ref_words[ri], "start": None, "end": None,
                        "source": "ins"})
        else:
            # deletion: an ASR word the reference does not have. Never
            # silent - recorded for the audit (the 'never delete useful
            # speech' rule is enforced by review of this list).
            dels.append((asr_words[ai]["word"], asr_words[ai]["start"]))
    ops = {"match": sum(1 for w in out if w["source"] == "match"),
           "sub": len(subs),
           "ins": sum(1 for w in out if w["source"] == "ins"),
           "del": len(dels)}
    return out, ops, subs, dels
