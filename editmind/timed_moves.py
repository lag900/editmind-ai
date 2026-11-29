"""Local retiming and synthesized impact audio. No downloaded media."""
import math
import tempfile
import wave
from pathlib import Path
import numpy as np
from .media import probe
from .toolkit import destination, run_ffmpeg


def apply_timed(name, source, output, start, duration, intensity=1):
    if name not in ('speed-ramp','impact-sfx'):raise ValueError('unknown timed move')
    destination(output,source)
    info=probe(source)
    if not all(math.isfinite(x) for x in (start,duration,intensity)):raise ValueError('finite values required')
    if start<0 or duration<.3 or start+duration>info.duration:raise ValueError('interval outside source or shorter than .3s')
    if not .25<=intensity<=2:raise ValueError('intensity must be .25 to 2')
    if name=='speed-ramp':
        # Nine explicit rate steps. Both audio and picture use the same boundaries.
        speeds=[1+(s-1)*intensity for s in (1,1.25,1.5,2,2.5,2,1.5,1.25,1)]
        edges=[start+i*duration/9 for i in range(10)]
        segments=([(0,start,1)] if start>0 else [])+[(edges[i],edges[i+1],s) for i,s in enumerate(speeds)]+([(start+duration,info.duration,1)] if start+duration<info.duration else [])
        n=len(segments)
        mapped='0';offsets=[];elapsed=0
        for a,b,speed in segments:
            offsets.append(elapsed);elapsed+=(b-a)/speed
        for (a,b,speed),offset in reversed(list(zip(segments,offsets))):
            mapped=f'if(lt(T,{b}),{offset}+(T-{a})/{speed},{mapped})'
        f=[f"[0:v]setpts='({mapped})/TB',fps=30:round=near[v]"]
        if info.has_audio:
            f.append(f'[0:a]asplit={n}'+''.join(f'[sa{i}]' for i in range(n)))
            for i,(a,b,speed) in enumerate(segments):
                tempos=[];rate=speed
                while rate>2:tempos.append('atempo=2');rate/=2
                tempos.append(f'atempo={rate}')
                f.append(f'[sa{i}]atrim=start={a}:end={b},asetpts=PTS-STARTPTS,'+','.join(tempos)+f',apad,atrim=duration={(b-a)/speed}[a{i}]')
            f.append(''.join(f'[a{i}]' for i in range(n))+f'concat=n={n}:v=0:a=1[a]')
        run_ffmpeg(['-i',source,'-filter_complex',';'.join(f),'-map','[v]',*(['-map','[a]','-c:a','aac'] if info.has_audio else []),'-r','30','-c:v','libx264','-preset','veryfast','-crf','19','-movflags','+faststart',output])
        return {'tool':name,'duration':probe(output).duration,'expected_duration':sum((b-a)/s for a,b,s in segments),'rate_steps':speeds,'audio':'pitch-preserved stepped retiming' if info.has_audio else 'none','review':'Nine rate steps, not optical flow. Changes speech pacing; manual B-roll use preferred.'}
    # The transient lands at the maximum of the zoom pulse.
    peak=start+duration/2
    sr=48000
    sound_duration=min(duration/2+.45,info.duration-start)
    n=round(sound_duration*sr);t=start+np.arange(n)/sr
    rng=np.random.default_rng(471)
    noise=rng.standard_normal(n)
    noise=np.convolve(noise,np.ones(9)/9,mode='same')
    pre=np.clip((t-start)/(duration/2),0,1)**2*(t<peak)
    post=np.exp(-np.maximum(0,t-peak)/.07)*(t>=peak)*(t<peak+.45)
    signal=(.16*pre*noise+.22*post*np.sin(2*np.pi*(85*(t-peak)+30*(t-peak)**2)))*intensity
    with tempfile.TemporaryDirectory(prefix='editmind-sfx-') as temp:
        wav=Path(temp)/'original-impact.wav'
        with wave.open(str(wav),'wb') as out:
            out.setnchannels(1);out.setsampwidth(2);out.setframerate(sr);out.writeframes((np.clip(signal,-.9,.9)*32767).astype('<i2').tobytes())
        z=f"1+if(between(on/30,{start},{start+duration}),{.12*intensity}*pow(sin(PI*(on/30-{start})/{duration}),2),0)"
        f=[f"[0:v]fps=30,zoompan=z='{z}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s={info.width}x{info.height}:fps=30[v]"]
        f.append(f'[1:a]adelay={round(start*1000)}:all=1,apad,atrim=duration={info.duration}[sfx]')
        if info.has_audio:
            f.extend([f"[0:a]volume=0.85:enable='between(t,{start},{peak+.45})'[speech]",'[speech][sfx]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95:level=false:latency=1[a]'])
        else:f.append('[sfx]alimiter=limit=0.95:level=false:latency=1[a]')
        run_ffmpeg(['-i',source,'-i',wav,'-filter_complex',';'.join(f),'-map','[v]','-map','[a]','-t',info.duration,'-c:v','libx264','-preset','veryfast','-crf','19','-c:a','aac','-movflags','+faststart',output])
    return {'tool':name,'duration':probe(output).duration,'impact_time':peak,'audio':'Locally synthesized noise sweep + bass hit, source gently ducked, peak limited; no music','review':'Zoom crops up to24percent at max intensity. Manual timing, not automatic beat detection.'}
