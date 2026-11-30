"""Seeded luma grain and thresholded highlight bloom accents."""
import math
from .media import probe
from .toolkit import destination,run_ffmpeg


def apply(name,source,output,start,duration,intensity=1):
    destination(output,source);info=probe(source)
    if not all(math.isfinite(x) for x in [start,duration,intensity]) or start<0 or duration<.2 or start+duration>info.duration:
        raise ValueError('finish interval outside source; duration at least .2s')
    if not .25<=intensity<=2:raise ValueError('intensity must be .25 to 2')
    end=start+duration;p=f'pow(sin(PI*(T-{start})/{duration}),2)'
    if name=='luma-grain':
        strength=round(22*intensity)
        f=(f'[0:v]split=2[clean][grain];[grain]noise=c0s={strength}:c0f=t+u:c0_seed=173:c1s=0:c2s=0[noisy];'
           f"[clean][noisy]blend=all_expr='if(between(T,{start},{end}),A*(1-{p})+B*{p},A)'[v]")
        review='Seeded temporal luma noise, chroma noise off. Adds texture and encoding cost, not recovered detail or physical film simulation.'
    elif name=='highlight-bloom':
        sigma=max(1,info.width*.008*intensity);gain=min(1,.5*intensity)
        f=(f"[0:v]format=gbrp,split=2[clean][hi];[hi]lutrgb=r='max(0,(val-160)*2.68)':g='max(0,(val-160)*2.68)':b='max(0,(val-160)*2.68)',gblur=sigma={sigma}[glow];"
           f"[clean][glow]blend=all_expr='if(between(T,{start},{end}),min(255,A+B*{gain}*{p}),A)',format=yuv420p[v]")
        review='Thresholded RGB highlights blur and add back as glow. Can clip highlights and wash skin; not exposure repair, lens optics or HDR.'
    else:raise ValueError('unknown finish accent')
    run_ffmpeg(['-i',source,'-filter_complex',f,'-map','[v]','-map','0:a?',
                '-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy','-t',info.duration,output])
    return {'tool':name,'duration':probe(output).duration,'audio':'source unchanged','review':review}
