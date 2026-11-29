#!/usr/bin/env python3
"""Phase 5 first multi-track output: Creative Director plan -> real render.

Pipeline (everything measured, everything in the manifest):
  1. SmartCut X professional timeline (existing measured plan).
  2. Executor renders V1 concat + TransitionX GLSL transitions + A1
     crossfades; its report says which junctions ACTUALLY executed.
  3. Creative Director: semantic segmentation of the transcript,
     per-segment visual decision, SoundX entrance sounds for graphic
     events and transition sounds where TransitionX fired.
  4. Post-pass: V3 generated cards (original local graphics, verified
     fonts) + V5 TypeX captions + A3 sfx mixed under speech.
  5. Manifest: every track entry with source, licence, timing, and the
     executor's per-cut records as render proof.

Output: /tmp/cd_final.mp4 + /tmp/cd_manifest.json
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from editmind import creative_director as cd
from editmind import gfx, soundx
from editmind.captions import _chunk_words, to_ass_typex
from editmind.render_reliable import render_chunked
from editmind.executor import Executor
from editmind.media import probe
from editmind.timeline import Clip, Timeline
from editmind.cache_identity import render_identity, cache_valid, file_digest

VIDEO = os.environ.get("CD_VIDEO", "/tmp/hashmap_raw.mp4")
SC_PLAN = os.environ.get("CD_SC_PLAN", "/tmp/smartcut_professional.json")
_def_tr = ("/tmp/cd_transcript_corrected.json"
           if Path("/tmp/cd_transcript_corrected.json").exists()
           else "/tmp/cd_transcript.json")
TRANSCRIPT = os.environ.get("CD_TRANSCRIPT", _def_tr)
BASE = os.environ.get("CD_BASE", "/tmp/cd_base.mp4")
FINAL = os.environ.get("CD_FINAL", "/tmp/cd_final.mp4")
MANIFEST = os.environ.get("CD_MANIFEST", "/tmp/cd_manifest.json")
WORKDIR = os.environ.get("CD_WORKDIR", "/tmp/cd_work")
CARDS = Path(os.environ.get("CD_CARDS", "/tmp/cd_cards"))
RCACHE = os.environ.get("CD_RCACHE", "")


def speaker_side(video: str, t0: float, t1: float) -> str:
    """Measured composition: skin-tone centroid over sampled frames in the
    card window -> card goes to the OPPOSITE side (never cover the face).
    Generic YCbCr skin mask, no model, no download."""
    import numpy as np
    from PIL import Image
    xs = []
    for t in (t0 + 0.5, (t0 + t1) / 2, max(t0 + 0.5, t1 - 0.5)):
        p = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss",
                            f"{t:.2f}", "-i", video, "-frames:v", "1",
                            "-f", "image2pipe", "-vcodec", "png", "-"],
                           capture_output=True)
        if p.returncode != 0 or not p.stdout:
            continue
        im = np.asarray(Image.open(__import__("io").BytesIO(p.stdout))
                        .convert("YCbCr"), dtype=np.int16)
        cb, cr = im[..., 1], im[..., 2]
        mask = (cr >= 140) & (cr <= 175) & (cb >= 80) & (cb <= 125)
        if mask.mean() > 0.005:
            ys, xs_ = np.nonzero(mask)
            xs.append(float(xs_.mean()) / im.shape[1])
    if not xs:
        return "right"
    return "left" if sum(xs) / len(xs) > 0.5 else "right"


# Generic Arabic glosses for verified CS Latin terms (a language
# resource, not video-specific content). Graphic text is ONLY the
# verified Latin term + its short gloss; raw ASR never reaches a graphic.
TERM_GLOSS_AR = {
    "function": "دالة", "def": "تعريف دالة",
    "return": "القيمة الراجعة", "parameters": "المدخلات",
    "parameter": "مدخل", "class": "صنف", "loop": "حلقة تكرار",
    "variable": "متغير", "array": "مصفوفة", "list": "قائمة",
    "dict": "قاموس", "dictionary": "قاموس", "string": "نص",
    "integer": "عدد صحيح", "boolean": "قيمة منطقية",
    "lambda": "دالة مجهولة", "import": "استيراد", "module": "وحدة",
    "database": "قاعدة بيانات", "query": "استعلام",
    "api": "واجهة برمجية", "compile": "ترجمة",
}


AR_TO_LATIN = {
    "ريترن": "return", "الريترن": "return", "فونكشن": "function",
    "الفونكشن": "function", "ديف": "def", "براميتر": "parameters",
    "براميترز": "parameters", "البراميتر": "parameters",
    "كلاس": "class", "الكلاس": "class", "لوب": "loop",
    "اللوب": "loop", "فاريابل": "variable", "اري": "array",
    "ليست": "list", "الليست": "list", "ديكشنري": "dictionary",
    "سترينج": "string", "انتجر": "integer", "بوليان": "boolean",
    "لامبدا": "lambda", "امبورت": "import", "موديول": "module",
    "داتابيز": "database", "الداتابيز": "database",
    "كويري": "query", "كومبايل": "compile",
}


def art_director_visuals(dec, seg, out_prefix, side, size,
                        anchors=None, full_scene=False):
    """Phase 5B art direction: kinetic chips + flow diagrams instead of
    transcript cards. Returns ordered overlay states (pop/reveal states
    first, final hold state last), or [] when nothing confident can be
    shown. Text comes ONLY from verified Latin terms, detected numbers,
    or Arabic-script CS transliterations canonicalized through the
    glossary (the speaker said the English word; the small ASR spelled
    it in Arabic script), never raw ASR sentences."""
    out_prefix = str(out_prefix)
    if dec.kind == "stat_card":
        g = gfx.make_term_chip(dec.title, "", f"{out_prefix}_final.png",
                               size=size, side=side)
        g["key"] = ("chip", dec.title)
        return [g]
    effective = list(seg.latin_terms)
    for t in seg.terms:
        c = AR_TO_LATIN.get(t)
        if c and c not in effective:
            effective.append(c)
    if not effective:
        return []  # low semantic confidence: omit the graphic
    if "return" in [t.lower() for t in effective]:
        states = [gfx.make_flow_diagram(["inputs", "function", "output"],
                                        f"{out_prefix}_reveal.png",
                                        size=size, side=side,
                                        arrows_up_to=0),
                  gfx.make_flow_diagram(["inputs", "function", "output"],
                                        f"{out_prefix}_final.png",
                                        size=size, side=side)]
        for st in states:
            st["key"] = ("flow", "io")
        return states
    # Animated code assembly: when the segment carries 2+ spoken CS
    # terms with word anchors, the terms accumulate as code tokens, each
    # appearing when the voice names it (adopted rule: an element enters
    # <= 0.6 s after its word). Generic: tokens are the spoken terms,
    # whatever they are; only the colour is added.
    if anchors and dec.kind == "code_card" and len(effective) >= 2:
        toks, ats = [], []
        for t in effective:
            if t in anchors and (not toks or t != toks[-1]):
                toks.append(t)
                ats.append(anchors[t])
        if len(toks) >= 2:
            order = sorted(range(len(ats)), key=lambda i: ats[i])
            toks = [toks[i] for i in order]
            ats = [ats[i] for i in order]
            states = []
            for k in range(len(toks)):
                if full_scene:
                    g = gfx.make_code_editor_scene(
                        toks[:k + 1], f"{out_prefix}_scene{k}.png",
                        size=size, fresh=k)
                else:
                    g = gfx.make_code_tokens(toks[:k + 1],
                                             f"{out_prefix}_code{k}.png",
                                             size=size, side=side, fresh=k)
                g["at"] = round(ats[k] + 0.15, 3)  # slight perceptual lag
                states.append(g)
            for st in states:
                # scene and card variants must never extend into each other
                st["key"] = (("codescene" if full_scene else "code"),
                             tuple(toks))
            return states
    term = effective[0]
    gloss = TERM_GLOSS_AR.get(term.lower(), "")
    if full_scene:
        states = [gfx.make_term_scene(term, gloss,
                                      f"{out_prefix}_scene{s}.png",
                                      size=size, scale=s)
                  for s in (0.90, 0.96)]
        states.append(gfx.make_term_scene(term, gloss,
                                          f"{out_prefix}_scenefinal.png",
                                          size=size))
    else:
        states = [gfx.make_term_chip(term, gloss,
                                     f"{out_prefix}_pop{s}.png",
                                     size=size, side=side, scale=s)
                  for s in (0.82, 0.94)]
        states.append(gfx.make_term_chip(term, gloss,
                                         f"{out_prefix}_final.png",
                                         size=size, side=side))
    for st in states:
        st["key"] = ("scene" if full_scene else "chip", term)
    return states


def main():
    sc = json.load(open(SC_PLAN))
    clips = [Clip.from_dict(c) for c in sc["clips"]]
    timeline = Timeline(source_path=VIDEO, clips=clips)
    info = probe(VIDEO)

    # --- 1+2: V1 + TransitionX + A1 --------------------------------------
    rcache = RCACHE or f"{BASE}.report.json"
    identity = render_identity(VIDEO, sc["clips"], {
        "transition_duration": .6,
        "soft_dissolves": os.environ.get("CD_SOFT_DISSOLVES", "0"),
        "audio": os.environ.get("CD_ENHANCE_AUDIO", "0"),
        "reframe": os.environ.get("CD_REFRAME", "0"),
        "audio_version": 1,
    })
    try:
        cached = json.loads(Path(rcache).read_text())
    except (OSError, ValueError):
        cached = {}
    if cache_valid(cached, identity, BASE):
        res, exec_report = cached["res"], cached["report"]
    else:
        ex = Executor(transition_duration=0.6)
        res = ex.render_with_transitions(timeline, BASE, WORKDIR)
        exec_report = ex.report()
        json.dump({"res": res, "report": exec_report,
                   "transition_duration": ex.transition_duration if hasattr(ex, "transition_duration") else 0.6}, open(rcache, "w"))
    applied = exec_report["applied"]

    enhance_log = {}
    # The enhance steps mutate BASE in place; a re-run must not apply them
    # twice. Marker records the sha1 of the fully-enhanced base; a rebuilt
    # base has different content and gets enhanced fresh.
    import hashlib as _hl
    _enh_marker = Path(BASE + ".enhanced.json")
    _enh_done = {}
    if _enh_marker.exists():
        try:
            _enh_done = json.loads(_enh_marker.read_text())
        except Exception:
            _enh_done = {}
    _already_enhanced = (_enh_done.get("post_sha")
                         == _hl.sha1(Path(BASE).read_bytes()).hexdigest())
    if _already_enhanced:
        enhance_log = _enh_done.get("enhancements", {})
    if os.environ.get("CD_ENHANCE_AUDIO") == "1" and not _already_enhanced:
        from editmind import av_enhance
        tmp = BASE + ".enh.mp4"
        enhance_log["audio"] = av_enhance.apply_audio_enhance(BASE, tmp)
        os.replace(tmp, BASE)
    if os.environ.get("CD_REFRAME") == "1" and not _already_enhanced:
        from editmind import av_enhance
        cache = Path(BASE + ".track.json")
        base_sha_now = _hl.sha1(Path(BASE).read_bytes()).hexdigest()
        if cache.exists():
            track = json.loads(cache.read_text())
            if track.get("base_sha") != base_sha_now:
                track = av_enhance.main_subject_track(BASE)
                track["base_sha"] = base_sha_now
                cache.write_text(json.dumps(track))
        else:
            track = av_enhance.main_subject_track(BASE)
            track["base_sha"] = base_sha_now
            cache.write_text(json.dumps(track))
        if track.get("ok"):
            filt, rf_stats = av_enhance.reframe_filter(track)
            Path(BASE + ".reframe.txt").write_text(filt)
            tmp = BASE + ".rf.mp4"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error",
                            "-i", BASE, "-vf", filt,
                            "-c:v", "libx264", "-crf", "18",
                            "-preset", "medium", "-c:a", "copy", tmp],
                           check=True)
            os.replace(tmp, BASE)
            enhance_log["reframe"] = rf_stats
        else:
            enhance_log["reframe"] = {"skipped": track.get("reason")}
    if (os.environ.get("CD_ENHANCE_AUDIO") == "1"
            or os.environ.get("CD_REFRAME") == "1") and not _already_enhanced:
        _enh_marker.write_text(json.dumps({
            "post_sha": _hl.sha1(Path(BASE).read_bytes()).hexdigest(),
            "enhancements": enhance_log}))
    # BASE can be enhanced in place above. Save its final byte identity,
    # while retaining the source+timeline+recipe identity independently.
    cache_record = json.loads(Path(rcache).read_text())
    cache_record.update(identity=identity, media_sha256=file_digest(BASE))
    Path(rcache).write_text(json.dumps(cache_record))
    lighting_filt = os.environ.get("CD_PREFILTER", "").strip()
    junctions = {}  # clip index -> transition midpoint output t
    jtypes = {}     # clip index -> transition type ("dissolve" = no whoosh)
    jdurs = {}      # clip index -> transition duration
    for r in applied:
        i = int(r["label"].split("->")[0].replace("cut", "").strip())
        junctions[i] = r["evidence"].get("transition_midpoint_output_t")
        jtypes[i] = r["evidence"].get("type")
        jdurs[i] = r["evidence"].get("duration", 0.6)

    # --- 3: Creative Director plan ---------------------------------------
    tr = json.load(open(TRANSCRIPT))
    all_words = sorted((w for sg in tr["segments"] for w in sg.get("words", [])),
                       key=lambda w: w["start"])
    segments = cd.segment_semantically(tr["segments"])
    decisions = cd.plan_visuals(segments)
    transitioned = set(junctions)
    mapping = cd.source_to_output_map(sc["clips"], transitioned, 0.6,
                                      durations=jdurs)
    dur = res["duration"]

    index = soundx.load_index()
    LIB = Path(__file__).resolve().parent.parent / "assets/library"
    def _abs(sp):
        return sp if Path(sp).is_absolute() else str(LIB / sp)
    recent = soundx.recent_ids()
    # A2 music bed (Phase 7): one calm CC0 bed per render, sidechain-ducked
    # under speech. Beds are 17-168s; prefer one that covers the full cut.
    # Music bed is OFF by default (his call, Telegram 31635771);
    # opt in per render with CD_MUSIC_BED=1. Ducking logic stays.
    bed = None
    if os.environ.get("CD_MUSIC_BED") == "1":
        bed = soundx.select_sound(index, sound_type="musical",
                                  feeling="calm", min_duration=dur,
                                  recent_ids=recent)
        if bed is None:
            bed = soundx.select_sound(index, sound_type="musical",
                                      feeling="calm", recent_ids=recent)
    if bed:
        bed = dict(bed)
        bed["path"] = _abs(bed["path"])
        recent.add(bed["asset_id"])
    cards, sfx = [], []
    # Text-behind-subject segments (env CD_TEXT_BEHIND_SEGMENTS="1,4"):
    # these explanation segments keep the PERSON on screen instead of the
    # opaque full scene; the term emerges from behind him in a post-pass.
    tbs_plan = []
    _tbs_env = os.environ.get("CD_TEXT_BEHIND_SEGMENTS", "")
    tbs_auto = _tbs_env.strip().lower() == "auto"
    tbs_segs = set() if tbs_auto else {
        int(x) for x in _tbs_env.replace(";", ",").split(",") if x.strip()}
    prev_scene_end = -1e9
    last_visual_key = None

    def _tbs_make_plan(si, term, gloss, at, o0, o1):
        """Matte + plan entry for one text-behind-subject window. Returns
        the plan dict, or None when the matte is not usable (the caller
        then falls back to the normal visual)."""
        w0 = max(0.0, o0 - 0.6)
        w1 = min(res["duration"], o1 + 1.5)
        mdir = Path(os.environ.get(
            "CD_TBS_MATTE_DIR",
            f"/tmp/tbs_cache/{Path(BASE).stem}_seg{si}_{w0:.1f}_{w1:.1f}"))
        scripts = Path(__file__).parent
        if not (mdir / "stats.json").exists():
            rc = subprocess.run(
                [sys.executable, str(scripts / "text_behind_matte.py"),
                 BASE, f"{w0:.2f}", f"{w1:.2f}", str(mdir), "15"],
                check=False).returncode
            if rc != 0:
                return None
        raw = json.loads((mdir / "stats.json").read_text())
        if "window" in raw:
            w0 = max(w0, raw["window"][0])
            w1 = min(w1, raw["window"][1])
        if not (mdir / "stats_refined.json").exists():
            subprocess.run([sys.executable,
                            str(scripts / "text_behind_refine.py"),
                            str(mdir)], check=True)
        return {"segment": si, "term": term, "gloss": gloss,
                "matte_dir": str(mdir), "matte_fps": 15,
                "t0": round(w0, 3), "t1": round(w1, 3),
                "emerge_start": round(max(o0, at - 0.10), 3),
                "emerge_end": round(max(o0, at - 0.10) + 0.9, 3),
                "hold_until": round(min(w1 - 0.2, o1 + 1.0), 3)}

    AR_STOP = {"أنا", "انت", "أنت", "ده", "دي", "فى", "في", "من", "على",
               "انه", "إنه", "عشان", "بس", "لما", "كان", "يعني", "هو",
               "هي", "اللي", "مش", "لازم", "كل", "عن", "الي", "فيه",
               "بعد", "قبل", "كده", "طيب", "اوي", "جدا", "برضه", "الله",
               "بقى", "كمان", "علشان", "دلوقتي", "هنا", "هناك", "معايا",
               "تبع", "بتاع", "بتاعت", "حاجة", "حاجه", "تقريبا"}

    def _tbs_arabic_anchor(seg):
        """Salient Arabic content word of a segment (most frequent,
        longest wins ties) with its first-occurrence output time."""
        from collections import Counter
        cnt, first_t = Counter(), {}
        for w in all_words:
            if not (seg.start - 0.3 <= w["start"] <= seg.end + 0.3):
                continue
            bare = w["word"].strip(".,!?:;()[]{}\"'")
            if (len(bare) < 4 or bare in AR_STOP
                    or not any("\u0600" <= c <= "\u06ff" for c in bare)):
                continue
            cnt[bare] += 1
            first_t.setdefault(bare, w["start"])
        if not cnt:
            return None, None
        best = max(cnt, key=lambda b: (cnt[b], len(b)))
        return best, cd.map_time(first_t[best], mapping)
    for si, (seg, dec) in enumerate(zip(segments, decisions)):
        pieces = _map_interval(seg.start, seg.end, mapping)
        o0 = pieces[0][0] if pieces else None
        o1 = pieces[-1][1] if pieces else None
        entry = {"segment": si, "source_span": [round(seg.start, 2),
                 round(seg.end, 2)], "output_span": [o0 and round(o0, 2),
                 o1 and round(o1, 2)], "text": seg.text,
                 "latin_terms": seg.latin_terms,
                 "boundary_scores": seg.boundary_scores,
                 "visual": dec.kind, "reason": dec.reason,
                 "camera": dec.camera}
        if (tbs_auto and not tbs_plan and dec.kind == "speaker"
                and o0 is not None and o1 is not None
                and o1 - o0 >= 3.5):
            word, at = _tbs_arabic_anchor(seg)
            if word is not None and at is not None:
                tb = _tbs_make_plan(si, word, "", at, o0, o1)
                if tb is not None:
                    tbs_plan.append(tb)
                    entry["art"] = f"text-behind-subject (arabic): {word}"
        if dec.kind != "speaker" and o0 is not None and o1 is not None:
            start = o0 + 0.25
            end = min(o1 - 0.15, start + 8.0)
            if end - start >= 1.8:
                side = speaker_side(BASE, start, end)
                anchors = {}
                eff = list(seg.latin_terms)
                for t in seg.terms:
                    c = AR_TO_LATIN.get(t)
                    if c and c not in eff:
                        eff.append(c)
                for w in all_words:
                    if not (seg.start - 0.3 <= w["start"] <= seg.end + 0.3):
                        continue
                    bare = w["word"].strip(".,!?:;()[]{}\"'").lower()
                    for t in eff:
                        if t.lower() == bare and t not in anchors:
                            ot = cd.map_time(w["start"], mapping)
                            if ot is not None:
                                anchors[t] = ot
                if (si in tbs_segs or (tbs_auto and not tbs_plan
                        and dec.kind in ("term_card", "code_card")
                        and o1 - o0 >= 3.0)) and anchors:
                    import keyword as _kw
                    cand = [t for t in eff if t in anchors
                            and t.lower() in TERM_GLOSS_AR]
                    term = next((t for t in cand
                                 if t.lower() in _kw.kwlist),
                                cand[0] if cand else None)
                    if term is not None:
                        tb = _tbs_make_plan(si, term,
                                            TERM_GLOSS_AR[term.lower()],
                                            anchors[term], o0, o1)
                        if tb is not None:
                            tbs_plan.append(tb)
                            entry["art"] = f"text-behind-subject: {term}"
                            prev_scene_end = o1  # the person held this span
                            seg_out = entry.pop("output_span")
                            entry["output_span"] = seg_out
                            continue
                # Phase 7 composition switch: explanation segments become
                # FULL-SCREEN scenes (person -> animation scene -> person);
                # short spans keep the overlaid chip/card. A scene holds
                # at most 6s (long static holds die), and the speaker must
                # get >= 2.5s back on screen between two scenes.
                full_scene = (dec.kind in ("term_card", "code_card")
                              and end - start >= 3.0
                              and start - prev_scene_end >= 2.5)
                if full_scene:
                    end = min(end, start + 6.0)
                states = art_director_visuals(
                    dec, seg, CARDS / f"card_{si}", side,
                    (info.width, info.height), anchors=anchors,
                    full_scene=full_scene)
                if states and states[-1].get("key") == last_visual_key:
                    # same graphic as the one already on screen: keep it up
                    # through this segment instead of dropping to a gap
                    if cards:
                        cards[-1]["end"] = round(end, 3)
                    if full_scene:
                        prev_scene_end = end
                    entry["art"] = "extended: same graphic as previous"
                    seg_out = entry.pop("output_span")
                    entry["output_span"] = seg_out
                    continue
                if states:
                    last_visual_key = states[-1].get("key")
                if not states:
                    entry["art"] = "omitted: no confident visual"
                    seg_out = entry.pop("output_span")
                    entry["output_span"] = seg_out
                    continue
                # every state -> rawvideo .mov (memcpy per looped frame
                # instead of a PNG decode); pop/reveal states switch hard
                # every 0.14s, the final state holds with normal fades
                n_pop = len(states) - 1
                for st_i, st_g in enumerate(states):
                    png = Path(st_g["path"])
                    raw = png.with_suffix(".mov")
                    subprocess.run(["ffmpeg", "-y", "-loglevel", "error",
                                    "-i", str(png), "-c:v", "rawvideo",
                                    "-pix_fmt", "rgba", str(raw)],
                                   check=True)
                    st_g["path"] = str(raw)
                    if st_i < n_pop:
                        if "at" in st_g:
                            st0 = max(start, min(st_g["at"], end - 0.3))
                            nxt_g = states[st_i + 1]
                            nxt = (max(start, min(nxt_g["at"], end - 0.3))
                                   if "at" in nxt_g
                                   else start + (st_i + 1) * 0.14)
                            st1 = max(st0 + 0.12, min(nxt, end))
                        else:
                            st0 = start + st_i * 0.14
                            st1 = st0 + 0.14
                        appear = st0
                        cards.append({"segment": si, **st_g,
                                      "start": round(st0, 3),
                                      "end": round(st1, 3),
                                      "title": dec.title,
                                      "reason": dec.reason,
                                      "fade_in": 0.02, "fade_out": 0.02})
                    else:
                        fin0 = (max(start, min(st_g["at"], end - 0.3))
                                if "at" in st_g else start + n_pop * 0.14)
                        appear = fin0
                        card_entry = {"segment": si, **st_g,
                                      "start": round(fin0, 3),
                                      "end": round(end, 3),
                                      "title": dec.title,
                                      "reason": dec.reason}
                        if n_pop > 0 and st_g.get("kind") == "code_assembly":
                            # assembly states switch hard (tokens pop in);
                            # chips keep their soft settle fade into 1.0x
                            card_entry["fade_in"] = 0.02
                        cards.append(card_entry)
                    # token tick lands 0.1s before the token's actual
                    # on-screen appearance (2-4 frames early rule), not
                    # before the speech anchor when clamping moved the window
                    if st_i > 0 and "at" in st_g:
                        tick = soundx.select_sound(
                            index, sound_type="click", feeling="calm",
                            max_duration=0.6, recent_ids=recent)
                        if tick:
                            recent.add(tick["asset_id"])
                            sfx.append({
                                "event": f"card_{si}_token_{st_i}",
                                "sound": "click",
                                "at": round(max(0.0, appear - 0.1), 3),
                                "asset_id": tick["asset_id"],
                                "path": _abs(tick["path"]),
                                "licence": tick.get("licence")})
                # hold micro-life (adopted rule: a hold needs subtle
                # motion, never a frozen frame): long scene holds breathe
                # into a 1.03x zoom, crossfaded 0.6s. The zoom state
                # stacks AFTER the opaque base in the overlay chain, so
                # its fade-in blends over the base, never the footage.
                if full_scene and cards and cards[-1]["segment"] == si:
                    fin_card = cards[-1]
                    hold = fin_card["end"] - fin_card["start"]
                    if hold > 4.0 and "scene" in fin_card.get("kind", ""):
                        hold_end = fin_card["end"]
                        mid = fin_card["start"] + hold * 0.55
                        zpath = gfx.zoom_variant(
                            str(Path(fin_card["path"]).with_suffix(".png")),
                            str(CARDS / f"card_{si}_zoom.png"))
                        zraw = str(Path(zpath).with_suffix(".mov"))
                        subprocess.run(
                            ["ffmpeg", "-y", "-loglevel", "error",
                             "-i", zpath, "-c:v", "rawvideo",
                             "-pix_fmt", "rgba", zraw], check=True)
                        fin_card["end"] = round(mid, 3)
                        cards.append({"segment": si, "path": zraw,
                                      "kind": fin_card["kind"] + "_zoom",
                                      "start": round(mid - 0.6, 3),
                                      "end": hold_end,
                                      "title": dec.title,
                                      "reason": dec.reason,
                                      "fade_in": 0.6})
                snd = soundx.select_sound(
                    index, sound_type=dec.sound, feeling="calm",
                    max_duration=1.6, recent_ids=recent)
                if snd is None:
                    snd = soundx.select_sound(index, sound_type=dec.sound,
                                              max_duration=2.0,
                                              recent_ids=recent)
                if snd:
                    recent.add(snd["asset_id"])
                    sfx.append({"event": f"card_{si}_entrance",
                                "sound": dec.sound,
                                "at": round(max(0.0, start - 0.1), 3),
                                "asset_id": snd["asset_id"],
                                "path": _abs(snd["path"]),
                                "licence": snd.get("licence")})
                entry["card"] = cards[-1]["path"]
                entry["art"] = [s["kind"] for s in states]
                if full_scene:
                    prev_scene_end = end
        seg_out = entry.pop("output_span")
        entry["output_span"] = seg_out

    # camera punch-in: the first speaker segment the director flagged for
    # emphasis (streak >= 2), 12% zoom ramped over 1.5s + an impact hit
    punch = None
    for si, (seg, dec) in enumerate(zip(segments, decisions)):
        if dec.kind != "speaker" or dec.camera != "punch_in":
            continue
        pieces = _map_interval(seg.start, seg.end, mapping)
        if not pieces:
            continue
        p0, p1 = pieces[0][0], pieces[-1][1]
        if p1 - p0 >= 2.5:
            punch = {"segment": si, "start": round(p0, 3),
                     "end": round(p1, 3), "zoom": 1.12,
                     "reason": "director emphasis (speaker streak)"}
            break
    if punch is None:  # fallback: the longest confident speaker segment
        best = None
        for si, (seg, dec) in enumerate(zip(segments, decisions)):
            if dec.kind != "speaker":
                continue
            pieces = _map_interval(seg.start, seg.end, mapping)
            if not pieces:
                continue
            p0, p1 = pieces[0][0], pieces[-1][1]
            if p1 - p0 >= 3.0 and (best is None
                                   or p1 - p0 > best[1] - best[0]):
                best = (p0, p1, si)
        if best:
            punch = {"segment": best[2], "start": round(best[0], 3),
                     "end": round(best[1], 3), "zoom": 1.12,
                     "reason": "longest speaker segment (fallback)"}
    if punch:
        snd = soundx.select_sound(index, sound_type="impact",
                                  feeling="calm", max_duration=1.5,
                                  recent_ids=recent)
        if snd:
            recent.add(snd["asset_id"])
            sfx.append({"event": f"punch_in_seg_{punch['segment']}",
                        "sound": "impact",
                        "at": round(max(0.0, punch["start"] - 0.03), 3),
                        "asset_id": snd["asset_id"],
                        "path": _abs(snd["path"]),
                        "licence": snd.get("licence")})

    for i, mid in junctions.items():
        if jtypes.get(i) == "dissolve":
            continue  # a 0.25s softening dissolve gets no whoosh
        snd = soundx.select_sound(index, sound_type="whoosh",
                                  max_duration=1.2, recent_ids=recent)
        if snd:
            recent.add(snd["asset_id"])
            sfx.append({"event": f"transition_cut_{i}", "sound": "whoosh",
                        "at": round(max(0.0, mid - 0.15), 3),
                        "asset_id": snd["asset_id"],
                        "path": _abs(snd["path"]),
                        "licence": snd.get("licence")})

    if os.environ.get("CD_RESTRAINED") == "1":
        # No uncertain automatic callouts over faces or decorative hits.
        cards, sfx, tbs_plan, punch = [], [], [], None

    # --- V5 captions (TypeX positioned PNG overlays, raqm-shaped) -------
    words = []
    for s in tr["segments"]:
        for w in s.get("words", []):
            pieces = _map_interval(w["start"], w["end"], mapping)
            if not pieces:
                continue
            # A word straddling a SmartCut boundary maps to TWO pieces;
            # emitting both prints the word twice at adjacent positions
            # (garbled overlap). Keep it once, anchored at its start.
            ws = pieces[0][0]
            we = pieces[0][1] if len(pieces) == 1 else pieces[0][0] + max(
                0.08, (w["end"] - w["start"]) * 0.5)
            words.append({"start": ws, "end": we, "word": w["word"]})
    # Text accuracy is not established by model agreement. Keep an explicit
    # draft opt-in for developers, never silently burn guessed words in.
    captions_allowed = tr.get("caption_reviewed") is True or os.environ.get("CD_UNVERIFIED_CAPTION_DRAFT") == "1"
    cues = _chunk_words(sorted(words, key=lambda x: x["start"])) if captions_allowed else []
    from editmind.captions import to_png_overlays_typex
    cap_dir = Path("/tmp/cd_caption_pngs")
    cap_overlays, cue_map = to_png_overlays_typex(
        cues, (info.width, info.height), cap_dir, category="educational")
    Path("/tmp/cd_captions.pngmap.json").write_text(
        json.dumps(cue_map, ensure_ascii=False, indent=1))
    # small PNGs stay PNG (cheap decode); only full-frame cards need .mov
    cards.extend(cap_overlays)
    ass_path = Path("/tmp/cd_captions.ass")  # legacy, unused on PNG route

    # --- 4: post-pass render ---------------------------------------------
    def _build_cmd(cards_sel, start, end, out):
        """Post-pass command for window [start, end): only cards that
        overlap the window become looped inputs (a 270-PNG caption set
        would otherwise decode in every chunk), all times rebased to
        chunk-local, output bounded by -t (looped inputs are infinite)."""
        off = start
        inputs = [BASE]
        fc = []
        if lighting_filt:
            fc.append(f"[0:v]{lighting_filt}[vpre]")
        else:
            fc.append("[0:v]null[vpre]")
        chain = "[vpre]"
        if punch:
            p0 = max(0.0, punch["start"] - off)
            p1 = max(0.0, punch["end"] - off)
            z = (f"1+0.12*between(t,{p0},{p1})*min((t-{p0})/1.5,1)")
            fc.append(f"[vpre]crop=w='iw/({z})':h='ih/({z})':"
                      f"x='(iw-ow)/2':y='(ih-oh)/2',"
                      f"scale={info.width}:{info.height}[vbase]")
            chain = "[vbase]"
        loop_inputs = set()
        for ci, card in enumerate(cards_sel):
            inputs.append(card["path"])
            loop_inputs.add(len(inputs) - 1)
            idx = ci + 1
            st = max(0.0, card["start"] - off)
            en = max(0.0, card["end"] - off)
            fi = card.get("fade_in", 0.35)
            fo = card.get("fade_out", 0.3)
            ox, oy = card.get("x", 0), card.get("y", 0)
            # No alpha fades on short caption windows: the looped PNG
            # stream starts at pts 0 while the seeked main starts ~1
            # frame later, so a fade that starts AT the window start
            # renders alpha 0 on the first window frames and the word
            # blacks out for 1-2 frames at every dim->pop->act handoff
            # (measured on الآخر, cue 12). Caption pops are snappy by
            # design; the enable gate alone cuts them in cleanly.
            if fi > 0 or fo > 0:
                fc.append(f"[{idx}:v]format=rgba,fps={info.fps or 30},"
                          f"fade=t=in:st={st}:d={fi}:alpha=1,"
                          f"fade=t=out:st={max(st, en - fo)}:d={fo}:alpha=1,"
                          f"setpts=PTS-STARTPTS[c{ci}]")
            else:
                fc.append(f"[{idx}:v]format=rgba,fps={info.fps or 30},"
                          f"setpts=PTS-STARTPTS[c{ci}]")
            fc.append(f"{chain}[c{ci}]overlay={ox}:{oy}:"
                      f"enable='between(t,{st},{en})'[v{ci}]")
            chain = f"[v{ci}]"
        fc.append(f"{chain}null[vout]")
        sfx_inputs = []
        for se in sfx:
            inputs.append(se["path"])
            sfx_inputs.append((len(inputs) - 1, se["at"]))
        if bed is not None:
            inputs.append(bed["path"])
            bidx = len(inputs) - 1
            fc.append(f"[{bidx}:a]atrim=0:{end - start:.3f},"
                      "asetpts=PTS-STARTPTS,volume=0.14[bed]")
            fc.append("[0:a]asplit=2[voice][vkey]")
            fc.append("[bed][vkey]sidechaincompress=threshold=0.03:"
                      "ratio=6:attack=15:release=350[bedd]")
            mix_in = ["[voice]", "[bedd]"]
        else:
            mix_in = ["[0:a]"]
        for si_, (idx, at) in enumerate(sfx_inputs):
            ms = int(round(max(0.0, at - off) * 1000))
            fc.append(f"[{idx}:a]volume=0.30,adelay={ms}|{ms}[s{si_}]")
            mix_in.append(f"[s{si_}]")
        if len(mix_in) > 1:
            fc.append("".join(mix_in) +
                      f"amix=inputs={len(mix_in)}:duration=first:normalize=0"
                      f"[aout]")
            amap = "[aout]"
        else:
            amap = "0:a"
        in_args = ["-ss", f"{start:.3f}", "-i", BASE]
        for ii, ip in enumerate(inputs[1:], start=1):
            if bed is not None and ip == bed["path"]:
                # continuous across chunks: loop + seek to the chunk offset
                in_args += ["-stream_loop", "-1", "-ss", f"{start:.3f}"]
            elif ii in loop_inputs:
                in_args += ["-stream_loop", "-1"]
            in_args += ["-i", ip]
        return (["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
                + in_args
                + ["-filter_complex", ";".join(fc), "-map", "[vout]",
                   "-map", amap, "-c:v", "libx264", "-crf", "20",
                   "-preset", "ultrafast", "-c:a", "aac", "-b:a", "160k",
                   "-t", f"{end - start:.3f}", out])

    json.dump(_build_cmd(cards, 0.0, res["duration"], FINAL),
              open("/tmp/cd_cmd.json", "w"))
    # Chunk-cache invalidation: render_chunked reuses any chunk file that
    # still validates, regardless of WHAT it contains (measured bug: a
    # stale chunk shipped an old card after the plan changed). Key the
    # cache on everything that reaches the filter graph.
    import hashlib
    base_sha = (hashlib.sha1(Path(BASE).read_bytes()).hexdigest()
                if Path(BASE).exists() else "missing")
    sig = hashlib.sha1(json.dumps(
        {"cards": cards, "sfx": sfx, "punch": punch,
         "prefilter": lighting_filt, "dur": res["duration"],
         "base": BASE, "base_sha": base_sha}, sort_keys=True,
        default=str).encode()).hexdigest()
    chunks_dir = Path(WORKDIR) / "chunks"
    chunks_dir.mkdir(parents=True, exist_ok=True)
    sig_path = chunks_dir / "cmd.sha"
    if sig_path.exists() and sig_path.read_text() != sig:
        for stale in chunks_dir.glob("chunk_*.mp4"):
            stale.unlink()
        print("chunk cache invalidated (filter graph changed)")
    sig_path.write_text(sig)
    # Chunked, validated render (Phase 5B section 10): the graph has
    # infinite -stream_loop inputs, so an unbounded output never
    # terminates; and a sandbox kill mid-write must never pass as final.
    if os.environ.get("CD_REUSE_FINAL") == "1" and Path(FINAL).exists():
        # rescue path: a prior run died after the validated render (e.g.
        # OOM in the composite); keep the good video, redo the rest.
        print("reusing existing FINAL render:", FINAL)
    else:
        report = render_chunked(
            lambda s_, e_, out_: _build_cmd(
                [c for c in cards if c["end"] > s_ and c["start"] < e_],
                s_, e_, out_),
            FINAL, res["duration"], info.fps or 30.0, WORKDIR + "/chunks")
        if not report.ok:
            print("render failed integrity validation")
            sys.exit(1)

    # --- 4.4: text-behind-subject post-pass (person cutout over footage,
    # term emerging from behind him); runs before the loudness gate so the
    # master measures the true final. A failed composite is flagged in the
    # manifest, never silently shipped.
    for tb in tbs_plan:
        snd = soundx.select_sound(index, sound_type="whoosh",
                                  feeling="calm", max_duration=1.6,
                                  recent_ids=recent)
        tout = FINAL + ".tbs.mp4"
        rc = subprocess.run(
            [sys.executable,
             str(Path(__file__).parent / "text_behind_composite.py"),
             FINAL, tb["matte_dir"], str(tb["matte_fps"]),
             f"{tb['t0']:.2f}", f"{tb['t1']:.2f}",
             "--term", tb["term"], "--gloss", tb["gloss"],
             "--emerge-start", f"{tb['emerge_start']:.3f}",
             "--emerge-end", f"{tb['emerge_end']:.3f}",
             "--hold-until", f"{tb['hold_until']:.3f}",
             "--out", tout]
            + (["--sfx", _abs(snd["path"])] if snd else []),
            check=False).returncode
        if rc == 0:
            os.replace(tout, FINAL)
            if snd:
                recent.add(snd["asset_id"])
                tb["sfx_asset"] = snd["asset_id"]
                tb["sfx_licence"] = snd.get("licence")
        else:
            tb["failed"] = True

    # --- 4.5: loudness master gate (-14 LUFS / <=-1 dBTP, adopted rule) --
    def _loudnorm_measure(p):
        r = subprocess.run(
            ["ffmpeg", "-i", p, "-af",
             "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json",
             "-f", "null", "-"], capture_output=True, text=True)
        return json.JSONDecoder().raw_decode(r.stderr[r.stderr.rfind("{"):])[0]
    m_pre = _loudnorm_measure(FINAL)
    mstr = FINAL + ".mastered.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", FINAL,
         "-af", (f"loudnorm=I=-14:TP=-1.5:LRA=11:"
                 f"measured_I={m_pre['input_i']}:"
                 f"measured_TP={m_pre['input_tp']}:"
                 f"measured_LRA={m_pre['input_lra']}:"
                 f"measured_thresh={m_pre['input_thresh']}:"
                 f"offset={m_pre['target_offset']}:linear=true"),
         "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", mstr],
        check=True)
    os.replace(mstr, FINAL)
    m_post = _loudnorm_measure(FINAL)
    fin = probe(FINAL)

    # --- 5: manifest ------------------------------------------------------
    manifest = {
        "video": VIDEO, "output": FINAL,
        "duration": fin.duration, "resolution": [fin.width, fin.height],
        "tracks": {
            "V1": {"content": "original footage, SmartCut X professional",
                   "clips": len(clips), "rendered": True},
            "V3": {"content": "generated graphic cards (original local "
                              "graphics, verified fonts)",
                   "cards": cards, "rendered": bool(cards)},
            "V5": {"content": "TypeX positioned captions",
                   "ass": str(ass_path), "cues": len(cues), "rendered": bool(cues),
                   "text_reviewed": tr.get("caption_reviewed") is True,
                   "reason": "reviewed or explicit draft opt-in" if captions_allowed else "unverified text withheld"},
            "A1": {"content": "original speech + per-cut crossfades",
                   "rendered": True},
            "A3": {"content": "SoundX events tied to visual events",
                   "events": sfx, "rendered": bool(sfx)},
            "A2": {"content": "music bed, sidechain-ducked under speech",
                   "rendered": bed is not None,
                   "asset_id": bed and bed["asset_id"],
                   "licence": bed and bed.get("licence"),
                   "ducking": "sidechaincompress ratio 6, keyed by voice"},
            "V7": {"content": "text-behind-subject (BGMv2 matte cutout, "
                              "term emerges from behind the speaker)",
                   "plan": tbs_plan,
                   "rendered": bool(tbs_plan)
                   and all(not t.get("failed") for t in tbs_plan)},
            "A4": {"content": "loudness master gate",
                   "target": "-14 LUFS integrated, <=-1 dBTP",
                   "before": {"i": m_pre["input_i"], "tp": m_pre["input_tp"]},
                   "after": {"i": m_post["input_i"], "tp": m_post["input_tp"]},
                   "rendered": True},
        },
        "semantic_segments": [
            {"segment": si, "source_span": [round(s.start, 2), round(s.end, 2)],
             "text": s.text, "latin_terms": s.latin_terms,
             "boundary_scores": s.boundary_scores,
             "visual": d.kind, "reason": d.reason, "camera": d.camera}
            for si, (s, d) in enumerate(zip(segments, decisions))],
        "transitions": {"executor": res, "report": exec_report},
        "camera": {"punch_in": punch},
        "smartcut": {"profile": sc["profile"],
                     "removed_seconds": sc["removed_seconds"],
                     "pacing_gate": sc["pacing_gate"]},
        "base_render": {"file": BASE, "drift": res["drift"]},
        "enhancements": enhance_log,
    }
    json.dump(manifest, open(MANIFEST, "w"), ensure_ascii=False, indent=1)
    print("OK", FINAL, f"{fin.duration:.1f}s",
          f"cards={len(cards)} sfx={len(sfx)} transitions={res['transitions_executed']}")


def _map_interval(s, e, mapping):
    out = []
    for s0, s1, o0 in mapping:
        a, b = max(s, s0), min(e, s1)
        if a < b:
            out.append((o0 + a - s0, o0 + b - s0))
    return out


if __name__ == "__main__":
    main()
