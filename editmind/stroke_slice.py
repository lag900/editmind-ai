"""Supplied vector stroke reveal and delayed time-slice panels."""
import math
from pathlib import Path
import tempfile
from .media import probe
from .toolkit import destination,run_ffmpeg


def apply(name,source,output,start,duration,points=None,delay=.3):
    destination(output,source);info=probe(source)
    from .display_geometry import dimensions
    w,h=dimensions(info,info.width*4,info.height*4,upscale=False)
    if not all(math.isfinite(v) for v in [start,duration]) or start<0 or duration<.3 or start+duration>info.duration:
        raise ValueError('stroke/slice interval outside source; duration at least .3s')
    end=start+duration
    if name=='stroke-reveal':
        from PIL import Image,ImageDraw
        points=points or [[.1,.8],[.3,.6],[.5,.7],[.7,.4]]
        if not isinstance(points,list) or not 2<=len(points)<=12:raise ValueError('supply2-12 normalized points')
        if any(not isinstance(p,(list,tuple)) or len(p)!=2 or not all(isinstance(v,(int,float)) and math.isfinite(v) and 0<=v<=1 for v in p) for p in points):
            raise ValueError('points must be normalized X/Y pairs')
        coords=[(round(x*(w-1)),round(y*(h-1))) for x,y in points]
        lengths=[math.hypot(b[0]-a[0],b[1]-a[1]) for a,b in zip(coords,coords[1:])];total=sum(lengths)
        if total<8:raise ValueError('stroke must span at least8pixels')
        # Tight scratch canvas, capped at 1920px longest edge. Output placement
        # remains source-relative; this bounds each RGBA allocation, not FFmpeg RAM.
        line=max(3,round(h*.008));margin=line*2
        ox=max(0,min(x for x,y in coords)-margin);oy=max(0,min(y for x,y in coords)-margin)
        bw=min(w,max(x for x,y in coords)+margin+1)-ox;bh=min(h,max(y for x,y in coords)+margin+1)-oy
        scale=min(1,1920/max(bw,bh));sw=max(1,round(bw*scale));sh=max(1,round(bh*scale))
        coords=[((x-ox)*scale,(y-oy)*scale) for x,y in coords]
        lengths=[math.hypot(b[0]-a[0],b[1]-a[1]) for a,b in zip(coords,coords[1:])];total=sum(lengths)
        scratch_bytes=0
        with tempfile.TemporaryDirectory(prefix='editmind-stroke-') as work:
            work=Path(work);frames=24
            for i in range(frames):
                image=Image.new('RGBA',(sw,sh));draw=ImageDraw.Draw(image);remaining=total*i/(frames-1)
                for a,b,length in zip(coords,coords[1:],lengths):
                    if remaining<=0:break
                    fraction=min(1,remaining/max(length,.001));tip=(a[0]+(b[0]-a[0])*fraction,a[1]+(b[1]-a[1])*fraction)
                    draw.line([a,tip],fill=(128,225,208,255),width=max(1,round(line*scale)));remaining-=length
                frame=work/f'{i:03d}.png';image.save(frame);scratch_bytes+=frame.stat().st_size
            # Reveal during first60percent, hold last frame until interval end.
            rate=frames/(duration*.6)
            f=(f'[1:v]scale={bw}:{bh},format=rgba,setpts=PTS-STARTPTS+{start}/TB[stroke];'
               f"[0:v]scale={w}:{h},setsar=1[src];[src][stroke]overlay=x={ox}:y={oy}:eof_action=repeat:enable='between(t,{start},{end})'[v]")
            run_ffmpeg(['-i',source,'-framerate',rate,'-i',work/'%03d.png','-filter_complex',f,'-map','[v]','-map','0:a?',
                        '-t',info.duration,'-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy',output])
        review='Supplied polyline is drawn in point order,24 reveal steps then hold. Fixed picture coordinates, no handwriting recognition or tracking.'
    elif name=='time-slice':
        if not math.isfinite(delay) or not .05<=delay<=1 or start<delay*2:raise ValueError('delay .05-1s; start must allow two delays of source history')
        third=w//6*2;last=w-third*2
        # Delayed middle/right strips sample earlier source time, not repeated audio.
        f=(f'[0:v]scale={w}:{h},setsar=1,split=4[base][left][middle][right];'
           f'[left]crop={third}:{h}:0:0[l];'
           f'[middle]setpts=PTS+{delay}/TB,crop={third}:{h}:{third}:0[m];'
           f'[right]setpts=PTS+{delay*2}/TB,crop={last}:{h}:{third*2}:0[r];'
           '[l][m][r]hstack=inputs=3[panels];'
           f"[base][panels]overlay=enable='between(t,{start},{end})':eof_action=pass[v]")
        run_ffmpeg(['-i',source,'-filter_complex',f,'-map','[v]','-map','0:a?','-t',info.duration,
                    '-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy',output])
        review=f'Three vertical strips show current, {delay:g}s earlier and {delay*2:g}s earlier picture. Breaks temporal/face continuity. Original audio, not lip-synced to delayed strips.'
    else:raise ValueError('unknown graphic/time composition')
    return {'scratch':{'canvas':[sw,sh],'single_rgba_bytes':sw*sh*4,'png_bytes':scratch_bytes} if name=='stroke-reveal' else None,'tool':name,'duration':probe(output).duration,'audio':'source0 copied, no sound added','review':review}
