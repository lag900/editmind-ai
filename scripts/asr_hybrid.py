#!/usr/bin/env python3
"""Hybrid ASR pass: small-ASR word timings + drone-v4 reference text,
anchor-constrained alignment (editmind/asr_align.py), producing a
corrected timed transcript. The original transcript is never modified;
original and corrected are separate files with a per-word audit.

Production note: on the user's GPU the Quality mode runs drone-v4's own
audio alignment (whisper.cpp token/DTW timestamps). In this CPU sandbox
drone-v4 runs at RTF 36.7 (1 core), so timings here come from small's
audio-derived word timestamps and are labeled as such.

Usage: python3 scripts/asr_hybrid.py TIMED_TRANSCRIPT REFERENCE_TEXT_JSON
           OUT_CORRECTED OUT_AUDIT
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from editmind.asr_align import align, normalize
from editmind.creative_director import _CODE_TERMS
from editmind.term_restore import restore_latin_terms


def _resegment(orig_segments, aligned):
    """Assign aligned words back onto the original segment boundaries."""
    bounds = [(s["start"], s["end"]) for s in orig_segments]
    groups = [[] for _ in bounds]
    for w in aligned:
        t = w["start"]
        gi = len(bounds) - 1
        for i, (s0, s1) in enumerate(bounds):
            if t < s1:
                gi = i
                break
        groups[gi].append({"word": w["word"], "start": w["start"],
                           "end": w["end"], "source": w["source"]})
    out = []
    for (s0, s1), words in zip(bounds, groups):
        if not words:
            continue
        out.append({
            "start": words[0]["start"],
            "end": words[-1]["end"],
            "text": " ".join(w["word"] for w in words),
            "words": words,
        })
    return out


def main() -> int:
    tr_path, ref_path, out_path, audit_path = sys.argv[1:5]
    tr = json.load(open(tr_path))
    ref = json.load(open(ref_path))
    ref_text = ref["text"]
    ref_words = ref_text.split()

    asr_words = []
    for s in tr["segments"]:
        for w in s.get("words", []):
            asr_words.append({"word": w["word"].strip(),
                              "start": w["start"], "end": w["end"]})
    asr_words = [w for w in asr_words if w["word"]]
    asr_words.sort(key=lambda x: x["start"])

    aligned, ops, subs, dels = align(asr_words, ref_words)

    # WER of the ORIGINAL small transcript vs the drone-v4 reference
    # (labeled: reference is drone-v4, not his corrected transcript)
    a = [normalize(w["word"]) for w in asr_words]
    b = [normalize(w) for w in ref_words]
    import difflib
    sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    matches = sum(z for _, _, z in sm.get_matching_blocks())
    # Levenshtein word distance for an honest WER
    n, m = len(a), len(b)
    dp = list(range(m + 1))
    for i in range(1, n + 1):
        prev, dp[0] = dp[0], i
        for j in range(1, m + 1):
            prev, dp[j] = dp[j], min(
                dp[j] + 1, dp[j - 1] + 1, prev + (a[i - 1] != b[j - 1]))
    wer = dp[m] / m if m else 0.0

    corrected = {
        "language": tr.get("language", "ar"),
        "hybrid": {
            "timing_source": "whisper-small word timestamps (audio-derived)",
            "text_source": ref.get("model", "drone-v4"),
            "alignment": "anchor-constrained Needleman-Wunsch",
            "label": "WER measured vs drone-v4 reference; his corrected "
                     "transcript still pending",
        },
        # Segment boundaries come from the TIMED transcript (small), not
        # from the aligned word stream: flattening 14 segments into one
        # collapsed the director's semantic segmentation to a single
        # card (measured: sfx 4->1, all code cards lost). Each aligned
        # word joins the small segment whose window contains its start.
        "segments": _resegment(tr["segments"], aligned),
    }
    # His standing caption rule: Latin technical terms stay Latin.
    # Restore Arabic letter-spellings of known terms (دي اي اف -> def);
    # every replacement is audited, unmatched runs stay untouched.
    latin_rest = []
    n_restored = restore_latin_terms(corrected["segments"], _CODE_TERMS,
                                     latin_rest)
    Path(out_path).write_text(json.dumps(corrected, ensure_ascii=False,
                                         indent=1))
    audit = {
        "ops": ops,
        "latin_restorations": latin_rest,
        "wer_small_vs_drone_v4": round(wer, 4),
        "n_small_words": len(asr_words), "n_ref_words": len(ref_words),
        "substitutions": [{"asr": s, "ref": r, "t": t}
                          for s, r, t in subs],
        "deletions": [{"word": w, "t": t} for w, t in dels],
    }
    Path(audit_path).write_text(json.dumps(audit, ensure_ascii=False,
                                           indent=1))
    print("ops:", ops, "WER(small vs drone-v4):", f"{wer:.1%}",
          "latin-restored:", n_restored)
    print("subs:")
    for s, r, t in subs:
        print(f"  {t:6.2f}  {s!r} -> {r!r}")
    print("dels:")
    for w, t in dels:
        print(f"  {t:6.2f}  dropped {w!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
