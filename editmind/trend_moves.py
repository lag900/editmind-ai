"""Talking-head trend recipes: hard jump-cut punch-in and an audio visualiser strip."""
import math
import tempfile
from pathlib import Path
from .media import probe
from .ffutil import ffpath,write_cmds
from .toolkit import destination,run_ffmpeg

FPS=30


def _check(source,start,duration,intensity,need_audio):
    info=probe(source)
    if need_audio and not info.has_audio:raise ValueError('source audio required')
    if not all(math.isfinite(x) for x in [start,duration,intensity]) or start<0 or not .2<=duration<=30 or start+duration>info.duration+.001:
        raise ValueError('interval outside source; duration .2-30s')
    if not .25<=intensity<=2:raise ValueError('intensity must be .25 to 2')
    return info


def jump_punch(source,output,start,duration,intensity=1):
    """Hard (uneased) crop-in for the interval, the framing change of a jump cut. No frames are removed."""
    destination(output,source);info=_check(source,start,duration,intensity,False)
    from .display_geometry import frame_size
    w,h=frame_size(info);z=1+.15*intensity
    cw=max(2,int(w/z/2)*2);ch=max(2,int(h/z/2)*2)
    with tempfile.TemporaryDirectory(prefix='editmind-jump-') as work:
        cmds=Path(work)/'j.txt'
        write_cmds(cmds,f'{start:.6f} crop@j w {cw}; {start:.6f} crop@j h {ch};\n{start+duration:.6f} crop@j w {w}; {start+duration:.6f} crop@j h {h};\n')
        vf=f"fps={FPS},sendcmd=f='{ffpath(cmds)}',crop@j=w={w}:h={h}:x=(in_w-out_w)/2:y=(in_h-out_h)/2,scale={w}:{h}:flags=bicubic"
        run_ffmpeg(['-i',source,'-vf',vf,'-map','0:v:0','-map','0:a?','-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy','-t',info.duration,output])
    return {'tool':'jump-punch','output':output,'duration':probe(output).duration,'crop':f'{round((z-1)*100)}percent hard center enlargement, no easing, audio unchanged',
            'review':'Framing change only: no footage is removed, so it is not a real jump cut. Crops edges; coded frame only, rotated or anamorphic input not audited.'}


def audio_visualizer(source,output,start,duration,intensity=1):
    """Centre-line waveform strip drawn from the clip's own audio, screen-blended along the bottom."""
    destination(output,source);info=_check(source,start,duration,intensity,True)
    from .display_geometry import frame_size
    w,h=frame_size(info);sh=max(8,int(h*.12*intensity)//2*2)
    fc=(f"[0:a]aformat=channel_layouts=mono,dynaudnorm=f=200:g=11,showwaves=s={w}x{sh}:mode=cline:rate={FPS}:colors=white:scale=sqrt,"
        f"format=gbrp,pad={w}:{h}:0:{h-sh-int(h*.04)}:black,format=gbrp[w];"
        f"[0:v]fps={FPS},format=gbrp[v];[v][w]blend=all_mode=screen:enable='between(t,{start:.3f},{start+duration:.3f})',format=yuv420p[o]")
    run_ffmpeg(['-i',source,'-filter_complex',fc,'-map','[o]','-map','0:a','-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy','-t',info.duration,output])
    return {'tool':'audio-visualizer','output':output,'duration':probe(output).duration,'audio':'source copied unchanged',
            'review':'White waveform strip from the first audio stream (what the clip actually contains, including noise). Screen-blended along the bottom, so bright backgrounds hide it. Display level is normalised (dynaudnorm) so quiet clips still show; this does not change the output audio. Not beat or speech detection.'}


def _fit(info,maxw,maxh):
    from .display_geometry import dimensions
    return dimensions(info,maxw,maxh)


def reaction_split(source,output,second,start=0,duration=0,intensity=1):
    """Two clips stacked (first on top) with a white divider, the usual reaction layout. Audio is both clips mixed."""
    if not second:raise ValueError('second source required')
    destination(output,source,second);info=probe(source);other=probe(second)
    if not info.has_audio or not other.has_audio:raise ValueError('both clips need audio: both are mixed')
    from .display_geometry import dimensions
    w,h=dimensions(info,info.width*4,info.height*4,upscale=False);w=max(4,w//2*2);h=max(4,h//2*2)
    aw,ah=dimensions(info,w,h);bw,bh=dimensions(other,w,h)
    fc=(f'[0:v]fps={FPS},settb=AVTB,setpts=PTS-STARTPTS,scale={aw}:{ah},setsar=1,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2[a];'
        f'[1:v]fps={FPS},settb=AVTB,setpts=PTS-STARTPTS,scale={bw}:{bh},setsar=1,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2[b];'
        f'color=c=white:s={w}x4:r={FPS}[d];[a][d][b]vstack=inputs=3:shortest=1,format=yuv420p[v];'
        '[0:a]aresample=48000,asetpts=PTS-STARTPTS[x];[1:a]aresample=48000,asetpts=PTS-STARTPTS[y];'
        '[x][y]amix=inputs=2:duration=shortest:normalize=0,alimiter=limit=0.95[au]')
    dur=min(info.duration,other.duration)
    run_ffmpeg(['-i',source,'-i',second,'-filter_complex',fc,'-map','[v]','-map','[au]','-c:v','libx264','-preset','veryfast','-crf','19','-c:a','aac','-t',dur,output])
    return {'tool':'reaction-split','output':output,'duration':probe(output).duration,
            'audio':'both clips summed at full level, then limited at -0.4 dBFS. No ducking, no choice of one source.',
            'review':'Stacked layout (first clip on top, second below, 4px white divider), canvas twice the first clip height. Each clip is fitted, not cropped, so a clip with another aspect gets bars. Output stops at the shorter clip: joining 5s to 3s gives 3s. Both voices play at once.'}


def pip_frame(source,output,second,start=0,duration=2,intensity=1,placement=None):
    """Second clip as a bordered, shadowed inset for the whole interval. Audio from the first clip only."""
    if not second:raise ValueError('second source required')
    destination(output,source,second);info=_check(source,start,duration,intensity,False);other=probe(second)
    if other.duration+.001<duration:raise ValueError('second source shorter than the interval')
    placement=placement or 'lower-right'
    if placement not in ['lower-left','lower-right','upper-left','upper-right']:raise ValueError('invalid placement')
    from .display_geometry import dimensions
    w,h=dimensions(info,info.width*4,info.height*4,upscale=False)
    mw=max(8,round(w*.30)//2*2);mh=max(8,round(h*.30)//2*2);fw,fh=dimensions(other,mw,mh);b=max(2,round(w*.006))//2*2
    tw,th=fw+2*b,fh+2*b;m=round(w*.04)
    x=m if placement.endswith('left') else w-tw-m;y=round(h*.05) if placement.startswith('upper') else h-th-round(h*.05)
    sh=max(4,round(w*.012))//2*2
    fc=(f"[0:v]fps={FPS},scale={w}:{h},setsar=1,format=yuv420p[base];"
        f"[1:v]trim=duration={duration},setpts=PTS-STARTPTS+{start}/TB,scale={fw}:{fh},setsar=1,pad={tw}:{th}:{b}:{b}:white,format=yuva420p[pip];"
        f"[pip]split[p1][p2];[p1]colorchannelmixer=rr=0:gg=0:bb=0:aa=.5,boxblur={sh}:2[shadow];"
        f"[base][shadow]overlay=x={x+sh//2}:y={y+sh//2}:eof_action=pass:enable='between(t,{start:.3f},{start+duration:.3f})'[s1];"
        f"[s1][p2]overlay=x={x}:y={y}:eof_action=pass:enable='between(t,{start:.3f},{start+duration:.3f})'[v]")
    run_ffmpeg(['-i',source,'-i',second,'-filter_complex',fc,'-map','[v]','-map','0:a?','-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy','-t',info.duration,output])
    return {'tool':'pip-frame','output':output,'duration':probe(output).duration,'audio':'first clip copied, second clip silent',
            'review':'Static 30% inset with a white border and soft shadow, no animation, no tracking or masking. It covers part of the picture. The second clip plays from its start at the interval start.'}
