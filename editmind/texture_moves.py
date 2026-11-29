"""Procedural light/color and print-raster treatments. No stock assets."""
import math
from .media import probe
from .toolkit import destination,run_ffmpeg


def apply(name,source,output,start,duration,intensity):
    destination(output,source);info=probe(source)
    if name not in ('light-leak','halftone'):raise ValueError('unknown texture treatment')
    if not all(math.isfinite(x) for x in [start,duration,intensity]) or start<0 or duration<=0 or start+duration>info.duration:
        raise ValueError('texture interval outside source')
    if not .25<=intensity<=2:raise ValueError('intensity must be .25 to 2')
    end=start+duration
    pulse=f'pow(sin(PI*(T-{start})/{duration}),2)'
    if name=='light-leak':
        # Procedural warm gaussian stripe travels left-to-right, with eased gain.
        gain=f'{min(.9,.5*intensity)}*{pulse}*exp(-pow((X/W-(-.25+1.5*(T-{start})/{duration}))/.22,2))'
        channels=[]
        for c,weight in [('r',1),('g',.55),('b',.14)]:
            channels.append(f"{c}='if(between(T,{start},{end}),{c}(X,Y)+(255-{c}(X,Y))*({gain})*{weight},{c}(X,Y))'")
        vf='format=gbrp,geq='+':'.join(channels)+',format=yuv420p'
        review='Procedural warm screen-like light stripe. Alters skin and highlights; not recovered exposure or a real optical leak.'
    else:
        cell=max(4,round(info.width/100*intensity))
        # One luminance sample per cell controls ink-dot area on off-white paper.
        cx=f'(floor(X/{cell})*{cell}+{cell}/2)';cy=f'(floor(Y/{cell})*{cell}+{cell}/2)'
        radius=f'{cell}*.7*sqrt(1-lum({cx},{cy})/255)'
        dot=f'if(lte(hypot(X-{cx},Y-{cy}),{radius}),18,238)'
        filt=f"format=yuv444p,geq=lum='{dot}':cb=128:cr=128"
        vf=(f'split=2[clean][print];[print]{filt}[dots];'
            f"[clean][dots]blend=all_expr='if(between(T,{start},{end}),A*(1-{pulse})+B*{pulse},A)',format=yuv420p")
        review='Monochrome ink-dot grid at peak. One sample per cell, not an accurate print simulation or detail enhancement.'
    run_ffmpeg(['-i',source,'-filter_complex',vf,'-map','0:a?','-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy',output])
    return {'tool':name,'duration':probe(output).duration,'audio':'source copied, no sound added','review':review}
