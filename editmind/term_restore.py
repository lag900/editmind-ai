"""Restore Latin technical terms that ASR wrote as Arabic letter-spellings.

His standing caption rule: English technical terms stay Latin, never
transliterated. Egyptian educational speech often SPELLS a term letter by
letter ("def" -> spoken D-E-F); ASR then emits the Arabic names of the
English letters (دي اي اف) or a hyphenated cluster (دي-اي-اف), sometimes
duplicating a letter for a stutter (دي اي اي اي اف). This pass detects
runs of Arabic English-letter names and, only when the joined letters
(after collapsing consecutive duplicates) exactly match a known technical
term, replaces the run with the single Latin term. Every replacement is
recorded for the audit; unmatched runs stay untouched (never a rewrite
of speech, only restoration of a verified technical term).
"""

# Arabic names speakers use for English letters when spelling aloud.
LETTER_NAMES = {
    "ايه": "a", "اي": "e",  # اي covers both A and E in Egyptian speech;
                            # the lexicon match decides which reading wins
    "بي": "b", "سي": "c", "دي": "d", "اف": "f", "جي": "g",
    "اتش": "h", "جاي": "j", "كي": "k", "ال": "l", "ام": "m",
    "ان": "n", "او": "o", "كيو": "q", "ار": "r", "اس": "s",
    "تي": "t", "يو": "u", "في": "v", "دبليو": "w", "اكس": "x",
    "واي": "y", "زد": "z", "زي": "z",
}

# Fillers that can sit inside a spelled run without breaking it.
_FILLERS = {"ااا", "اه", "امم", "اهه"}


def _letters_of(token: str):
    """Letter sequence for a token, or None if it is not letter-names.
    Handles hyphenated clusters (دي-اي-اف) and single names (دي)."""
    parts = token.split("-")
    letters = []
    for p in parts:
        p = p.strip()
        if p not in LETTER_NAMES:
            return None
        letters.append(LETTER_NAMES[p])
    return letters


def _collapse_dups(letters):
    out = []
    for ch in letters:
        if not out or out[-1] != ch:
            out.append(ch)
    return out


def restore_latin_terms(segments, lexicon, audit_list):
    """In-place restoration on corrected-transcript segments.

    lexicon: iterable of known Latin technical terms (lowercase).
    audit_list: every replacement appended as a dict.
    Returns the number of restored runs.
    """
    lex = {t.lower() for t in lexicon}
    restored = 0
    for seg in segments:
        words = seg.get("words", [])
        i = 0
        while i < len(words):
            if _letters_of(words[i]["word"]) is None:
                i += 1
                continue
            # extend the run across letter tokens, skipping fillers
            j = i
            letters, spans = [], []
            while j < len(words):
                ls = _letters_of(words[j]["word"])
                if ls is not None:
                    letters.extend(ls)
                    spans.append(j)
                    j += 1
                elif (words[j]["word"] in _FILLERS and j + 1 < len(words)
                      and _letters_of(words[j + 1]["word"]) is not None):
                    j += 1  # filler inside a run; keep scanning
                else:
                    break
            if len(spans) >= 2 or (spans and len(letters) >= 2):
                raw = "".join(letters)
                collapsed = "".join(_collapse_dups(letters))
                match = None
                if raw in lex:
                    match = raw
                elif collapsed in lex:
                    match = collapsed
                if match:
                    first, last = spans[0], spans[-1]
                    arabic = " ".join(words[k]["word"]
                                      for k in range(i, last + 1))
                    # drop stutter/filler residue directly before the run
                    # (ااا in "يعملوا ااا دي اي اي اي اف"); his rule: no raw
                    # ASR debris in captions
                    dropped = []
                    while i > 0 and words[i - 1]["word"] in _FILLERS:
                        dropped.append(words.pop(i - 1)["word"])
                        i -= 1
                        first -= 1
                        last -= 1
                    words[i] = {"word": match,
                                "start": words[first]["start"],
                                "end": words[last]["end"],
                                "source": "latin-restored"}
                    del words[i + 1:last + 1]
                    seg["text"] = " ".join(w["word"] for w in words)
                    audit_list.append({
                        "arabic": arabic, "latin": match,
                        "t": words[i]["start"],
                        "dropped_fillers": dropped,
                        "rule": "letter-spelling of a known Latin term "
                                "(never-transliterate rule)"})
                    restored += 1
            i += 1
    return restored
