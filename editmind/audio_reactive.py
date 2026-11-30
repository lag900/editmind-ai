"""Loudness-driven zoom. Levels are measured locally from the source audio."""
import math
import tempfile
from pathlib import Path
import subprocess
import numpy as np
from .media import probe
from .ffutil import ffpath,write_cmds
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


def apply(source,output,start,duration,intensity=1,shake=False):
    destination(output,source);info=probe(source)
    if not info.has_audio:raise ValueError('source audio required')
    if not all(math.isfinite(x) for x in [start,duration,intensity]) or start<0 or not .5<=duration<=30 or start+duration>info.duration:
        raise ValueError('interval outside source; duration .5-30s')
    if not .25<=intensity<=2:raise ValueError('intensity must be .25 to 2')
    env,peak=loudness_envelope(source,start,duration)
    from .display_geometry import frame_size
    w,h=frame_size(info)
    with tempfile.TemporaryDirectory(prefix='editmind-react-') as work:
        cmds=Path(work)/'zoom.txt';lines=[]
        for i,e in enumerate(env):
            z=1+(.14 if shake else .10)*intensity*float(e);cw=max(2,int(w/z/2)*2);ch=max(2,int(h/z/2)*2)
            t=start+i/FPS
            if shake:
                rng=np.random.default_rng(1000+i);mx=(w-cw)/2;my=(h-ch)/2
                x=int(round(mx+mx*float(e)*rng.uniform(-1,1)));y=int(round(my+my*float(e)*rng.uniform(-1,1)))
                x=min(max(x,0),w-cw);y=min(max(y,0),h-ch)
                lines.append(f'{t:.6f} crop@z w {cw}; {t:.6f} crop@z h {ch}; {t:.6f} crop@z x {x}; {t:.6f} crop@z y {y};')
            else:lines.append(f'{t:.6f} crop@z w {cw}; {t:.6f} crop@z h {ch};')
        t=start+len(env)/FPS;lines.append(f'{t:.6f} crop@z w {w}; {t:.6f} crop@z h {h};'+(f' {t:.6f} crop@z x 0; {t:.6f} crop@z y 0;' if shake else ''))
        write_cmds(cmds,'\n'.join(lines)+'\n')
        vf=f"fps={FPS},sendcmd=f='{ffpath(cmds)}',crop@z=w={w}:h={h}:x={0 if shake else '(in_w-out_w)/2'}:y={0 if shake else '(in_h-out_h)/2'},scale={w}:{h}:flags=bicubic"
        run_ffmpeg(['-i',source,'-vf',vf,'-map','0:v:0','-map','0:a?','-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy','-t',info.duration,output])
    return {'tool':'beat-shake' if shake else 'beat-zoom','output':output,'duration':probe(output).duration,'audio':'source copied unchanged',
            'reference_dbfs':round(peak,1),'max_zoom':round(1+(.14 if shake else .10)*intensity*float(env.max()),3),
            'review':('Camera shake (random offsets inside the zoom margin, seeded) scaled by ' if shake else 'Center zoom follows ')+' first-audio-stream RMS loudness (attack 40ms, release 140ms), 95th percentile in the interval = full zoom. Follows loudness, not beats, words or speaker. Noise or music will drive it too. Crops edges.'}


def apply_glow(source,output,start,duration,intensity=1):
    """Loudness-driven exposure lift: eq brightness/contrast follow the envelope."""
    destination(output,source);info=probe(source)
    if not info.has_audio:raise ValueError('source audio required')
    if not all(math.isfinite(x) for x in [start,duration,intensity]) or start<0 or not .5<=duration<=30 or start+duration>info.duration:
        raise ValueError('interval outside source; duration .5-30s')
    if not .25<=intensity<=2:raise ValueError('intensity must be .25 to 2')
    env,peak=loudness_envelope(source,start,duration)
    with tempfile.TemporaryDirectory(prefix='editmind-react-') as work:
        cmds=Path(work)/'glow.txt';lines=[]
        for i,e in enumerate(env):
            t=start+i/FPS;lines.append(f'{t:.6f} eq@g brightness {.12*intensity*float(e):.4f}; {t:.6f} eq@g saturation {1+.35*intensity*float(e):.4f};')
        t=start+len(env)/FPS;lines.append(f'{t:.6f} eq@g brightness 0; {t:.6f} eq@g saturation 1;')
        write_cmds(cmds,'\n'.join(lines)+'\n')
        run_ffmpeg(['-i',source,'-vf',f"fps={FPS},sendcmd=f='{ffpath(cmds)}',eq@g=brightness=0:saturation=1",'-map','0:v:0','-map','0:a?','-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy','-t',info.duration,output])
    return {'tool':'beat-glow','output':output,'duration':probe(output).duration,'audio':'source copied unchanged',
            'reference_dbfs':round(peak,1),'max_brightness':round(.12*intensity*float(env.max()),3),
            'review':'Brightness (up to +0.12 per intensity unit) and saturation (up to +35%) follow first-audio-stream RMS loudness, 95th percentile = full effect. Follows loudness, not beats, words or speaker. Noise or music will drive it too. Highlights can clip.'}


def apply_split(source,output,start,duration,intensity=1):
    """Loudness-driven chromatic split: red and blue planes shift apart horizontally."""
    destination(output,source);info=probe(source)
    if not info.has_audio:raise ValueError('source audio required')
    if not all(math.isfinite(x) for x in [start,duration,intensity]) or start<0 or not .5<=duration<=30 or start+duration>info.duration:
        raise ValueError('interval outside source; duration .5-30s')
    if not .25<=intensity<=2:raise ValueError('intensity must be .25 to 2')
    env,peak=loudness_envelope(source,start,duration)
    px=max(1,__import__("editmind.display_geometry",fromlist=["x"]).frame_size(info)[0]*.012*intensity)
    with tempfile.TemporaryDirectory(prefix='editmind-react-') as work:
        cmds=Path(work)/'split.txt';lines=[]
        for i,e in enumerate(env):
            d=int(round(px*float(e)));t=start+i/FPS
            lines.append(f'{t:.6f} rgbashift@s rh {-d}; {t:.6f} rgbashift@s bh {d};')
        t=start+len(env)/FPS;lines.append(f'{t:.6f} rgbashift@s rh 0; {t:.6f} rgbashift@s bh 0;')
        write_cmds(cmds,'\n'.join(lines)+'\n')
        run_ffmpeg(['-i',source,'-vf',f"fps={FPS},sendcmd=f='{ffpath(cmds)}',rgbashift@s=rh=0:bh=0",'-map','0:v:0','-map','0:a?','-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy','-t',info.duration,output])
    return {'tool':'beat-split','output':output,'duration':probe(output).duration,'audio':'source copied unchanged',
            'reference_dbfs':round(peak,1),'max_shift_px':int(round(px*float(env.max()))),
            'review':'Red and blue planes shift apart horizontally (up to 1.2% of width per intensity unit) following first-audio-stream RMS loudness, 95th percentile = full effect. Follows loudness, not beats, words or speaker. Noise or music will drive it too. Colour fringes at edges.'}
