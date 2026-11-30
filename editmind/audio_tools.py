"""Manual audio gain dip and bounded review waveform, no speech analysis."""
import math
from pathlib import Path
import tempfile
from .media import probe
from .toolkit import destination,run_ffmpeg


def duck(source,output,start,duration,intensity=1):
    destination(output,source);info=probe(source)
    if not info.has_audio:raise ValueError('source audio required')
    if not all(math.isfinite(x) for x in [start,duration,intensity]) or start<0 or duration<.3 or start+duration>info.duration:
        raise ValueError('audio duck interval outside source; duration at least .3s')
    if not .25<=intensity<=2:raise ValueError('intensity must be .25 to 2')
    gain=max(.1,1-.65*intensity);ramp=min(.15,duration/3);end=start+duration
    expr=f'1-(1-{gain})*max(0,min(1,min((t-{start})/{ramp},({end}-t)/{ramp})))'
    run_ffmpeg(['-i',source,'-map','0:v:0','-map','0:a:0','-c:v','copy','-af',f"volume='{expr}':eval=frame",'-c:a','aac','-t',info.duration,output])
    return {'tool':'audio-duck','duration':probe(output).duration,'gain_floor':gain,'ramp_seconds':ramp,
            'review':'Manual gain dip of first audio stream, video copied. No speech detection, mixing, noise removal or automatic music ducking. Other audio streams omitted.'}


def phone_filter(source,output,start,duration):
    destination(output,source);info=probe(source)
    if not info.has_audio:raise ValueError('source audio required')
    if not all(math.isfinite(x) for x in [start,duration]) or start<0 or duration<.3 or start+duration>info.duration:
        raise ValueError('phone filter interval outside source; duration at least .3s')
    end=start+duration;ramp=min(.1,duration/3)
    env=f'max(0,min(1,min((t-{start})/{ramp},({end}-t)/{ramp})))'
    f=(f"[0:a:0]asplit=2[dry][wet];[wet]highpass=f=400:poles=2,lowpass=f=3200:poles=2,volume='{env}':eval=frame[w];"
       f"[dry]volume='1-{env}':eval=frame[d];[d][w]amix=inputs=2:normalize=0:duration=first[a]")
    run_ffmpeg(['-i',source,'-filter_complex',f,'-map','0:v:0','-map','[a]','-c:v','copy','-c:a','aac','-t',info.duration,output])
    return {'tool':'phone-filter','duration':probe(output).duration,'ramp_seconds':ramp,
            'review':'Telephone-band filter (400-3200 Hz) crossfaded over the interval, first audio stream only, video copied. Thins the voice on purpose; not noise removal or speech-aware.'}


def waveform(source,output):
    destination(output,source);info=probe(source)
    if Path(output).suffix.lower()!='.png':raise ValueError('waveform output must be PNG')
    if not info.has_audio:raise ValueError('source audio required')
    if info.duration>600:raise ValueError('waveform limited to10minutes; extract a shorter range')
    from PIL import Image,ImageDraw,ImageFont
    from .toolkit import staged_output
    with tempfile.TemporaryDirectory(prefix='editmind-wave-') as work:
        raw=Path(work)/'wave.png'
        run_ffmpeg(['-i',source,'-filter_complex','[0:a:0]aformat=channel_layouts=mono,showwavespic=s=1500x280:colors=0x80e1d0:filter=peak:draw=full[v]',
                    '-map','[v]','-frames:v','1',raw])
        canvas=Image.new('RGB',(1600,450),'#101820');draw=ImageDraw.Draw(canvas)
        font_path=Path(__file__).resolve().parent.parent/'third_party/cairo/Cairo.ttf'
        font=ImageFont.truetype(str(font_path),20)
        draw.text((50,12),'Audio waveform | first audio stream, mono mix | peak envelope',font=font,fill='white')
        picture=Image.open(raw).convert('RGBA');canvas.paste(picture,(50,65),picture)
        draw.line((50,345,1550,345),fill='#a7b7c6',width=2)
        for i in range(6):
            x=50+300*i;draw.line((x,345,x,355),fill='white',width=2)
            label=f'{info.duration*i/5:.2f}s';box=draw.textbbox((0,0),label,font=font);w=box[2]-box[0]
            draw.text((max(8,min(1590-w,x-w/2)),358),label,font=font,fill='white')
        draw.text((50,392),'Amplitude only. Not a speech, silence-safety or loudness assessment.',font=font,fill='#a7b7c6')
        with staged_output(output) as stage:canvas.save(stage,format='PNG')
    return {'tool':'audio-waveform','duration':info.duration,'review':'Peak envelope of first audio stream downmixed to mono. Opposite-phase channels can cancel; no speech or silence-safety inference. Maximum10minutes.'}
