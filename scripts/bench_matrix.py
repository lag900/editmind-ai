#!/usr/bin/env python3
"""ASR precision benchmark (user spec 30209217 section 2): identical weights
across compute types, identical decode settings, full telemetry.
Usage: bench_matrix.py <compute_type> [model]
Reference is PROVISIONAL (float32 best transcript) until the user corrects it.
"""
import json, os, resource, subprocess, sys, time, hashlib

AUDIO = "/tmp/hm_audio16k.wav"
REF_PATH = "/tmp/asr_bench/reference_provisional.txt"
OUT_DIR = "/tmp/asr_bench"

def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def normalize_ar(t):
    import re
    t = re.sub(r"[\u064b-\u0652\u0670]", "", t)  # diacritics
    t = t.replace("\u0623", "\u0627").replace("\u0625", "\u0627").replace("\u0622", "\u0627")
    t = t.replace("\u0629", "\u0647").replace("\u0649", "\u064a")
    t = re.sub(r"[^\w\s]", " ", t, flags=re.UNICODE)
    return " ".join(t.split()).lower()

def main():
    ct = sys.argv[1]
    model = sys.argv[2] if len(sys.argv) > 2 else "small"
    from faster_whisper import WhisperModel
    t_load0 = time.time()
    m = WhisperModel(model, device="cpu", compute_type=ct, cpu_threads=1)
    load_s = time.time() - t_load0
    t0 = time.time()
    segs, info = m.transcribe(AUDIO, language="ar", beam_size=5,
                              word_timestamps=True, vad_filter=False)
    segments = []
    for s in segs:
        segments.append({
            "start": round(s.start, 2), "end": round(s.end, 2),
            "avg_logprob": round(s.avg_logprob, 3),
            "no_speech_prob": round(s.no_speech_prob, 3),
            "text": s.text.strip(),
            "words": [{"w": w.word, "t0": round(w.start, 2),
                       "t1": round(w.end, 2), "p": round(w.probability, 2)}
                      for w in (s.words or [])]})
    elapsed = time.time() - t0
    peak_kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss

    text = " ".join(s["text"] for s in segments)
    hyp = normalize_ar(text)
    ref = normalize_ar(open(REF_PATH).read()) if os.path.exists(REF_PATH) else None
    wer = cer = None
    if ref:
        import jiwer
        wer = round(jiwer.wer(ref, hyp), 4)
        cer = round(jiwer.cer(ref, hyp), 4)

    # English technical terminology accuracy: Latin tokens surviving in hyp
    import re as _re
    lat_tokens = sorted(set(t.lower() for t in _re.findall(r"[A-Za-z][A-Za-z0-9_+#]*", text)))
    rec = {
        "model": model, "compute_type": ct, "device": "cpu",
        "beam_size": 5, "language": "ar", "vad_filter": False,
        "word_timestamps": True,
        "model_sha256": sha256(m.model_path) if hasattr(m, "model_path") and os.path.exists(str(getattr(m, "model_path", ""))) else None,
        "architecture": "whisper-small (12L/768d enc-dec)",
        "elapsed_s": round(elapsed, 1), "load_s": round(load_s, 1),
        "rtf": round(elapsed / 50.67, 2),
        "peak_ram_mb": round(peak_kb / 1024, 1),
        "audio_s": 50.67,
        "language_probability": round(info.language_probability, 3),
        "wer_vs_provisional": wer, "cer_vs_provisional": cer,
        "latin_terms": lat_tokens,
        "segments": segments, "text": text,
    }
    os.makedirs(OUT_DIR, exist_ok=True)
    out = f"{OUT_DIR}/{os.path.basename(str(model)).replace('/', '_')}_{ct}.json"
    json.dump(rec, open(out, "w"), ensure_ascii=False, indent=1)
    print(json.dumps({k: rec[k] for k in ("model", "compute_type", "elapsed_s",
        "rtf", "peak_ram_mb", "wer_vs_provisional", "cer_vs_provisional",
        "latin_terms")}, ensure_ascii=False))

if __name__ == "__main__":
    main()
