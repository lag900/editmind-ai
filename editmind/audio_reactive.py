"""Loudness-driven zoom. Levels are measured locally from the source audio."""
import math
import tempfile
from pathlib import Path
import subprocess
import numpy as np
from .media import probe
from .toolkit import destination,run_ffmpeg

FPS=30


def loudness_envelope(source,start,duration,attack=.04,release=.14):
    """Per-frame 0..1 envelope from RMS of the first audio stream, with the 95th
    percentile loudness inside the interval mapped to 1. Returns (env, peak_dbfs)."""
    raw=subprocess.run(['ffmpeg','-v','error','-ss',str(start),'-i',source,'-t',str(duration),'-vn','-map','0:a:0','-ac','1','-ar','16000','-f','s16le','pipe:1'],check=True,capture_output=True,timeout=120).stdout
    x=np.frombuffer(raw,np.int16).astype(float)/32768
    frames=max(1,int(round(duration*FPS)));hop=16000//FPS
    rms=np.array([math.sqrt(float(np.mean(x[i*hop:(i+1)*hop]**2))) if len(x[i*hop:(i+1)*hop]) else 0 for i in range(frames)])
    ref=float(np.percentile(rms,95))
    if ref<10**(-55/20):raise ValueError('audio in this interval is below -55 dBFS; no level to follow')
    env=np.clip(rms/ref,0,1);out=np.zeros(frames);v=0.0
    a=1-math.exp(-1/(attack*FPS));r=1-math.exp(-1/(release*FPS))
    for i,e in enumerate(env):
        v+= (a if e>v else r)*(e-v);out[i]=v
    return out,20*math.log10(ref)


def apply(source,output,start,duration,intensity=1):
    destination(output,source);info=probe(source)
    if not info.has_audio:raise ValueError('source audio required')
    if not all(math.isfinite(x) for x in [start,duration,intensity]) or start<0 or not .5<=duration<=30 or start+duration>info.duration:
        raise ValueError('interval outside source; duration .5-30s')
    if not .25<=intensity<=2:raise ValueError('intensity must be .25 to 2')
    env,peak=loudness_envelope(source,start,duration)
    w,h=info.width,info.height
    with tempfile.TemporaryDirectory(prefix='editmind-react-') as work:
        cmds=Path(work)/'zoom.txt';lines=[]
        for i,e in enumerate(env):
            z=1+.10*intensity*float(e);cw=max(2,int(w/z/2)*2);ch=max(2,int(h/z/2)*2)
            t=start+i/FPS;lines.append(f'{t:.6f} crop@z w {cw}; {t:.6f} crop@z h {ch};')
        t=start+len(env)/FPS;lines.append(f'{t:.6f} crop@z w {w}; {t:.6f} crop@z h {h};')
        cmds.write_text('\n'.join(lines)+'\n')
        vf=f"fps={FPS},sendcmd=f='{cmds}',crop@z=w={w}:h={h},scale={w}:{h}:flags=bicubic"
        run_ffmpeg(['-i',source,'-vf',vf,'-map','0:v:0','-map','0:a?','-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy','-t',info.duration,output])
    return {'tool':'beat-zoom','output':output,'duration':probe(output).duration,'audio':'source copied unchanged',
            'reference_dbfs':round(peak,1),'max_zoom':round(1+.10*intensity*float(env.max()),3),
            'review':'Center zoom follows first-audio-stream RMS loudness (attack 40ms, release 140ms), 95th percentile in the interval = full zoom. Follows loudness, not beats, words or speaker. Noise or music will drive it too. Crops edges.'}
