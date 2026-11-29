"""Optional local HyperFrames graphic overlay backend. Never uses hosted APIs."""
from __future__ import annotations
import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

VERSION = '0.9.104'
ROOT = Path(__file__).resolve().parent.parent
SCENES = {
    'cucumber-doodle': {'template': 'cucumber_doodle.html', 'duration': 4, 'mode': 'overlay'},
    'ai-network': {'template': 'ai_network.html', 'duration': 4, 'mode': 'overlay'},
    'ai-video': {'template': 'ai_video_scene.html', 'duration': 8, 'mode': 'full-screen'},
}


def _distinct(output: str, *inputs: str):
    dest = Path(output).resolve()
    for source in inputs:
        path = Path(source)
        if dest == path.resolve() or (path.exists() and Path(output).exists()
                                     and os.path.samefile(path, output)):
            raise ValueError('output must not overwrite an input')


def _interval(start: float, duration: float):
    if not math.isfinite(start) or not math.isfinite(duration) or start < 0 or duration <= 0:
        raise ValueError('invalid overlay interval')


def render_overlay(cli: str, project: str, output: str, browser: str):
    env = dict(os.environ, HYPERFRAMES_NO_TELEMETRY='1', DO_NOT_TRACK='1',
               HYPERFRAMES_BROWSER_PATH=browser)
    # No npx: never download a new package during a render.
    subprocess.run(['node', cli, 'render', project, '--output', output,
                    '--format', 'mov', '--fps', '30', '--workers', '1',
                    '--low-memory-mode', '--no-best-effort'],
                   env=env, check=True, timeout=300)


def composite(source: str, overlay: str, output: str, start: float, duration: float, fade: bool = False):
    _interval(start, duration)
    _distinct(output, source, overlay)
    out = Path(output)
    out.parent.mkdir(parents=True, exist_ok=True)
    end = start + duration
    preparation = (f'[1:v]format=rgba,fade=t=in:st=0:d=0.35:alpha=1,'
                   f'fade=t=out:st={duration-.55}:d=0.55:alpha=1,'
                   f'setpts=PTS+{start}/TB[layer];') if fade else ''
    layer = '[layer]' if fade else '[1:v]'
    filt = preparation + (f'[0:v]{layer}overlay=0:0:eof_action=pass:repeatlast=0:'
            f'enable=between(t\\,{start}\\,{end})[v]')
    # A failed encoder must not leave a partial final output or replace a good one.
    with tempfile.TemporaryDirectory(prefix='.hyperframes-', dir=out.parent) as work:
        staged = Path(work) / ('render' + (out.suffix or '.mp4'))
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', source,
                        * ([] if fade else ['-itsoffset', str(start)]), '-i', overlay,
                        '-filter_complex', filt, '-map', '[v]', '-map', '0:a?',
                        '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '19',
                        '-c:a', 'copy', '-movflags', '+faststart', str(staged)],
                       check=True, timeout=600)
        if not staged.is_file() or not staged.stat().st_size:
            raise RuntimeError('encoder produced no output')
        os.replace(staged, out)
    record = {'backend': 'HyperFrames', 'version': VERSION,
              'renderer': 'local Chrome + FFmpeg', 'license': 'Apache-2.0',
              'telemetry_disabled': True, 'cloud_upload': False,
              'source': source, 'overlay': overlay, 'start': start, 'duration': duration,
              'audio': 'stream copied when present, no added sound',
              'status': 'prototype requires visual and audible review'}
    out.with_suffix('.hyperframes.json').write_text(json.dumps(record, indent=2))


def build(source: str, output: str, cli: str, browser: str, start: float, scene: str = 'ai-network'):
    """Render the fixed 720p template, then composite without exposing footage to Chrome."""
    config = SCENES[scene]
    duration = config['duration']
    _interval(start, duration)
    _distinct(output, source)
    for path in (source, cli, browser):
        if not path or not Path(path).is_file():
            raise ValueError('source, local CLI and browser must exist')
    probe = subprocess.run(['ffprobe', '-v', 'error', '-show_streams', '-show_format',
                            '-of', 'json', source], capture_output=True, text=True,
                           check=True, timeout=30)
    info = json.loads(probe.stdout)
    video = next((s for s in info['streams'] if s['codec_type'] == 'video'), None)
    if not video or (video['width'], video['height']) != (1280, 720):
        raise ValueError('this template requires a 1280x720 source; no automatic crop or resize')
    if start + duration > float(info['format']['duration']):
        raise ValueError('overlay must fit inside source duration')
    out = Path(output)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.hf-scene-', dir=out.parent) as work:
        project = Path(work)
        template = ROOT / 'assets/templates/hyperframes' / config['template']
        shutil.copyfile(template, project / 'index.html')
        overlay = str(project / 'overlay.mov')
        render_overlay(cli, str(project), overlay, browser)
        composite(source, overlay, output, start, duration, fade=config['mode'] == 'full-screen')
        provenance = out.with_suffix('.hyperframes.json')
        record = json.loads(provenance.read_text())
        record.pop('overlay', None)  # temporary output is intentionally removed
        record.update(template='assets/templates/hyperframes/' + config['template'], scene=scene,
                      template_sha256=hashlib.sha256(template.read_bytes()).hexdigest())
        provenance.write_text(json.dumps(record, indent=2))


def main():
    p = argparse.ArgumentParser()
    p.add_argument('source'); p.add_argument('output'); p.add_argument('--cli', required=True)
    p.add_argument('--browser', default=shutil.which('google-chrome'))
    p.add_argument('--start', type=float, required=True)
    p.add_argument('--scene', choices=sorted(SCENES), default='ai-network')
    a = p.parse_args()
    build(a.source, a.output, a.cli, a.browser, a.start, a.scene)


if __name__ == '__main__':
    main()
