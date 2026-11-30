"""Geometric attention cues, no automatic subject understanding."""
import math
from .media import probe
from .toolkit import destination,run_ffmpeg


def graphic(name,source,output,start=1,duration=2,region=None):
    destination(output,source);info=probe(source)
    from .display_geometry import dimensions
    w,h=dimensions(info,info.width*4,info.height*4,upscale=False)
    if name not in ['focus-window','progress-bar']:raise ValueError('unknown graphic')
    if not all(math.isfinite(v) for v in [start,duration]) or start<0 or duration<.3 or start+duration>info.duration:raise ValueError('graphic interval outside source')
    end=start+duration
    if name=='focus-window':
        # Region in normalized source coordinates, a fixed rectangle, never a face guess.
        region=region or [.1,.15,.4,.5]
        if len(region)!=4 or not all(math.isfinite(v) for v in region):raise ValueError('region needs x,y,width,height')
        x,y,rw,rh=region
        if min(x,y)<0 or min(rw,rh)<=0 or x+rw>1 or y+rh>1:raise ValueError('region must fit inside source')
        x,y,rw,rh=[round(v*s) for v,s in zip(region,[w,h,w,h])]
        amount=f'0.55*min(1,(T-{start})/.2)*min(1,({end}-T)/.2)'
        f=f"[0:v]scale={w}:{h},setsar=1,format=yuv444p,split=2[original][dim];[dim]lut=y='val*0.35':u=val:v=val[dark];[original][dark]blend=all_expr='if(between(T,{start},{end})*not(between(X,{x},{x+rw})*between(Y,{y},{y+rh})),A*(1-({amount}))+B*({amount}),A)',format=yuv420p[v]"
        args=['-filter_complex',f,'-map','[v]']
    else:
        bar=max(4,round(h*.008));margin=max(4,round(w*.02));usable=w-2*margin
        # Overlay a solid-color strip whose width is revealed by a time-dependent crop.
        f=(f'[0:v]scale={w}:{h},setsar=1,drawbox=x={margin}:y=ih-{bar*3}:w={usable}:h={bar}:color=black@0.55:t=fill:enable=\'between(t,{start},{end})\'[base];'
           f'color=c=0x80e1d0:s={usable}x{bar}:r=30,format=rgba[strip];'
           f"[strip]geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='255*lte(X,W*clip((T-{start})/{duration},0,1))'[fill];"
           f"[base][fill]overlay=x={margin}:y=H-{bar*3}:enable='between(t,{start},{end})'[v]")
        args=['-filter_complex',f,'-map','[v]']
    run_ffmpeg(['-i',source,*args,'-map','0:a?','-t',info.duration,'-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy',output])
    return {'tool':name,'duration':probe(output).duration,'audio':'source copied, no sound added','region':region if name=='focus-window' else None,'review':'Fixed supplied rectangle, no tracking/segmentation; inspect important content.' if name=='focus-window' else 'Time progress over supplied interval, not a measured completion/engagement statistic.'}


def logo_overlay(source,image,output,start=0,duration=2,placement='upper-right'):
    from PIL import Image
    destination(output,source,image);info=probe(source)
    if not all(math.isfinite(v) for v in (start,duration)) or start<0 or duration<=0 or start+duration>info.duration:raise ValueError('logo interval outside source')
    if placement not in ['upper-left','upper-right','lower-left','lower-right']:raise ValueError('invalid logo placement')
    with Image.open(image) as picture:
        if picture.format not in ['PNG','JPEG'] or picture.width*picture.height>16000000:raise ValueError('use PNG/JPEG up to16megapixels')
        image_width,image_height=picture.size
    from .display_geometry import dimensions
    w,h=dimensions(info,info.width*4,info.height*4,upscale=False)
    width=max(2,round(w*.16)//2*2);height=max(2,round(h*.16)//2*2)
    from types import SimpleNamespace
    lw,lh=dimensions(SimpleNamespace(width=image_width,height=image_height,raw={'streams':[{'codec_type':'video'}]}),width,height)
    x='W-w-20' if placement.endswith('right') else '20';y='H-h-20' if placement.startswith('lower') else '20'
    f=f"[0:v]scale={w}:{h},setsar=1[base];[1:v]scale={lw}:{lh},setsar=1,format=rgba[logo];[base][logo]overlay=x={x}:y={y}:enable='between(t,{start},{start+duration})'[v]"
    run_ffmpeg(['-i',source,'-loop',1,'-i',image,'-filter_complex',f,'-map','[v]','-map','0:a?','-t',info.duration,'-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy',output])
    return {'tool':'logo-overlay','duration':probe(output).duration,'audio':'source copied','placement':placement,'review':'Supplied image only, fixed16percent fit box. No automatic empty-space/face detection.'}


def export_frame(source,output,start=1):
    destination(output,source);info=probe(source)
    if not math.isfinite(start) or not 0<=start<info.duration:raise ValueError('frame time outside source')
    if not str(output).lower().endswith('.png'):raise ValueError('frame export requires PNG output')
    run_ffmpeg(['-ss',start,'-i',source,'-frames:v',1,output])
    return {'tool':'export-frame','source_time':start,'width':info.width,'height':info.height,'review':'First decoded frame at requested time, subject to source frame granularity. Original resolution, no overlays.'}
