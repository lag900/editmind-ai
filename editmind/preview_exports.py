"""Small silent preview export and explicit audio removal."""
import math
from pathlib import Path
from .media import probe
from .toolkit import destination,run_ffmpeg


def mute(source,output):
    destination(output,source)
    run_ffmpeg(['-i',source,'-map','0:v:0','-c:v','copy','-an',output])
    return {'tool':'mute-audio','duration':probe(output).duration,'review':'First video stream copied, all audio/subtitle/data streams omitted. No recovery from this output; original remains unchanged.'}


def gif(source,output,start=0,duration=2):
    destination(output,source);info=probe(source)
    if Path(output).suffix.lower()!='.gif':raise ValueError('GIF output must use .gif')
    if not all(math.isfinite(x) for x in [start,duration]) or start<0 or not .2<=duration<=8 or start+duration>info.duration:
        raise ValueError('GIF excerpt must be .2-8s within source')
    # Fixed resolution/rate bound. Per-frame palettes preserve short dynamic
    # accents at the cost of larger files. No stock asset or external upload.
    from .display_geometry import dimensions
    w,h=dimensions(info,480,480,upscale=False)
    vf=(f'fps=12,scale={w}:{h}:flags=lanczos,setsar=1,split[a][b];'
        '[a]palettegen=stats_mode=single[p];[b][p]paletteuse=new=1:dither=bayer')
    run_ffmpeg(['-ss',start,'-t',duration,'-i',source,'-filter_complex',vf,'-an','-loop','0',output])
    return {'tool':'export-gif','duration':probe(output).duration,'review':'Silent looping GIF,12fps, at most480px on either side and8s. Limited palette, not full-quality video. Loop repeats indefinitely in viewers. No audio or metadata preservation.'}
