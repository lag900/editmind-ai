"""Optional local HyperFrames graphic overlay backend. Never uses hosted APIs."""
from __future__ import annotations
import json
import os
import shutil
import subprocess
from pathlib import Path

VERSION='0.9.104'
ROOT=Path(__file__).resolve().parent.parent


def render_overlay(cli: str, project: str, output: str, browser: str):
    env=dict(os.environ, HYPERFRAMES_NO_TELEMETRY='1',DO_NOT_TRACK='1',
             HYPERFRAMES_BROWSER_PATH=browser)
    # No npx: never download a new package during a render.
    subprocess.run(['node',cli,'render',project,'--output',output,
                    '--format','mov','--fps','30','--workers','1',
                    '--low-memory-mode','--no-best-effort'],env=env,check=True)


def composite(source: str, overlay: str, output: str, start: float, duration: float):
    if start<0 or duration<=0:raise ValueError('invalid overlay interval')
    if Path(source).resolve()==Path(output).resolve():raise ValueError('preserve source')
    end=start+duration
    filt=f'[0:v][1:v]overlay=0:0:eof_action=pass:repeatlast=0:enable=between(t\\,{start}\\,{end})[v]'
    subprocess.run(['ffmpeg','-y','-v','error','-i',source,'-itsoffset',str(start),'-i',overlay,
                    '-filter_complex',filt,'-map','[v]','-map','0:a','-c:v','libx264',
                    '-preset','veryfast','-crf','19','-c:a','copy','-movflags','+faststart',output],check=True)
    record={'backend':'HyperFrames','version':VERSION,'renderer':'local Chrome + FFmpeg',
            'license':'Apache-2.0','telemetry_disabled':True,'cloud_upload':False,
            'source':source,'overlay':overlay,'start':start,'duration':duration,
            'audio':'stream copied, no added sound','status':'prototype requires visual and audible review'}
    Path(output).with_suffix('.hyperframes.json').write_text(json.dumps(record,indent=2))


def main():
    import argparse
    p=argparse.ArgumentParser();p.add_argument('source');p.add_argument('output');p.add_argument('--cli',required=True)
    p.add_argument('--browser',default=shutil.which('google-chrome'));p.add_argument('--start',type=float,required=True)
    a=p.parse_args();out=Path(a.output);project=out.parent/(out.stem+'_scene');project.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(ROOT/'assets/templates/hyperframes/ai_network.html',project/'index.html')
    overlay=str(project/'overlay.mov');render_overlay(a.cli,str(project),overlay,a.browser)
    composite(a.source,overlay,a.output,a.start,4)

if __name__=='__main__':main()
