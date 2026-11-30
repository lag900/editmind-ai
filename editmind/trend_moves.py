"""Talking-head trend recipes: hard jump-cut punch-in and an audio visualiser strip."""
import math
import tempfile
from pathlib import Path
from .media import probe
from .toolkit import destination,run_ffmpeg

FPS=30


def _check(source,start,duration,intensity,need_audio):
    info=probe(source)
    if need_audio and not info.has_audio:raise ValueError('source audio required')
    if not all(math.isfinite(x) for x in [start,duration,intensity]) or start<0 or not .2<=duration<=30 or start+duration>info.duration+.001:
        raise ValueError('interval outside source; duration .2-30s')
    if not .25<=intensity<=2:raise ValueError('intensity must be .25 to 2')
    return info


def jump_punch(source,output,start,duration,intensity=1):
    """Hard (uneased) crop-in for the interval, the framing change of a jump cut. No frames are removed."""
    destination(output,source);info=_check(source,start,duration,intensity,False)
    w,h=info.width,info.height;z=1+.15*intensity
    cw=max(2,int(w/z/2)*2);ch=max(2,int(h/z/2)*2)
    with tempfile.TemporaryDirectory(prefix='editmind-jump-') as work:
        cmds=Path(work)/'j.txt'
        cmds.write_text(f'{start:.6f} crop@j w {cw}; {start:.6f} crop@j h {ch};\n{start+duration:.6f} crop@j w {w}; {start+duration:.6f} crop@j h {h};\n')
        vf=f"fps={FPS},sendcmd=f='{cmds}',crop@j=w={w}:h={h}:x=(in_w-out_w)/2:y=(in_h-out_h)/2,scale={w}:{h}:flags=bicubic"
        run_ffmpeg(['-i',source,'-vf',vf,'-map','0:v:0','-map','0:a?','-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy','-t',info.duration,output])
    return {'tool':'jump-punch','output':output,'duration':probe(output).duration,'crop':f'{round((z-1)*100)}percent hard center enlargement, no easing, audio unchanged',
            'review':'Framing change only: no footage is removed, so it is not a real jump cut. Crops edges; coded frame only, rotated or anamorphic input not audited.'}


def audio_visualizer(source,output,start,duration,intensity=1):
    """Centre-line waveform strip drawn from the clip's own audio, screen-blended along the bottom."""
    destination(output,source);info=_check(source,start,duration,intensity,True)
    w,h=info.width,info.height;sh=max(8,int(h*.12*intensity)//2*2)
    fc=(f"[0:a]aformat=channel_layouts=mono,dynaudnorm=f=200:g=11,showwaves=s={w}x{sh}:mode=cline:rate={FPS}:colors=white:scale=sqrt,"
        f"format=gbrp,pad={w}:{h}:0:{h-sh-int(h*.04)}:black,format=gbrp[w];"
        f"[0:v]fps={FPS},format=gbrp[v];[v][w]blend=all_mode=screen:enable='between(t,{start:.3f},{start+duration:.3f})',format=yuv420p[o]")
    run_ffmpeg(['-i',source,'-filter_complex',fc,'-map','[o]','-map','0:a','-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy','-t',info.duration,output])
    return {'tool':'audio-visualizer','output':output,'duration':probe(output).duration,'audio':'source copied unchanged',
            'review':'White waveform strip from the first audio stream (what the clip actually contains, including noise). Screen-blended along the bottom, so bright backgrounds hide it. Display level is normalised (dynaudnorm) so quiet clips still show; this does not change the output audio. Not beat or speech detection.'}
