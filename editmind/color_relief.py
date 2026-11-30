"""Manual color isolation and directional relief accents."""
import math
import re
from .media import probe
from .toolkit import destination,run_ffmpeg


def apply(name,source,output,start,duration,intensity=1,key_color='00ff00',similarity=.1,key_blend=.05):
    destination(output,source);info=probe(source)
    if not all(math.isfinite(x) for x in [start,duration,intensity]) or start<0 or duration<.2 or start+duration>info.duration:
        raise ValueError('accent interval outside source; duration at least .2s')
    if not .25<=intensity<=2:raise ValueError('intensity must be .25 to 2')
    if name=='color-isolate':
        if not re.fullmatch(r'[0-9a-fA-F]{6}',key_color):raise ValueError('key color must be six RGB hex digits')
        if not all(math.isfinite(x) for x in [similarity,key_blend]) or not .001<=similarity<=.5 or not 0<=key_blend<=.5:
            raise ValueError('similarity .001-.5 and edge blend 0-.5 required')
        effect=f'format=rgb24,colorhold=color=0x{key_color}:similarity={similarity}:blend={key_blend},format=yuv420p'
        review='Keeps supplied RGB color range while other colors become gray at peak. Similar clothes/objects remain colored too. No subject selection or tracking.'
    elif name=='emboss-relief':
        effect="format=gray,convolution=0m='-2 -1 0 -1 0 1 0 1 2':0rdiv=1:0bias=128,format=yuv420p"
        review='Directional luminance convolution with gray offset. Artificial raised-edge relief, loses color and can clip edges. Not recovered surface depth or detail.'
    else:raise ValueError('unknown accent')
    pulse=f'pow(sin(PI*(T-{start})/{duration}),2)'
    vf=(f'[0:v]split=2[clean][effect];[effect]{effect}[fx];'
        f"[clean][fx]blend=all_expr='if(between(T,{start},{start+duration}),A*(1-{pulse})+B*{pulse},A)'[v]")
    run_ffmpeg(['-i',source,'-filter_complex',vf,'-map','[v]','-map','0:a?',
                '-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy','-t',info.duration,output])
    return {'tool':name,'duration':probe(output).duration,'audio':'source unchanged','review':review}
