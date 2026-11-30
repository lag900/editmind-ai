"""Supplied-region pixelation and full-frame source blending."""
import math
from .media import probe
from .toolkit import destination,run_ffmpeg


def apply(name,source,output,start,duration,region=None,second=None,intensity=1,blend_mode='screen'):
    destination(output,source,*([second] if second else []));info=probe(source)
    if not all(math.isfinite(v) for v in [start,duration,intensity]) or start<0 or duration<=0 or start+duration>info.duration:
        raise ValueError('overlay interval outside source')
    if not .25<=intensity<=2:raise ValueError('intensity must be .25 to 2')
    end=start+duration;w,h=info.width,info.height
    if name=='pixelate-region':
        from .display_geometry import dimensions
        w,h=dimensions(info,info.width*4,info.height*4,upscale=False)
        region=region or [.1,.15,.4,.5]
        if len(region)!=4 or not all(math.isfinite(v) for v in region):raise ValueError('region needs finite X/Y/W/H')
        x,y,rw,rh=region
        if min(x,y)<0 or min(rw,rh)<=0 or x+rw>1 or y+rh>1:raise ValueError('region must fit source')
        x,y,cw,ch=[int(v*s)//2*2 for v,s in zip(region,[w,h,w,h])]
        if min(cw,ch)<8:raise ValueError('pixel region must be at least8pixels wide/high')
        block=max(4,round(min(w,h)*.025*intensity));sw=max(1,cw//block);sh=max(1,ch//block)
        f=(f'[0:v]scale={w}:{h},setsar=1,split=2[base][area];[area]crop={cw}:{ch}:{x}:{y},scale={sw}:{sh}:flags=area,'
           f'scale={cw}:{ch}:flags=neighbor[pixels];'
           f"[base][pixels]overlay=x={x}:y={y}:enable='between(t,{start},{end})'[v]")
        inputs=['-i',source]
        review='Static supplied rectangle only. No face detection/tracking. Motion can leave the region, and pixelation does not guarantee anonymity. Inspect every frame before disclosure.'
    elif name=='blend-overlay':
        if blend_mode not in ['screen','multiply']:raise ValueError('blend mode must be screen or multiply')
        if not second or probe(second).duration<duration:raise ValueError('second video must cover blend duration')
        from .display_geometry import dimensions
        w,h=dimensions(info,info.width*4,info.height*4,upscale=False)
        bw,bh=dimensions(probe(second),w,h)
        # Even-rounded base canvas may differ by under2px from ideal aspect.
        # Snap an effectively identical fit instead of adding a false stripe.
        if abs(bw-w)<=2 and abs(bh-h)<=2:bw,bh=w,h
        opacity=min(1,intensity*.5)
        f=(f'[0:v]scale={w}:{h},setsar=1,format=gbrp[base];[1:v]trim=duration={duration},setpts=PTS-STARTPTS,scale={bw}:{bh},'
           f'pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,format=gbrp,tpad=start_mode=clone:start_duration={start}:stop_mode=clone:stop_duration={info.duration}[layer];'
           f"[base][layer]blend=all_mode={blend_mode}:all_opacity={opacity}:enable='between(t,{start},{end})',format=yuv420p[v]")
        inputs=['-i',source,'-i',second]
        review=f'Full-frame {blend_mode} blend, {opacity:g} opacity. Second clip starts from0 at accent start, fit/padded. Can double faces and change brightness. Source0 audio only.'
    else:raise ValueError('unknown overlay tool')
    run_ffmpeg([*inputs,'-filter_complex',f,'-map','[v]','-map','0:a?','-t',info.duration,
                '-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy',output])
    return {'tool':name,'duration':probe(output).duration,'audio':'source0 copied, no added sound','review':review}
