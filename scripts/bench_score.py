#!/usr/bin/env python3
"""Score ASR benchmark rows against the reference and emit the report table.
Usage: bench_score.py <reference.txt>
Recomputes WER/CER + English-term accuracy for every row in /tmp/asr_bench/.
PROVISIONAL reference until the user corrects it.
"""
import json, os, re, sys

import jiwer

OUT = "/tmp/asr_bench"

def normalize_ar(t):
    t = re.sub(r"[ً-ْٰ]", "", t)
    t = (t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
          .replace("ة", "ه").replace("ى", "ي"))
    t = re.sub(r"[^\w\s]", " ", t, flags=re.UNICODE)
    return " ".join(t.split()).lower()

def lat_terms(t):
    return set(x.lower() for x in re.findall(r"[A-Za-z][A-Za-z0-9_+#]*", t))

def main():
    ref_raw = open(sys.argv[1]).read()
    ref = normalize_ar(ref_raw)
    ref_terms = lat_terms(ref_raw)
    rows = []
    for f in sorted(os.listdir(OUT)):
        if not f.endswith(".json") or f == "report.json":
            continue
        d = json.load(open(f"{OUT}/{f}"))
        hyp = normalize_ar(d["text"])
        hyp_terms = lat_terms(d["text"])
        d["wer_vs_provisional"] = round(jiwer.wer(ref, hyp), 4)
        d["cer_vs_provisional"] = round(jiwer.cer(ref, hyp), 4)
        hit = ref_terms & hyp_terms
        d["english_term_accuracy"] = (round(len(hit) / len(ref_terms), 3)
                                      if ref_terms else None)
        d["english_terms_hit"] = sorted(hit)
        d["english_terms_missed"] = sorted(ref_terms - hyp_terms)
        json.dump(d, open(f"{OUT}/{f}", "w"), ensure_ascii=False, indent=1)
        rows.append(d)
    rows.sort(key=lambda r: r["wer_vs_provisional"] or 9)
    report = {"reference": sys.argv[1],
              "reference_status": "PROVISIONAL (best ASR transcript; "
                                  "pending user correction)",
              "rows": [{k: r.get(k) for k in (
                  "model", "compute_type", "device", "beam_size",
                  "wer_vs_provisional", "cer_vs_provisional",
                  "english_term_accuracy", "elapsed_s", "rtf",
                  "peak_ram_mb", "language_probability")} for r in rows]}
    json.dump(report, open(f"{OUT}/report.json", "w"), ensure_ascii=False,
              indent=1)
    for r in report["rows"]:
        print(json.dumps(r, ensure_ascii=False))

if __name__ == "__main__":
    main()
