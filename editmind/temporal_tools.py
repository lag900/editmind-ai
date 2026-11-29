"""Local freeze insert and measured shot-change analysis."""
import json
import math
from pathlib import Path
import numpy as np
import subprocess
from .media import probe
from .toolkit import destination,run_ffmpeg,staged_output


def freeze(source,output,start=1,duration=1):
    destination(output,source);info=probe(source)
    if not all(math.isfinite(x) for x in (start,duration)) or not 0<start<info.duration-.1 or not .1<=duration<=10:raise ValueError('freeze needs interior source time and .1-10s hold')
    # Hold the last decoded frame before the cut, then resume untouched source time.
    f=[f'[0:v]split=2[x][y];[x]trim=end={start},setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop_duration={duration}[a];[y]trim=start={start},setpts=PTS-STARTPTS[b];[a][b]concat=n=2:v=1:a=0,fps=30[v]']
    if info.has_audio:
        f.extend([f'[0:a]asplit=2[ax][ay];[ax]atrim=end={start},asetpts=PTS-STARTPTS[ap];[ay]atrim=start={start},asetpts=PTS-STARTPTS[aq]',f'anullsrc=r=48000:cl=stereo,atrim=duration={duration}[silence]','[ap][silence][aq]concat=n=3:v=0:a=1[audio]'])
    run_ffmpeg(['-i',source,'-filter_complex',';'.join(f),'-map','[v]',*(['-map','[audio]','-c:a','aac'] if info.has_audio else []),'-c:v','libx264','-preset','veryfast','-crf','19','-movflags','+faststart',output])
    return {'tool':'freeze-frame','duration':probe(output).duration,'expected_duration':info.duration+duration,'hold_at_source':start,'hold_seconds':duration,'audio':'silent inserted hold, source resumes afterward' if info.has_audio else 'none','review':'Uses last frame before cut; manual timing, no automatic face selection.'}


def shot_changes(source,output,threshold=.20):
    destination(output,source)
    if not math.isfinite(threshold) or not .02<=threshold<=1:raise ValueError('threshold must be .02 to 1')
    # Sample at 5fps. Mean luma difference is simple and auditable, not scene semantics.
    proc=subprocess.Popen(['ffmpeg','-v','error','-i',source,'-vf','fps=5,scale=160:90,format=gray','-f','rawvideo','-'],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    candidates=[];previous=None;index=0
    try:
        while True:
            raw=proc.stdout.read(160*90)
            if not raw:break
            if len(raw)!=160*90:raise ValueError('incomplete decoded frame')
            frame=np.frombuffer(raw,np.uint8).astype(np.float32)
            if previous is not None:
                score=float(np.mean(np.abs(frame-previous))/255);t=index/5
                if score>=threshold and (not candidates or t-candidates[-1]['time']>=.4):
                    candidates.append({'time':round(t,2),'score':round(score,4)})
            previous=frame;index+=1
        if proc.wait()!=0:raise ValueError('image-change decode failed')
    finally:
        proc.stdout.close();proc.stderr.close()
        if proc.poll() is None:proc.kill();proc.wait()
    if index<2:raise ValueError('clip too short for analysis')
    result={'tool':'shot-changes','sample_fps':5,'threshold':threshold,'candidates':candidates,'count':len(candidates),'source_duration':probe(source).duration,'review':'Mean luma change, not semantic scene detection. Fast motion/flashes can trigger; cuts can be missed. Does not cut footage.'}
    with staged_output(output) as stage:Path(stage).write_text(json.dumps(result,indent=2))
    return result


def excerpt(source,output,start=0,duration=2,reverse=False):
    destination(output,source);info=probe(source)
    if not all(math.isfinite(x) for x in (start,duration)) or start<0 or duration<.1 or start+duration>info.duration+.001:raise ValueError('excerpt outside source')
    if reverse and (duration>8 or info.width*info.height*30*duration*4>512*1024**2):
        raise ValueError('reverse limited to8s and512MiB estimated frame buffer; shorten or downscale first')
    # Input seek decodes up to exact requested frame boundary during re-encoding.
    args=['-ss',start,'-t',duration,'-i',source]
    if reverse:args+=['-vf','fps=30,reverse','-an']
    else:args+=['-map','0:v','-map','0:a?','-c:a','aac']
    run_ffmpeg([*args,'-c:v','libx264','-preset','veryfast','-crf','19','-movflags','+faststart',output])
    return {'tool':'reverse-excerpt' if reverse else 'extract-clip','source_start':start,'source_end':start+duration,'duration':probe(output).duration,'audio':'muted intentionally for reverse' if reverse else 'source excerpt re-encoded','review':'Frame-boundary accurate re-encode, not keyframe-only copy. Reverse changes temporal meaning; no dialogue-audio preservation.' if reverse else 'Selected source range, no captions or reframing.'}


def replay(source,output,start=0,duration=2):
    destination(output,source);info=probe(source)
    if not all(math.isfinite(v) for v in (start,duration)) or start<0 or duration<.2 or start+duration>info.duration:raise ValueError('replay range outside source')
    # Repeat only the selected excerpt, not the full source. Audio repeats too.
    f=[f'[0:v]trim=start={start}:duration={duration},setpts=PTS-STARTPTS,split=2[v0][v1]']
    if info.has_audio:
        f.append(f'[0:a]atrim=start={start}:duration={duration},asetpts=PTS-STARTPTS,asplit=2[a0][a1]')
        f.append('[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]')
    else:f.append('[v0][v1]concat=n=2:v=1:a=0[v]')
    run_ffmpeg(['-i',source,'-filter_complex',';'.join(f),'-map','[v]',*(['-map','[a]','-c:a','aac'] if info.has_audio else []),'-c:v','libx264','-preset','veryfast','-crf','19','-movflags','+faststart',output])
    return {'tool':'instant-replay','duration':probe(output).duration,'source_range':[start,start+duration],'repeat_count':2,'replay_boundary':duration,'audio':'Selected source audio repeats twice, hard boundary; no added sound' if info.has_audio else 'none','review':'Explicit replay export, changes chronological meaning. No automatic captions or replay label burned in.'}
