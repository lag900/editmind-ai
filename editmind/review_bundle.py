"""Build an offline word/timing review page. Never marks model output reviewed."""
from __future__ import annotations
import argparse
import json
import shutil
import subprocess
from pathlib import Path
from .cache_identity import file_digest


def create_bundle(source, transcript, output):
    source, transcript, output = Path(source).resolve(), Path(transcript).resolve(), Path(output).resolve()
    if output.exists():
        raise ValueError('choose a new review folder; existing review must not be overwritten')
    tr = json.loads(transcript.read_text())
    if not tr.get('segments'):
        raise ValueError('transcript has no segments')
    for seg in tr['segments']:
        if not seg.get('words'):
            raise ValueError('word timings required; no invented word alignment')
    output.mkdir(parents=True)
    media = output / ('source' + source.suffix.lower())
    shutil.copyfile(source, media)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', '0.1', '-i', str(source),
                    '-frames:v', '1', str(output / 'poster.jpg')], check=True, timeout=30)
    data = {'source_sha256': file_digest(source), 'transcript': tr, 'media': media.name}
    encoded = json.dumps(data, ensure_ascii=False).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    template = Path(__file__).resolve().parent.parent / 'assets/templates/review/offline.html'
    (output / 'index.html').write_text(template.read_text().replace('__REVIEW_DATA__', encoded))
    return output / 'index.html'


def validate_review(review, source):
    """Reject stale/partial reviews before allowing the caption gate to open."""
    import math
    if review.get('source_sha256') != file_digest(source):
        raise ValueError('review belongs to different source bytes')
    evidence = review.get('review', {})
    if not evidence.get('full_source_listened') or not evidence.get('all_words_and_times_checked'):
        raise ValueError('full source listening and word/time review required')
    words = [w for seg in review.get('segments', []) for w in seg.get('words', [])]
    if not words:
        raise ValueError('empty review')
    probe = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                            '-of', 'json', str(source)], capture_output=True, text=True, check=True)
    duration = float(json.loads(probe.stdout)['format']['duration'])
    last = 0
    for word in words:
        start, end = word['start'], word['end']
        if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end <= duration + .05 and start >= last):
            raise ValueError('invalid or out-of-order word timing')
        if not word.get('word', '').strip() or word.get('reviewed') is not True:
            raise ValueError('every word and timing must be reviewed')
        last = start
    review['caption_reviewed'] = True
    return review


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source'); p.add_argument('transcript'); p.add_argument('output')
    p.add_argument('--import-review', action='store_true')
    a = p.parse_args()
    if a.import_review:
        dest = Path(a.output)
        if dest.exists(): raise ValueError('output already exists')
        review = validate_review(json.loads(Path(a.transcript).read_text()), a.source)
        dest.write_text(json.dumps(review, ensure_ascii=False, indent=2))
        print(dest)
    else:
        print(create_bundle(a.source, a.transcript, a.output))


if __name__ == '__main__': main()
