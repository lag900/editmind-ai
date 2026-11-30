"""Flat perspective-tilt pulse and quantized picture-cadence accent."""
import math
from .media import probe
from .toolkit import destination,run_ffmpeg


def apply(name,source,output,start,duration,intensity=1):
    destination(output,source);info=probe(source);w,h=info.width,info.height
    if not all(math.isfinite(v) for v in [start,duration,intensity]) or start<0 or duration<.3 or start+duration>info.duration:
        raise ValueError('tilt/cadence interval outside source; duration at least .3s')
    if not .25<=intensity<=2:raise ValueError('intensity must be .25 to 2')
    end=start+duration
    if name=='perspective-tilt':
        # n is the output frame count, after explicit30fps normalization.
        p=f'if(between(on/30,{start},{end}),pow(sin(PI*(on/30-{start})/{duration}),2),0)'
        # perspective uses on (output frame count), not zoompan's expression clock.
        dx=f'W*{.12*intensity}*({p})';dy=f'H*{.10*intensity}*({p})'
        vf=(f"[0:v]fps=30,perspective=x0='{dx}':y0='{dy}':x1='W-({dx})':y1='{dy}':"
            "x2=0:y2=H:x3=W:y3=H:sense=destination:eval=frame:interpolation=linear[v]")
        review='Flat quadrilateral projection, top corners move inward/down then reset. Edge pixels extend outside the card, not a true3D scene or camera model. Faces intentionally distort.'
    elif name=='stutter-hold':
        cadence=max(6,round(12/intensity))
        vf=(f'[0:v]split=2[clean][step];[step]fps={cadence},fps=30[held];'
            f"[clean][held]blend=all_expr='if(between(T,{start},{end}),B,A)'[v]")
        review=f'Picture is sampled at{cadence}fps within interval and held between samples. Duration/audio unchanged, visible stutter and transient lip-sync mismatch are intentional. Not slow motion.'
    else:raise ValueError('unknown perspective/cadence tool')
    run_ffmpeg(['-i',source,'-filter_complex',vf,'-map','[v]',
                '-map','0:a?','-t',info.duration,'-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy',output])
    return {'tool':name,'duration':probe(output).duration,'audio':'source copied, no sound added','review':review}
