"""Display-aspect-aware dimensions without relying on new FFmpeg options."""
from fractions import Fraction
import math


def dimensions(info,width,height,cover=False,upscale=True):
    stream=next(s for s in info.raw['streams'] if s.get('codec_type')=='video')
    try:sar=float(Fraction(stream.get('sample_aspect_ratio','1:1').replace(':','/')))
    except (ValueError,ZeroDivisionError):sar=1
    if not math.isfinite(sar) or sar<=0:sar=1
    dw=info.width*sar;dh=info.height
    ratio=max(width/dw,height/dh) if cover else min(width/dw,height/dh)
    if not upscale:ratio=min(1,ratio)
    rounding=math.ceil if cover else math.floor
    w=max(2,int(rounding(dw*ratio/2))*2);h=max(2,int(rounding(dh*ratio/2))*2)
    return w,h
