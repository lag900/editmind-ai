"""Fixed-purpose delivery layouts and clip-edge fades, no automatic framing."""
from .media import probe
from .toolkit import destination,run_ffmpeg


def apply(name,source,output):
    destination(output,source);info=probe(source)
    if not info.has_video:raise ValueError('source must contain video')
    if name=='portrait-backdrop':
        from .display_geometry import dimensions
        bw,bh=dimensions(info,720,1280,cover=True);fw,fh=dimensions(info,720,1280)
        vf=(f'[0:v]split=2[back][front];[back]scale={bw}:{bh},setsar=1,'
            f'crop=720:1280,boxblur=20:2[blur];[front]scale={fw}:{fh},'
            'setsar=1[fit];[blur][fit]overlay=(W-w)/2:(H-h)/2,setsar=1[v]')
        run_ffmpeg(['-i',source,'-filter_complex',vf,'-map','[v]','-map','0:a?',
                    '-c:v','libx264','-preset','veryfast','-crf','20','-c:a','copy','-t',info.duration,output])
        review='720x1280 portrait canvas. Whole foreground fits centrally; enlarged/cropped duplicate fills blurred background. No subject tracking, face-safe padding or platform-safe-area guarantee.'
    elif name=='fade-edges':
        seconds=min(.4,info.duration/3)
        if seconds<.03:raise ValueError('clip too short for edge fades')
        finish=info.duration-seconds
        args=['-i',source,'-vf',f'fade=t=in:st=0:d={seconds},fade=t=out:st={finish}:d={seconds}',
              '-map','0:v:0','-map','0:a?','-c:v','libx264','-preset','veryfast','-crf','19']
        if info.has_audio:args+=['-af',f'afade=t=in:st=0:d={seconds},afade=t=out:st={finish}:d={seconds}','-c:a','aac']
        run_ffmpeg([*args,'-t',info.duration,output])
        review=f'Fade to/from black and silence over{seconds:.3f}s at clip edges. No timing shift. Can hide/cut off edge speech; inspect before sharing. Not an audio repair.'
    else:raise ValueError('unknown delivery action')
    return {'tool':name,'duration':probe(output).duration,'review':review,'audio':'source unchanged' if name=='portrait-backdrop' else 'edge gain fades, re-encoded when present'}
