"""Original parameter recipes for short accents, not copied template assets."""
import math
from pathlib import Path
from .media import probe
from .toolkit import destination,run_ffmpeg

MOVES={'punch-zoom':'Punch zoom','impact-shake':'Short impact shake',
       'rgb-accent':'RGB split accent','split-screen':'Two-source split screen'}


def apply(name,source,output,start=1.0,duration=.45,second=None):
    destination(output,source,*([second] if second else []))
    info=probe(source);w,h=info.width,info.height
    if name not in MOVES:raise ValueError('unknown move')
    if not math.isfinite(start) or not math.isfinite(duration) or start<0 or duration<=0 or start+duration>info.duration:
        raise ValueError('move interval outside source')
    end=start+duration;enable=f'between(t,{start},{end})'
    if name=='split-screen':
        if not second:raise ValueError('second source required')
        # No crop: preserve complete source in each half with letterboxing.
        filt=(f'[0:v]scale={w//2}:{h}:force_original_aspect_ratio=decrease,pad={w//2}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1[a];'
              f'[1:v]scale={w//2}:{h}:force_original_aspect_ratio=decrease,pad={w//2}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1[b];'
              '[a][b]hstack=shortest=1[v]')
        run_ffmpeg(['-i',source,'-i',second,'-filter_complex',filt,'-map','[v]','-map','0:a?',
                    '-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy','-t',min(info.duration,probe(second).duration),output])
    elif name=='punch-zoom':
        # Overlay a padded zoom, alpha enabled only during the short accent.
        filt=(f'[0:v]split[base][z];[z]scale={int(w*1.12)//2*2}:{int(h*1.12)//2*2},'
              f'crop={w}:{h},setsar=1[zoom];[base][zoom]overlay=enable=\'{enable}\'[v]')
        run_ffmpeg(['-i',source,'-filter_complex',filt,'-map','[v]','-map','0:a?',
                    '-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy',output])
    else:
        if name=='impact-shake':
            pad=16
            vf=(f'pad=iw+{pad*2}:ih+{pad*2}:{pad}:{pad}:color=black,'
                f'fillborders=left={pad}:right={pad}:top={pad}:bottom={pad}:mode=smear,'
                f"crop={w}:{h}:x='{pad}+if({enable},8*sin(95*(t-{start}))*(1-(t-{start})/{duration}),0)':"
                f"y='{pad}+if({enable},6*cos(79*(t-{start}))*(1-(t-{start})/{duration}),0)'")
        else:
            vf=f"rgbashift=rh=7:bh=-7:edge=smear:enable='{enable}'"
        run_ffmpeg(['-i',source,'-vf',vf,'-map','0:v','-map','0:a?',
                    '-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy',output])
    return {'tool':name,'output':output,'duration':probe(output).duration,
            'audio':'source0 copied, no added sound','review':'manual accent, inspect faces; not automatic active-speaker framing',
            'crop':'12percent center enlargement during punch' if name=='punch-zoom' else 'none'}
