"""Explicit graphic abstraction accents, no identity or detail protection."""
import math
from .media import probe
from .toolkit import destination,run_ffmpeg


def apply(name,source,output,start,duration,intensity=1):
    destination(output,source);info=probe(source)
    if not all(math.isfinite(x) for x in [start,duration,intensity]) or start<0 or duration<.2 or start+duration>info.duration:
        raise ValueError('graphic interval outside source; duration at least .2s')
    if not .25<=intensity<=2:raise ValueError('intensity must be .25 to 2')
    end=start+duration;pulse=f'pow(sin(PI*(T-{start})/{duration}),2)'
    if name=='edge-wire':
        low=.03*intensity;high=min(.8,low*3)
        effect=f'edgedetect=low={low}:high={high}:mode=wires,format=yuv420p'
        review='White/gray edge wires on black at peak. Loses facial/texture detail; not a drawing model or anonymity protection.'
    elif name=='mirror-quad':
        # Complete source shrinks into each quadrant, three copies mirror.
        w=info.width//4*2;h=info.height//4*2
        effect=(f'scale={w}:{h},split=4[q0][q1][q2][q3];[q1]hflip[r1];[q2]vflip[r2];[q3]hflip,vflip[r3];'
                f'[q0][r1]hstack[top];[r2][r3]hstack[bottom];[top][bottom]vstack,scale={info.width}:{info.height}')
        review='Four fitted copies in mirrored quadrants at peak. Faces and scene repeat; no new camera angle or subject tracking. Slight rescale on dimensions not divisible by4.'
    else:raise ValueError('unknown graphic abstraction')
    vf=(f'[0:v]split=2[clean][effect];[effect]{effect}[fx];'
        f"[clean][fx]blend=all_expr='if(between(T,{start},{end}),A*(1-{pulse})+B*{pulse},A)'[v]")
    run_ffmpeg(['-i',source,'-filter_complex',vf,'-map','[v]','-map','0:a?',
                '-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy','-t',info.duration,output])
    return {'tool':name,'duration':probe(output).duration,'audio':'source unchanged','review':review}
