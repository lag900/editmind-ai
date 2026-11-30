"""Manual camera-window motion and explicit color key, no subject tracking."""
import math
import re
from .media import probe
from .toolkit import destination,run_ffmpeg


def apply(name,source,output,start,duration,second=None,region=None,pan_end=None,key_color='00ff00',similarity=.1,key_blend=.05):
    destination(output,source,*([second] if second else []));info=probe(source)
    if not all(math.isfinite(v) for v in [start,duration]) or start<0 or duration<=0 or start+duration>info.duration:
        raise ValueError('composition interval outside source')
    w,h=info.width,info.height;end=start+duration
    if name=='pan-scan':
        from .display_geometry import dimensions
        w,h=dimensions(info,info.width*4,info.height*4,upscale=False)
        region=region or [.1,.1,.75,.75];pan_end=pan_end or [.2,.2]
        if len(region)!=4 or len(pan_end)!=2 or not all(math.isfinite(v) for v in [*region,*pan_end]):raise ValueError('supply finite crop and end position')
        x,y,rw,rh=region;ex,ey=pan_end
        if min(x,y,ex,ey)<0 or not .2<=rw<=1 or not .2<=rh<=1 or max(x,ex)+rw>1 or max(y,ey)+rh>1:
            raise ValueError('start/end crop windows must fit in source, at least20percent size')
        if abs(rw-rh)>.002:raise ValueError('crop width/height fractions must match to preserve aspect ratio')
        cw=max(2,int(w*rw)//2*2);ch=max(2,int(h*rh)//2*2)
        p=f'clip((t-{start})/{duration},0,1)';ease=f'({p})*({p})*(3-2*({p}))'
        vf=f"scale={w}:{h},setsar=1,crop={cw}:{ch}:x='{x*w}+{(ex-x)*w}*({ease})':y='{y*h}+{(ey-y)*h}*({ease})',scale={w}:{h},setsar=1"
        run_ffmpeg(['-i',source,'-vf',vf,'-map','0:v','-map','0:a?','-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy',output])
        review='Constant-size supplied crop eases from start to end position. Crop holds before/after interval; no tracking, no zoom pulse.'
    elif name=='chroma-key':
        if not second or probe(second).duration<info.duration:raise ValueError('background video must cover full source duration')
        if not re.fullmatch('[0-9a-fA-F]{6}',key_color):raise ValueError('key color must be six hex digits, e.g.00ff00')
        if not all(math.isfinite(v) for v in [similarity,key_blend]) or not .001<=similarity<=.5 or not 0<=key_blend<=.5:
            raise ValueError('similarity .001-.5 and blend0-.5 required')
        from .display_geometry import dimensions
        w,h=dimensions(info,info.width*4,info.height*4,upscale=False)
        bw,bh=dimensions(probe(second),w,h)
        # Even-rounded base canvas may differ by under2px from ideal aspect.
        # Snap an effectively identical fit instead of adding a false stripe.
        if abs(bw-w)<=2 and abs(bh-h)<=2:bw,bh=w,h
        vf=(f'[0:v]scale={w}:{h},setsar=1,split=2[original][foreground];[1:v]scale={bw}:{bh},pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1[bg];'
            f'[foreground]format=yuva420p,chromakey=0x{key_color}:{similarity}:{key_blend}[fg];'
            f"[bg][fg]overlay=eof_action=pass:enable='between(t,{start},{end})'[keyed];"
            f'[original][keyed]blend=all_expr=\'if(between(T,{start},{end}),B,A)\',format=yuv420p[v]')
        run_ffmpeg(['-i',source,'-i',second,'-filter_complex',vf,'-map','[v]','-map','0:a?','-t',info.duration,
                    '-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy',output])
        review='Supplied color key only. Removes matching clothing/objects too. No segmentation, automatic color selection, spill cleanup or hair guarantee.'
    else:raise ValueError('unknown composition')
    return {'tool':name,'duration':probe(output).duration,'audio':'source0 copied, no added sound','review':review}
