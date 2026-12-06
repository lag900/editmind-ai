"""One-action local editing toolkit. Run: python -m editmind.toolkit --help."""
from __future__ import annotations
from contextlib import contextmanager
import tempfile
import argparse
import json
import math
import os
import subprocess
from pathlib import Path
from .media import probe
from .hyperframes_backend import _distinct

# Distinct FFmpeg xfade algorithms, not claimed as original authored shaders.
TRANSITIONS = {
 'crossfade':'fade', 'wipe':'wipeleft', 'slide':'slideleft',
 'squeeze':'squeezeh', 'grayscale-fade':'fadegrays', 'distance':'distance',
 'dip-black':'fadeblack', 'flash-white':'fadewhite', 'radial':'radial',
 'smooth-push':'smoothleft', 'iris-open':'circleopen', 'iris-close':'circleclose',
 'vertical-open':'vertopen', 'horizontal-open':'horzopen', 'dissolve':'dissolve',
 'pixelate':'pixelize', 'diagonal':'diagtl', 'slices':'hlslice',
 'blur':'hblur', 'wind':'hlwind',
 'zoom-in':'zoomin', 'circle-crop':'circlecrop', 'rect-crop':'rectcrop', 'cover':'coverleft', 'reveal':'revealup',
}


MODERN_TRANSITIONS = {'luma-reveal':'Reveal ordered by supplied static grayscale image','zoom-through':'Eased center zoom with hard source swap at peak','tile-reveal':'Twelve staggered tiles reveal incoming source','whip-pan': 'Slide with brief box-blur window, not optical motion blur',
 'clock-wipe':'Clockwise angular sweep from top reveals incoming source','wavy-wipe':'Left-to-right reveal with a sine-wavy edge',
 'diamond-iris':'Diamond-shaped iris opens from center','glitch-blocks':'Sixteen-by-nine blocks swap in pseudo-random order','checker-flip':'Checkerboard cells swap in two staggered phases',
 'spiral-wipe':'Spiral sweep combining angle and radius','zigzag-wipe':'Left-to-right reveal with a triangle-wave edge','bar-slide':'Eight horizontal bars reveal from alternating sides','ring-steps':'Eight concentric rings reveal outward in steps'}
EXPR_TRANSITIONS={
 'clock-wipe':"if(lt(mod(atan2(X-W/2,H/2-Y)/(2*PI)+1,1),1-P),B,A)",
 'wavy-wipe':"if(lt(X/W,(1-P)*1.2-0.1+0.05*sin(Y/H*18)),B,A)",
 'diamond-iris':"if(lt(abs(X-W/2)/W+abs(Y-H/2)/H,(1-P)*1.02),B,A)",
 'glitch-blocks':"if(gt((1-P)*1.06,mod(floor(X/W*16)*7+floor(Y/H*9)*13+floor(X/W*16)*floor(Y/H*9)*5,17)/17),B,A)",
 'checker-flip':"if(eq(mod(floor(X/W*8)+floor(Y/H*6),2),0),if(gt(1-P,0.3),B,A),if(gt(1-P,0.7),B,A))",
 'spiral-wipe':"if(lt(mod(atan2(X-W/2,H/2-Y)/(2*PI)+1+1.5*hypot(X-W/2,Y-H/2)/hypot(W/2,H/2),1),(1-P)*1.001),B,A)",
 'zigzag-wipe':"if(lt(X/W,(1-P)*1.3-0.15+0.15*abs(mod(Y/H*8,2)-1)),B,A)",
 'bar-slide':"if(eq(mod(floor(Y/H*8),2),0),if(lt(X/W,(1-P)*1.02),B,A),if(lt((W-X)/W,(1-P)*1.02),B,A))",
 'ring-steps':"if(gt((1-P)*1.05,floor(hypot((X-W/2)/W,(Y-H/2)/H)*14)/7*0.8),B,A)"}


def catalog():
    from .modern_moves import MOVES
    return {'tools':[
      {'id':'mute-audio','label':'Remove all audio, copy video'},
      {'id':'export-gif','label':'Export short silent looping GIF'},
      {'id':'audio-waveform','label':'Export audio waveform review PNG'},
      {'id':'portrait-backdrop','label':'Portrait blurred-backdrop layout'},
      {'id':'fade-edges','label':'Fade clip picture and sound edges'},
      {'id':'logo-overlay','label':'Overlay supplied logo','note':'Local PNG/JPEG, fixed corner'},
      {'id':'export-frame','label':'Export still frame','note':'Full-resolution PNG'},
      {'id':'instant-replay','label':'Repeat selected excerpt','note':'Source audio repeats, not a full-source edit'},
      {'id':'extract-clip','label':'Extract source range','note':'Re-encoded precise range'},
      {'id':'reverse-excerpt','label':'Reverse short excerpt','note':'Muted, memory-bounded'},
      {'id':'freeze-frame','label':'Insert freeze-frame hold','note':'Silent hold, then source resumes'},
      {'id':'shot-changes','label':'Analyze image-change boundaries','note':'Writes JSON, does not cut footage'},
      {'id':'cut-gaps','label':'Cut silent gaps','presets':['natural','aggressive'],
       'note':'Both retain -60dB activity veto; noise may preserve every gap.'},
      {'id':'transition','label':'Join two clips with a transition','count':len(TRANSITIONS)+len(MODERN_TRANSITIONS),
       'engine':'FFmpeg xfade built-ins, not original authored effects'},
      {'id':'reactive-spiral','label':'Preset: loudness zoom into spiral wipe','note':'Two clips; first needs audio'},
      {'id':'reactive-glitch','label':'Preset: loudness split into glitch blocks','note':'Two clips; first needs audio'},
      {'id':'repair','label':'Gentle light and audio repair','note':'No cuts, crop or captions'},
      {'id':'extract-audio','label':'Extract WAV audio'},
      {'id':'fit-720p','label':'Fit to 720p without cropping'},
      {'id':'contact-sheet','label':'Create review contact sheet'}],
      'modern_moves':MOVES,'transitions':list(TRANSITIONS)+list(MODERN_TRANSITIONS),'planned_transition_target':200,
      'note':'Current implemented inventory only. No claim that 200 transitions work.'}


@contextmanager
def staged_output(output):
    """Same-filesystem staging and no-clobber publication."""
    out=Path(output);out.parent.mkdir(parents=True,exist_ok=True)
    if out.exists() or out.is_symlink():raise ValueError('existing output is protected')
    fd,name=tempfile.mkstemp(prefix='.'+out.stem+'.stage-',suffix=out.suffix,dir=out.parent)
    os.close(fd);stage=Path(name)
    try:
        yield str(stage)
        if not stage.is_file() or stage.stat().st_size==0:raise ValueError('empty staged output')
        try:os.link(stage,out)  # Atomic failure if another writer created the destination.
        except FileExistsError:raise
        except OSError:
            # No hard links (FAT/exFAT USB drives, some network shares): exclusive-create copy keeps no-clobber.
            import shutil
            with open(stage,'rb') as src,open(out,'xb') as dst:shutil.copyfileobj(src,dst)
    finally:stage.unlink(missing_ok=True)


def run_ffmpeg(args):
    args=list(map(str,args))
    with staged_output(args[-1]) as stage:
        subprocess.run(['ffmpeg','-v','error','-y',*args[:-1],stage],check=True,timeout=600)


def destination(output,*sources):
    _distinct(output,*sources)
    out=Path(output);out.parent.mkdir(parents=True,exist_ok=True)
    if out.exists() or out.is_symlink():raise ValueError('choose a new output; existing file is protected')
    return out


def cut_gaps(source,output,preset='natural'):
    from .smartcutx import analyze_and_plan,build_timeline
    from .render import render
    if preset not in ['natural','aggressive']:raise ValueError('unknown preset')
    destination(output,source)
    plan=analyze_and_plan(source,[],preset)
    timeline=build_timeline(source,plan)
    if not timeline.clips:raise ValueError('no non-silent content found; source preserved')
    if not plan['removals'] and Path(source).suffix.lower()==Path(output).suffix.lower():
        import shutil
        with staged_output(output) as stage:shutil.copyfile(source,stage)
        facts={'duration':probe(output).duration}
    else:
        with staged_output(output) as stage:facts=render(timeline,stage)
    report={'tool':'cut-gaps','preset':preset,'removed_seconds':plan['removed_seconds'],
            'cuts':plan['removals'],'activity_guard':plan['activity_guard'],
            'status':'trimmed' if plan['removals'] else 'unchanged_no_safe_gaps',
            'unchanged_payload':not plan['removals'] and Path(source).suffix.lower()==Path(output).suffix.lower(),
            'audio_diagnostics':plan['audio_diagnostics'],
            'source_duration':probe(source).duration,'output_duration':facts['duration'],
            'note':'No ASR used. Activity veto is conservative, not guaranteed speech recognition.'}
    Path(output+'.tool.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    return report


def transition(a,b,output,name='wipe',seconds=.4,a_start=0,b_start=0,length=2,width=1280,height=720,matte=None):
    destination(output,a,b,*([matte] if matte else []))
    if name not in TRANSITIONS and name not in MODERN_TRANSITIONS:raise ValueError('unknown transition')
    if not all(math.isfinite(x) for x in [seconds,length,a_start,b_start]):raise ValueError('finite times required')
    if not 0<seconds<length:raise ValueError('transition must be shorter than clip length')
    for src,start in [(a,a_start),(b,b_start)]:
        if start<0 or start+length>probe(src).duration+.05:raise ValueError('requested range outside clip')
    if name=='luma-reveal':
        from .luma_join import render
        return render(a,b,output,matte,seconds,a_start,b_start,length,width,height)
    filt=[]
    from .display_geometry import dimensions
    for i,src in enumerate([a,b]):
        fw,fh=dimensions(probe(src),width,height)
        filt.append(f'[{i}:v]scale={fw}:{fh},setsar=1,'
                    f'pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,'
                    f'settb=AVTB,setpts=PTS-STARTPTS,format=yuv420p[v{i}]')
    if name=='zoom-through':
        offset=length-seconds
        for i in range(2):
            pulse=(f'min(1,max(0,(on/30-{offset})/({seconds}/2)))' if i==0 else
                   f'min(1,max(0,({seconds}-on/30)/({seconds}/2)))')
            z=f'1+1.2*pow(sin(PI/2*{pulse}),2)'
            filt.append(f"[v{i}]zoompan=z='{z}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s={width}x{height}:fps=30,settb=AVTB[z{i}]")
        filt.append(f"[z0][z1]xfade=transition=custom:duration={seconds}:offset={offset}:expr='if(gte(P,0.5),A,B)'[v]")
    elif name=='tile-reveal':
        # A permutation of the 12 cells, not a renamed stripe xfade.
        rank='mod(floor(X/W*4)*5+floor(Y/H*3)*4,12)'
        expr=f'if(gte(1-P,({rank}+0.5)/12),B,A)'
        filt.append(f"[v0][v1]xfade=transition=custom:duration={seconds}:offset={length-seconds}:expr='{expr}'[v]")
    elif name in EXPR_TRANSITIONS:
        filt.append(f"[v0][v1]xfade=transition=custom:duration={seconds}:offset={length-seconds}:expr='{EXPR_TRANSITIONS[name]}'[v]")
    elif name=='whip-pan':
        filt.append(f'[v0][v1]xfade=transition=slideleft:duration={seconds}:offset={length-seconds}[joined]')
        filt.append(f"[joined]boxblur=luma_radius=12:luma_power=1:chroma_radius=6:chroma_power=1:enable='between(t,{length-seconds+.05},{length-.05})'[v]")
    else:
        filt.append(f'[v0][v1]xfade=transition={TRANSITIONS[name]}:duration={seconds}:offset={length-seconds}[v]')
    audios=[probe(a).has_audio,probe(b).has_audio]
    if all(audios):
        filt.extend(['[0:a]aresample=48000,asetpts=PTS-STARTPTS[a0]',
                     '[1:a]aresample=48000,asetpts=PTS-STARTPTS[a1]',
                     f'[a0][a1]acrossfade=d={seconds}[audio]'])
    run_ffmpeg(['-ss',a_start,'-t',length,'-i',a,'-ss',b_start,'-t',length,'-i',b,
                '-filter_complex',';'.join(filt),'-map','[v]',
                *(['-map','[audio]','-c:a','aac'] if all(audios) else ['-an']),
                '-c:v','libx264','-preset','veryfast','-crf','20','-movflags','+faststart',output])
    notes={'circle-crop':'Shrinks the outgoing clip to a point on black, so the frame passes through black; at a one-second window it is fully black for about a third of it. ',
           'rect-crop':'Shrinks the outgoing clip to a point on black, so the frame passes through black; at a one-second window it is fully black for about a tenth of it. ',
           'distance':'Crossfades to about halfway, then switches to the incoming clip at the midpoint; the second half of the window shows only the incoming clip. ',
           'dip-black':'Dips to black quickly, about a fifth of the way into the window, then fades back up over the rest. ',
           'flash-white':'Flashes to white quickly, about a fifth of the way into the window, then fades back up over the rest. ',
           'grayscale-fade':'Pulls the colour out quickly, near-grey about a fifth of the way into the window, then colour returns with the incoming clip. ',
           'iris-open':'The reveal grows over the window with a soft feathered edge, not a hard circle. '}
    note=notes.get(name,'')
    facts={'tool':'transition','name':name,'engine':('original slide+blur recipe over FFmpeg' if name=='whip-pan' else 'authored composition over FFmpeg') if name in MODERN_TRANSITIONS else 'FFmpeg xfade','duration':probe(output).duration,
           'audio':'FFmpeg default triangular audio crossfade of both clips' if all(audios) else 'silent preview; one/both inputs have no audio',
           'review':note+'not automatically suitable for faces or speech; inspect the boundary'}
    Path(output+'.tool.json').write_text(json.dumps(facts,indent=2),encoding='utf-8');return facts


def simple(tool,source,output):
    if tool=='mute-audio':
        from .preview_exports import mute
        return mute(source,output)
    if tool=='audio-waveform':
        from .audio_tools import waveform
        return waveform(source,output)
    if tool in ['portrait-backdrop','fade-edges']:
        from .delivery_tools import apply
        return apply(tool,source,output)
    destination(output,source)
    if tool=='repair':
        import sys
        with staged_output(output) as stage:
            try:
                subprocess.run([sys.executable,str(Path(__file__).resolve().parent.parent/'scripts/preserve_preview.py'),source,stage],check=True)
                sidecar=Path(stage).with_suffix('.json')
                if sidecar.exists():
                    data=json.loads(sidecar.read_text(encoding='utf-8'));data['output']=str(output)
                    Path(str(output)+'.tool.json').write_text(json.dumps(data,indent=2),encoding='utf-8')
            finally:Path(stage).with_suffix('.json').unlink(missing_ok=True)
    elif tool=='extract-audio':run_ffmpeg(['-i',source,'-vn','-c:a','pcm_s16le',output])
    elif tool=='fit-720p':
        from .display_geometry import dimensions
        fw,fh=dimensions(probe(source),1280,720)
        run_ffmpeg(['-i',source,'-vf',f'scale={fw}:{fh},setsar=1,pad=1280:720:(ow-iw)/2:(oh-ih)/2','-c:v','libx264','-preset','veryfast','-c:a','copy',output])
    elif tool=='contact-sheet':
        dur=probe(source).duration
        run_ffmpeg(['-i',source,'-vf',f'fps=12/{dur},scale=320:-1,tile=3x4','-frames:v',1,output])
    return {'tool':tool,'output':output}


def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='tool',required=True)
    sub.add_parser('catalog')
    g=sub.add_parser('export-gif');g.add_argument('input');g.add_argument('output');g.add_argument('--start',type=float,default=0);g.add_argument('--duration',type=float,default=2)
    f=sub.add_parser('export-frame');f.add_argument('input');f.add_argument('output');f.add_argument('--start',type=float,default=1)
    l=sub.add_parser('logo-overlay');l.add_argument('input');l.add_argument('second');l.add_argument('output');l.add_argument('--start',type=float,default=0);l.add_argument('--duration',type=float,default=2);l.add_argument('--placement',choices=['upper-left','upper-right','lower-left','lower-right'],default='upper-right')
    for name in ['instant-replay','extract-clip','reverse-excerpt']:
        x=sub.add_parser(name);x.add_argument('input');x.add_argument('output');x.add_argument('--start',type=float,default=0);x.add_argument('--duration',type=float,default=2)
    f=sub.add_parser('freeze-frame');f.add_argument('input');f.add_argument('output');f.add_argument('--start',type=float,default=1);f.add_argument('--duration',type=float,default=1)
    s=sub.add_parser('shot-changes');s.add_argument('input');s.add_argument('output');s.add_argument('--threshold',type=float,default=.2)
    c=sub.add_parser('cut-gaps');c.add_argument('input');c.add_argument('output');c.add_argument('--preset',choices=['natural','aggressive'],default='natural')
    pr=sub.add_parser('preset');pr.add_argument('name',choices=['reactive-spiral','reactive-glitch']);pr.add_argument('input');pr.add_argument('second');pr.add_argument('output');pr.add_argument('--seconds',type=float,default=.6);pr.add_argument('--a-start',type=float,default=0);pr.add_argument('--b-start',type=float,default=0);pr.add_argument('--length',type=float,default=3);pr.add_argument('--intensity',type=float,default=1)
    t=sub.add_parser('transition');t.add_argument('input');t.add_argument('second');t.add_argument('output');t.add_argument('--name',choices=list(TRANSITIONS)+list(MODERN_TRANSITIONS),default='wipe');t.add_argument('--length',type=float,default=2);t.add_argument('--seconds',type=float,default=.4);t.add_argument('--a-start',type=float,default=0);t.add_argument('--b-start',type=float,default=0);t.add_argument('--matte')
    for name in ['mute-audio','audio-waveform','portrait-backdrop','fade-edges','repair','extract-audio','fit-720p','contact-sheet']:
        x=sub.add_parser(name);x.add_argument('input');x.add_argument('output')
    m=sub.add_parser('move');m.add_argument('name',choices=['letterbox-pulse','ink-map','defocus-pulse','vignette-pulse','color-isolate','emboss-relief','luma-grain','highlight-bloom','edge-wire','mirror-quad','audio-duck','perspective-tilt','stutter-hold','stroke-reveal','time-slice','pixelate-region','blend-overlay','pan-scan','chroma-key','light-leak','halftone','lens-pulse','posterize-pulse','negative-flash','exposure-flash','hue-spin','channel-lag','scanlines','solarize-pulse','wave-ripple','phone-filter','echo-pulse','ghost-zoom','shear-pulse','beat-zoom','beat-shake','beat-glow','beat-split','jump-punch','audio-visualizer','reaction-split','pip-frame','focus-window','progress-bar','motion-trail','inset-reveal','callout','speed-ramp','impact-sfx','kinetic-title','punch-zoom','impact-shake','rgb-accent','split-screen']);m.add_argument('input');m.add_argument('output');m.add_argument('--points',type=json.loads);m.add_argument('--delay',type=float,default=.3);m.add_argument('--blend-mode',choices=['screen','multiply'],default='screen');m.add_argument('--pan-end',type=float,nargs=2);m.add_argument('--key-color',default='00ff00');m.add_argument('--similarity',type=float,default=.1);m.add_argument('--key-blend',type=float,default=.05);m.add_argument('--region',type=float,nargs=4,metavar=('X','Y','W','H'));m.add_argument('--placement',choices=['lower-left','lower-right','upper-left','upper-right']);m.add_argument('--title');m.add_argument('--second');m.add_argument('--intensity',type=float,default=1);m.add_argument('--start',type=float,default=1);m.add_argument('--duration',type=float,default=.45)
    a=p.parse_args()
    if a.tool=='export-gif':
        from .preview_exports import gif
        result=gif(a.input,a.output,a.start,a.duration)
    elif a.tool=='export-frame':
        from .graphic_accents import export_frame
        result=export_frame(a.input,a.output,a.start)
    elif a.tool=='logo-overlay':
        from .graphic_accents import logo_overlay
        result=logo_overlay(a.input,a.second,a.output,a.start,a.duration,a.placement)
    elif a.tool=='instant-replay':
        from .temporal_tools import replay
        result=replay(a.input,a.output,a.start,a.duration)
    elif a.tool in ['extract-clip','reverse-excerpt']:
        from .temporal_tools import excerpt
        result=excerpt(a.input,a.output,a.start,a.duration,a.tool=='reverse-excerpt')
    elif a.tool=='freeze-frame':
        from .temporal_tools import freeze
        result=freeze(a.input,a.output,a.start,a.duration)
    elif a.tool=='shot-changes':
        from .temporal_tools import shot_changes
        result=shot_changes(a.input,a.output,a.threshold)
    elif a.tool=='move':
        from .modern_moves import apply
        result=apply(a.name,a.input,a.output,a.start,a.duration,a.second,a.intensity,a.title,a.placement,a.region,a.pan_end,a.key_color,a.similarity,a.key_blend,a.blend_mode,a.points,a.delay)
    elif a.tool=='catalog':result=catalog()
    elif a.tool=='cut-gaps':result=cut_gaps(a.input,a.output,a.preset)
    elif a.tool=='preset':
        from .presets import run_preset
        result=run_preset(a.name,a.input,a.second,a.output,a.seconds,a.a_start,a.b_start,a.length,a.intensity)
    elif a.tool=='transition':result=transition(a.input,a.second,a.output,a.name,a.seconds,a_start=a.a_start,b_start=a.b_start,length=a.length,matte=a.matte)
    else:result=simple(a.tool,a.input,a.output)
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
