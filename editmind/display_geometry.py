"""Display-aspect-aware dimensions without relying on new FFmpeg options."""
from fractions import Fraction
import math


def dimensions(info,width,height,cover=False,upscale=True):
    stream=next(s for s in info.raw['streams'] if s.get('codec_type')=='video')
    try:sar=float(Fraction(stream.get('sample_aspect_ratio','1:1').replace(':','/')))
    except (ValueError,ZeroDivisionError):sar=1
    if not math.isfinite(sar) or sar<=0:sar=1
    dw=info.width*sar;dh=info.height
    rotation=next((s.get('rotation',0) for s in stream.get('side_data_list',[]) if s.get('side_data_type')=='Display Matrix'),0)
    try:rotation=float(rotation)%360
    except (ValueError,TypeError):rotation=0
    if min(abs(rotation-90),abs(rotation-270))<.01:dw,dh=dh,dw
    elif min(abs(rotation),abs(rotation-180),abs(rotation-360))>=.01:
        raise ValueError('non-right-angle display rotation unsupported; normalize a copy first')
    ratio=max(width/dw,height/dh) if cover else min(width/dw,height/dh)
    if not upscale:ratio=min(1,ratio)
    rounding=math.ceil if cover else math.floor
    w=max(2,int(rounding(dw*ratio/2))*2);h=max(2,int(rounding(dh*ratio/2))*2)
    return w,h


def frame_size(info):
    """Pixel size of the frame FFmpeg actually filters: coded size, swapped for 90/270 display rotation. SAR is untouched."""
    stream=next(s for s in info.raw['streams'] if s.get('codec_type')=='video')
    rotation=next((s.get('rotation',0) for s in stream.get('side_data_list',[]) if s.get('side_data_type')=='Display Matrix'),0)
    try:rotation=float(rotation)%360
    except (ValueError,TypeError):rotation=0
    if min(abs(rotation-90),abs(rotation-270))<.01:return info.height,info.width
    return info.width,info.height
