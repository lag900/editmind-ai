"""Animated frame masking and supplied-ink luminance mapping."""
import math
import re
from pathlib import Path
import tempfile
from .media import probe
from .ffutil import ffpath,write_cmds
from .toolkit import destination,run_ffmpeg


def apply(name,source,output,start,duration,intensity=1,key_color='00ff00'):
    destination(output,source);info=probe(source)
    if not all(math.isfinite(x) for x in [start,duration,intensity]) or start<0 or duration<.2 or start+duration>info.duration:
        raise ValueError('interval outside source; duration at least .2s')
    if not .25<=intensity<=2:raise ValueError('intensity must be .25 to 2')
    pulse=f'pow(sin(PI*(T-{start})/{duration}),2)'
    if name=='letterbox-pulse':
        amount=min(.3,.12*intensity)
        if duration>10:raise ValueError('mask duration at most10s')
        # Drawbox commands evaluate the animation once/frame, not a sine
        # expression per pixel. FFmpeg autorotation fixes displayed height.
        from .display_geometry import dimensions
        _,height=dimensions(info,info.width*4,info.height*4,upscale=False)
        with tempfile.TemporaryDirectory(prefix='editmind-bars-') as work:
            commands=Path(work)/'bars.txt'
            lines=[]
            for i in range(max(0,math.floor(start*30)-1),math.ceil((start+duration)*30)+2):
                at=i/30
                size=max(1,round(height*amount*math.sin(math.pi*(at-start)/duration)**2)) if start<at<start+duration else 1
                lines.extend([f'{at:.6f} drawbox@top h {size};\n',f'{at:.6f} drawbox@bottom h {size};\n',f'{at:.6f} drawbox@bottom y {height-size};\n'])
            write_cmds(commands,''.join(lines))
            vf=f"fps=30,sendcmd=f='{ffpath(commands)}',drawbox@top=x=0:y=0:w=iw:h=1:c=black:t=fill:enable='between(t,{start},{start+duration})',drawbox@bottom=x=0:y=ih-1:w=iw:h=1:c=black:t=fill:enable='between(t,{start},{start+duration})'"
            run_ffmpeg(['-i',source,'-vf',vf,'-map','0:v:0','-map','0:a?','-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy','-t',info.duration,output])
        return {'tool':name,'duration':probe(output).duration,'audio':'source unchanged','review':f'Black top/bottom masks animate to {amount*100:g}% of image height each at peak. Covers content, no squeeze, no true widescreen export or safe-area guarantee. 30fps masks, maximum10s interval.'}
    elif name=='ink-map':
        if not re.fullmatch(r'[0-9a-fA-F]{6}',key_color):raise ValueError('ink must be six RGB hex digits')
        r,g,b=[int(key_color[i:i+2],16) for i in (0,2,4)]
        effect=f"format=gray,format=gbrp,lutrgb=r='val*{r}/255':g='val*{g}/255':b='val*{b}/255',format=yuv420p"
        vf=(f'[0:v]split=2[clean][effect];[effect]{effect}[ink];'
            f"[clean][ink]blend=all_expr='if(between(T,{start},{start+duration}),A*(1-{pulse})+B*{pulse},A)'[v]")
        review='Maps luminance from black to supplied RGB ink at peak. Discards natural colors and can darken faces. Not a LUT import, film emulation or color correction.'
    else:raise ValueError('unknown graphic treatment')
    run_ffmpeg(['-i',source,'-filter_complex',vf,'-map','[v]','-map','0:a?',
                '-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy','-t',info.duration,output])
    return {'tool':name,'duration':probe(output).duration,'audio':'source unchanged','review':review}
