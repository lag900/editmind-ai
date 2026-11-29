"""Supplied-label callout. Fixed safe-area anchor, no inferred object tracking."""
import math
import tempfile
from pathlib import Path
from .media import probe
from .toolkit import destination,run_ffmpeg


def apply_callout(source,output,start,duration,title,placement="lower-left"):
    destination(output,source);info=probe(source);w,h=info.width,info.height
    if not all(math.isfinite(v) for v in (start,duration)) or start<0 or duration<.6 or start+duration>info.duration:raise ValueError('callout interval outside source or shorter than .6s')
    if not title or len(title)>32 or '\n' in title:raise ValueError('supply a single-line label of1-32characters')
    from .toolkit_font import toolkit_font
    font=toolkit_font()
    # A lower-left anchor/leader with no crop or claim of tracking the subject.
    end=start+duration;en=f'between(t,{start},{end})'
    if placement not in ['lower-left','lower-right']:raise ValueError('callout placement must be lower-left or lower-right')
    x=round(w*.06) if placement=='lower-left' else round(w*.45);y=round(h*.7);size=max(12,round(h*.028));boxw=round(w*.43)
    with tempfile.TemporaryDirectory(prefix='editmind-callout-') as temp:
        text=Path(temp)/'label.txt';text.write_text(title)
        f=(f"drawbox=x={x}:y={y}:w=10:h=10:color=0x80e1d0:t=fill:enable='{en}',"
           f"drawbox=x={x+10}:y={y+4}:w={round(w*.06)}:h=2:color=0x80e1d0:t=fill:enable='{en}',"
           f"drawbox=x={x+round(w*.06)}:y={y+4}:w=2:h={round(h*.1)}:color=0x80e1d0:t=fill:enable='{en}',"
           f"drawbox=x={x+round(w*.06)}:y={y+round(h*.1)}:w={boxw}:h={size*3}:color=0x101f2d@0.9:t=fill:enable='{en}',"
           f"drawtext=fontfile='{font}':textfile='{text}':expansion=none:fontsize={size}:fontcolor=white:"
           f"x='{x+round(w*.06)+10}+25*pow(max(0,1-(t-{start})/.25),3)':y={y+round(h*.1)+size*.7}:"
           f"alpha='min(1,(t-{start})/.2)*min(1,({end}-t)/.2)':enable='{en}'")
        run_ffmpeg(['-i',source,'-vf',f,'-map','0:v','-map','0:a?','-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy',output])
    return {'tool':'callout','duration':probe(output).duration,'audio':'source copied, no sound added','review':'Selected lower-side graphic anchor, not object tracking. Supplied label, not captions. Inspect placement.'}
