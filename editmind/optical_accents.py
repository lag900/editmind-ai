"""Manual defocus and edge-shading pulses, no focus or subject inference."""
import math
from pathlib import Path
import tempfile
from .media import probe
from .ffutil import ffpath,write_cmds
from .toolkit import destination,run_ffmpeg


def apply(name,source,output,start,duration,intensity=1):
    destination(output,source);info=probe(source)
    if not all(math.isfinite(x) for x in [start,duration,intensity]) or start<0 or not .2<=duration<=10 or start+duration>info.duration:
        raise ValueError('interval outside source; duration .2-10s')
    if not .25<=intensity<=2:raise ValueError('intensity must be .25 to 2')
    if name not in ['defocus-pulse','vignette-pulse']:raise ValueError('unknown optical accent')
    end=start+duration
    with tempfile.TemporaryDirectory(prefix='editmind-optical-') as work:
        if name=='defocus-pulse':
            commands=Path(work)/'blur.txt'
            write_cmds(commands,''.join(
                f'{i/30:.6f} gblur@pulse {parameter} {max(.01,info.width*.008*intensity*math.sin(math.pi*(i/30-start)/duration)**2) if start<i/30<end else .01:.8f};\n'
                for i in range(max(0,math.floor(start*30)-1),math.ceil(end*30)+2)
                for parameter in ['sigma','sigmaV']))
            vf=f"fps=30,sendcmd=f='{ffpath(commands)}',gblur@pulse=sigma=.01:steps=2:enable='between(t,{start},{end})'"
            review='30fps animated Gaussian blur across whole picture. Intentionally obscures detail, not autofocus, bokeh or privacy protection.'
        else:
            angle=f"{min(1.2,.7*intensity)}*pow(sin(PI*(t-{start})/{duration}),2)"
            vf=f"vignette=angle='{angle}':eval=frame:dither=0:enable='between(t,{start},{end})'"
            review='Centered edge shading with eased strength. Darkens edge faces/content; no subject tracking, depth mask or exposure repair.'
        run_ffmpeg(['-i',source,'-vf',vf,'-map','0:v:0','-map','0:a?',
                    '-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy','-t',info.duration,output])
    return {'tool':name,'duration':probe(output).duration,'audio':'source unchanged','review':review}
