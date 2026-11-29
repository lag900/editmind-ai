#!/usr/bin/env python3
"""Build a silent, labeled visual sampler from already-rendered local tools.

Manifest: a JSON list of {path, label, start?, seconds?}. No source is uploaded.
Labels describe tools, never inferred speech. Audio is deliberately omitted.
"""
import argparse
import json
import math
from pathlib import Path
import subprocess
import tempfile


def validate(entries):
    if not isinstance(entries, list) or not 1 <= len(entries) <= 12:
        raise ValueError('manifest must contain 1-12 sections')
    total = 0
    clean = []
    for entry in entries:
        path = Path(entry['path']).expanduser().resolve()
        label = entry['label']
        start = float(entry.get('start', 0))
        seconds = float(entry.get('seconds', 3))
        if not path.is_file():
            raise ValueError(f'missing local media: {path}')
        if not isinstance(label, str) or not label.strip() or len(label) > 48 or any(ord(c) < 32 for c in label):
            raise ValueError('label must be one line of 1-48 characters')
        if not math.isfinite(start) or not math.isfinite(seconds) or start < 0 or not .5 <= seconds <= 6:
            raise ValueError('invalid section range')
        clean.append(dict(path=str(path), label=label, start=start, seconds=seconds))
        total += seconds
    if total > 30:
        raise ValueError('sampler must be at most 30 seconds')
    return clean


def build(manifest, output):
    from editmind.media import probe
    from editmind.toolkit import staged_output, destination
    from editmind.toolkit_font import label_png, fitted_size
    entries = validate(json.loads(Path(manifest).read_text()))
    destination(output, manifest, *(e['path'] for e in entries))
    for entry in entries:
        if entry['start'] + entry['seconds'] > probe(entry['path']).duration + .001:
            raise ValueError(f"section exceeds media duration: {entry['label']}")
    with tempfile.TemporaryDirectory(prefix='editmind-sampler-') as work:
        work = Path(work)
        parts = []
        for index, entry in enumerate(entries):
            label = work / f'label-{index}.png'
            text = f"{index+1:02d} / {len(entries):02d}   {entry['label']}"
            label_png(text, fitted_size(text, 26, 912, 38), label)
            footer = work / 'footer.png'
            label_png('EDITMIND  /  LOCAL TOOL DEMOS  /  SILENT VISUAL SAMPLER', 16, footer)
            part = work / f'part-{index}.mp4'
            vf = ('[0:v]scale=960:540:force_original_aspect_ratio=decrease,'
                  'pad=960:540:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,'
                  'pad=960:640:0:64:color=0x101b25[base];'
                  '[base][1:v]overlay=x=24:y=18[mid];[mid][2:v]overlay=x=24:y=612,format=yuv420p[v]')
            subprocess.run(['ffmpeg', '-v', 'error', '-ss', str(entry['start']), '-i', entry['path'],
                            '-loop', '1', '-i', str(label), '-loop', '1', '-i', str(footer),
                            '-filter_complex', vf, '-map', '[v]', '-an', '-t', str(entry['seconds']),
                            '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20', str(part)], check=True, timeout=180)
            parts.append(part)
        listing = work / 'concat.txt'
        listing.write_text(''.join(f"file '{p.name}'\n" for p in parts))
        with staged_output(output) as stage:
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '1', '-i', str(listing),
                            '-c', 'copy', '-movflags', '+faststart', stage], check=True, timeout=180)
    return {'output': str(output), 'seconds': probe(output).duration, 'sections': len(entries),
            'audio': 'intentionally omitted; visual comparison only'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest')
    parser.add_argument('output')
    args = parser.parse_args()
    print(json.dumps(build(args.manifest, args.output), indent=2))
