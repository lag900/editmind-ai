"""Original parameter recipes for short accents, not copied template assets."""
import math
from pathlib import Path
import tempfile
from .media import probe
from .ffutil import ffpath,write_cmds
from .toolkit import destination,run_ffmpeg

MOVES={'letterbox-pulse':'Animated top-bottom masks','ink-map':'Supplied-ink luminance pulse','defocus-pulse':'Animated full-picture defocus','vignette-pulse':'Centered edge-shading pulse','color-isolate':'Supplied-color isolation pulse','emboss-relief':'Directional emboss relief pulse','luma-grain':'Seeded luma-grain accent','highlight-bloom':'Thresholded highlight bloom','edge-wire':'Edge-wire abstraction pulse','mirror-quad':'Four-way mirror pulse','audio-duck':'Manual audio gain dip','perspective-tilt':'Flat perspective tilt pulse','stutter-hold':'Stepped picture cadence','stroke-reveal':'Supplied polyline draw-on','time-slice':'Delayed vertical time strips','pixelate-region':'Pixelate supplied rectangle','blend-overlay':'Full-frame source blend','pan-scan':'Manual crop-window pan','chroma-key':'Supplied-color background key','light-leak':'Procedural warm light sweep','halftone':'Monochrome ink-dot pulse','lens-pulse':'Radial lens warp pulse','posterize-pulse':'Reduced-color poster pulse','negative-flash':'Color-negative flash pulse','exposure-flash':'White exposure flash','hue-spin':'Eased hue rotation pulse','channel-lag':'Temporal color-channel lag','scanlines':'CRT scanline pulse','solarize-pulse':'Eased solarize pulse','wave-ripple':'Travelling sine ripple','phone-filter':'Telephone-band audio pulse','echo-pulse':'Two-tap echo pulse','ghost-zoom':'Ghost zoom overlay pulse','shear-pulse':'Horizontal shear lean pulse','beat-zoom':'Loudness-following zoom','beat-shake':'Loudness-scaled camera shake','beat-glow':'Loudness-following brightness lift','beat-split':'Loudness-scaled red-blue split','jump-punch':'Hard jump-cut style punch-in','audio-visualizer':'Audio waveform strip overlay','reaction-split':'Stacked reaction layout, both audios','pip-frame':'Bordered shadowed picture-in-picture','focus-window':'Dim outside chosen rectangle','progress-bar':'Timed progress strip','motion-trail':'Short temporal motion trail','inset-reveal':'Second-clip inset reveal','callout':'Animated supplied-label callout','speed-ramp':'Speed ramp (9 rate steps)','impact-sfx':'Zoom + synthesized impact','punch-zoom':'Punch zoom','impact-shake':'Short impact shake',
       'kinetic-title':'Kinetic title reveal','rgb-accent':'RGB split accent','split-screen':'Two-source split screen'}


def apply(name,source,output,start=1.0,duration=.45,second=None,intensity=1.0,title=None,placement=None,region=None,pan_end=None,key_color="00ff00",similarity=.1,key_blend=.05,blend_mode="screen",points=None,delay=.3):
    if name in ['letterbox-pulse','ink-map']:
        from .frame_ink import apply as frame_ink
        return frame_ink(name,source,output,start,duration,intensity,key_color)
    if name in ['defocus-pulse','vignette-pulse']:
        from .optical_accents import apply as optical
        return optical(name,source,output,start,duration,intensity)
    if name in ['color-isolate','emboss-relief']:
        from .color_relief import apply as color_relief
        return color_relief(name,source,output,start,duration,intensity,key_color,similarity,key_blend)
    if name in ['luma-grain','highlight-bloom']:
        from .finish_accents import apply as finish
        return finish(name,source,output,start,duration,intensity)
    if name in ['edge-wire','mirror-quad']:
        from .abstractions import apply as abstract
        return abstract(name,source,output,start,duration,intensity)
    if name=='reaction-split':
        from .trend_moves import reaction_split
        return reaction_split(source,output,second)
    if name=='pip-frame':
        from .trend_moves import pip_frame
        return pip_frame(source,output,second,start,duration,intensity,placement)
    if name in ('jump-punch','audio-visualizer'):
        from .trend_moves import jump_punch,audio_visualizer
        return (jump_punch if name=='jump-punch' else audio_visualizer)(source,output,start,duration,intensity)
    if name=='beat-split':
        from .audio_reactive import apply_split
        return apply_split(source,output,start,duration,intensity)
    if name=='beat-glow':
        from .audio_reactive import apply_glow
        return apply_glow(source,output,start,duration,intensity)
    if name in ('beat-zoom','beat-shake'):
        from .audio_reactive import apply as react
        return react(source,output,start,duration,intensity,shake=name=='beat-shake')
    if name in ('phone-filter','echo-pulse'):
        from .audio_tools import phone_filter
        return phone_filter(source,output,start,duration,name)
    if name=='audio-duck':
        from .audio_tools import duck
        return duck(source,output,start,duration,intensity)
    if name in ['perspective-tilt','stutter-hold']:
        from .tilt_cadence import apply as tilt
        return tilt(name,source,output,start,duration,intensity)
    if name in ['stroke-reveal','time-slice']:
        from .stroke_slice import apply as stroke_slice
        return stroke_slice(name,source,output,start,duration,points,delay)
    if name in ['pixelate-region','blend-overlay']:
        from .region_overlay import apply as overlay
        return overlay(name,source,output,start,duration,region,second,intensity,blend_mode)
    if name in ['pan-scan','chroma-key']:
        from .manual_composite import apply as compose
        return compose(name,source,output,start,duration,second,region,pan_end,key_color,similarity,key_blend)
    if name in ['light-leak','halftone']:
        from .texture_moves import apply as texture
        return texture(name,source,output,start,duration,intensity)
    if name in ['focus-window','progress-bar']:
        from .graphic_accents import graphic
        return graphic(name,source,output,start,duration,region)
    if name=='callout':
        from .callout import apply_callout
        return apply_callout(source,output,start,duration,title,placement or "lower-left")
    if name in ('speed-ramp','impact-sfx'):
        from .timed_moves import apply_timed
        return apply_timed(name,source,output,start,duration,intensity)
    destination(output,source,*([second] if second else []))
    info=probe(source);w,h=info.width,info.height
    if name not in MOVES:raise ValueError('unknown move')
    if not math.isfinite(start) or not math.isfinite(duration) or start<0 or duration<=0 or start+duration>info.duration:
        raise ValueError('move interval outside source')
    if not math.isfinite(intensity) or not .25<=intensity<=2:raise ValueError('intensity must be .25 to 2')
    end=start+duration;enable=f'between(t,{start},{end})'
    if name=='inset-reveal':
        if not second:raise ValueError('second source required')
        other=probe(second)
        if other.duration<duration:raise ValueError('second source shorter than reveal')
        from .display_geometry import dimensions
        w,h=dimensions(info,info.width*4,info.height*4,upscale=False)
        iw=max(2,round(w*.36)//2*2);ih=max(2,round(h*.36)//2*2)
        placement=placement or 'lower-right'
        if placement not in ['lower-left','lower-right','upper-left','upper-right']:raise ValueError('invalid inset placement')
        x=round(w*.04) if placement.endswith('left') else w-iw-round(w*.04)
        y=round(h*.05) if placement.startswith('upper') else h-ih-round(h*.05)
        # The second image stays fully fitted. A timed alpha wipe reveals its rectangle.
        fw,fh=dimensions(other,iw,ih)
        f=(f'[0:v]scale={w}:{h},setsar=1[base];[1:v]trim=duration={duration},setpts=PTS-STARTPTS,scale={fw}:{fh},setsar=1,'
           f'pad={iw}:{ih}:(ow-iw)/2:(oh-ih)/2,setsar=1,format=rgba,'
           f"geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='255*lte(X,W*min(1,T/0.35))*min(1,({duration}-T)/.2)',"
           f'setpts=PTS+{start}/TB[inset];[base][inset]overlay=x={x}:y={y}:eof_action=pass[v]')
        run_ffmpeg(['-i',source,'-i',second,'-filter_complex',f,'-map','[v]','-map','0:a?',
                    '-t',info.duration,'-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy',output])
    elif name=='kinetic-title':
        if not title or not title.strip() or len(title)>60 or '\n' in title:
            raise ValueError('supply a one-line title of1-60characters')
        from .toolkit_font import toolkit_font,fitted_size,label_png
        font=toolkit_font()
        if not font.exists():raise ValueError('Cairo font not installed')
        with tempfile.TemporaryDirectory(prefix='editmind-title-') as work:
            image=Path(work)/'label.png'
            # Textfile plus expansion=none prevents filter/expression injection.
            margin=max(8,round(w*.016));box_h=max(40,round(h*.12));bottom=max(8,round(h*.033))
            fontsize=fitted_size(title,max(16,round(h*.048)),w-margin*2-75,box_h*.7)
            tw,th=label_png(title,fontsize,image)
            x=f"{margin+10}+45*pow(max(0,1-(t-{start})/.3),3)"
            alpha=f"min(1,(t-{start})/.2)*min(1,({end}-t)/.2)"
            vf=(f"drawbox=x={margin}:y=ih-{box_h+bottom}:w=iw-{margin*2}:h={box_h}:color=0x101f2d@0.88:t=fill:enable='{enable}',"
                f"drawbox=x={margin}:y=ih-{box_h+bottom}:w=6:h={box_h}:color=0x80e1d0:t=fill:enable='{enable}',"
                f"null[base];[1:v]format=rgba,fade=t=in:st={start}:d=0.2:alpha=1,fade=t=out:st={end-.2}:d=0.2:alpha=1[label];"
                f"[base][label]overlay=x='{x}':y={h-bottom-box_h+(box_h-th)/2}:enable='{enable}'[v]")
            run_ffmpeg(['-i',source,'-loop',1,'-i',image,'-filter_complex',vf,'-map','[v]','-map','0:a?',
                        '-t',info.duration,'-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy',output])
    elif name=='split-screen':
        if not second:raise ValueError('second source required')
        # Square-pixel canvas uses source display aspect, not coded dimensions.
        from .display_geometry import dimensions
        other=probe(second)
        w,h=dimensions(info,info.width*4,info.height,upscale=False)
        w=max(4,w//4*4)
        aw,ah=dimensions(info,w//2,h);bw,bh=dimensions(other,w//2,h)
        filt=(f'[0:v]fps=30,settb=AVTB,setpts=PTS-STARTPTS,scale={aw}:{ah},setsar=1,pad={w//2}:{h}:(ow-iw)/2:(oh-ih)/2[a];'
              f'[1:v]fps=30,settb=AVTB,setpts=PTS-STARTPTS,scale={bw}:{bh},setsar=1,pad={w//2}:{h}:(ow-iw)/2:(oh-ih)/2[b];'
              '[a][b]hstack=shortest=1[v]')
        run_ffmpeg(['-i',source,'-i',second,'-filter_complex',filt,'-map','[v]','-map','0:a?',
                    '-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy','-t',min(info.duration,other.duration),output])
    elif name in ('lens-pulse','posterize-pulse','negative-flash','exposure-flash','solarize-pulse','ghost-zoom'):
        # Two spatial/color treatments, not extra temporal-echo variants.
        pulse=f'pow(sin(PI*(T-{start})/{duration}),2)'
        if name=='lens-pulse':
            if duration>10:raise ValueError('lens pulse duration must be at most 10s')
            # Command the warp coefficient per frame, rather than crossfading
            # warped/clean faces (which would create doubled facial edges).
            with tempfile.TemporaryDirectory(prefix='editmind-lens-') as work:
                commands=Path(work)/'warp.txt'
                write_cmds(commands,''.join(
                    f'{i/30:.6f} lenscorrection@warp k1 {-0.16*intensity*math.sin(math.pi*(i/30-start)/duration)**2 if start<i/30<end else 0:.8f};\n'
                    for i in range(max(0,math.floor(start*30)-1),math.ceil(end*30)+2)))
                vf=f"fps=30,sendcmd=f='{ffpath(commands)}',lenscorrection@warp=k1=0:k2=0:i=bilinear:enable='between(t,{start},{end})'"
                run_ffmpeg(['-i',source,'-vf',vf,'-map','0:v','-map','0:a?',
                            '-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy',output])
            return {'tool':name,'output':output,'duration':probe(output).duration,
                    'audio':'source0 copied, no added sound','review':'Manual radial warp, bends faces/lines. 30fps coefficient updates, not optical lens simulation.',
                    'crop':'Inward sampling stretches edges; content geometry changes.'}
        elif name=='exposure-flash':
            peak=min(.9,.45*intensity)
            pulse=f'{peak}*min(1,(T-{start})/.04)*pow(max(0,1-(T-{start})/{duration}),2)'
            treatment="format=gbrp,lutrgb=r='255':g='255':b='255'"
        elif name=='ghost-zoom':
            factor=1+.08*intensity;ew=int(w*factor/2+1)*2;eh=int(h*factor/2+1)*2
            pulse=f'0.55*pow(sin(PI*(T-{start})/{duration}),2)'
            treatment=f'scale={ew}:{eh},crop={w}:{h}'
        elif name=='solarize-pulse':
            treatment="format=gbrp,lutrgb=r='if(gt(val,128),511-val*2,val*2)':g='if(gt(val,128),511-val*2,val*2)':b='if(gt(val,128),511-val*2,val*2)'"
        elif name=='negative-flash':
            treatment="format=gbrp,lutrgb=r='negval':g='negval':b='negval'"
        else:
            levels=max(3,round(9-3*intensity))
            expr=f'round(val/255*{levels-1})*255/{levels-1}'
            treatment=f"format=gbrp,lutrgb=r='{expr}':g='{expr}':b='{expr}'"
        vf=(f'split=2[clean][fx];[fx]{treatment}[treated];'
            f"[clean][treated]blend=all_expr='if(between(T,{start},{end}),A*(1-{pulse})+B*{pulse},A)',format=yuv420p[v]")
        run_ffmpeg(['-i',source,'-filter_complex',vf,'-map','[v]','-map','0:a?',
                    '-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy',output])
    elif name=='hue-spin':
        degrees=min(360,180*intensity)
        vf=f"hue=h='{degrees}*pow(sin(PI*(t-{start})/{duration}),2)*between(t,{start},{end})'"
        run_ffmpeg(['-i',source,'-vf',vf,'-map','0:v','-map','0:a?',
                    '-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy',output])
        return {'tool':name,'output':output,'duration':probe(output).duration,'audio':'source0 copied, no added sound',
                'review':f'Whole-picture hue rotates up to {degrees:g} degrees at peak then returns. Skin/clothing colors change; not correction.','crop':'none'}
    elif name=='channel-lag':
        rl=max(2,round(5*intensity));bl=max(1,round(2*intensity))
        vf=(f"fps=30,format=gbrp,split=3[a][b][c];[b]tpad=start={rl}:start_mode=clone[r];[c]tpad=start={bl}:start_mode=clone[bb];"
            "[a][bb][r]mergeplanes=map0s=0:map0p=0:map1s=1:map1p=1:map2s=2:map2p=2:format=gbrp[lag];"
            f"[0:v]fps=30,format=gbrp[clean];[clean][lag]blend=all_expr='if(between(T,{start},{end}),B,A)',format=yuv420p[v]")
        run_ffmpeg(['-i',source,'-filter_complex',vf,'-map','[v]','-map','0:a?',
                    '-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy','-t',info.duration,output])
        return {'tool':name,'output':output,'duration':probe(output).duration,'audio':'source0 copied, no added sound',
                'review':f'Green stays current; blue trails by {bl} frames and red by {rl} at 30fps inside the interval; moving edges get colored ghosts. Not a lens model.','crop':'none'}
    elif name=='scanlines':
        depth=min(.85,.4*intensity)
        env=f'pow(sin(PI*(T-{start})/{duration}),2)'
        vf=(f"geq=lum='lum(X,Y)*if(between(T,{start},{end})*eq(mod(Y,4),0),1-{depth}*{env},1)':cb='cb(X,Y)':cr='cr(X,Y)'")
        run_ffmpeg(['-i',source,'-vf',vf,'-map','0:v','-map','0:a?',
                    '-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy',output])
        return {'tool':name,'output':output,'duration':probe(output).duration,'audio':'source0 copied, no added sound',
                'review':f'Every 4th pixel row darkened by up to {depth*100:.0f}% at peak, eased in/out. Lowers fine detail; not denoising.','crop':'none'}
    elif name=='wave-ripple':
        env=f'pow(sin(PI*(T-{start})/{duration}),2)*between(T,{start},{end})'
        amp=f'{w*.012*intensity:.3f}*{env}'
        ph=f'(Y*{2*math.pi/max(24,h/6):.5f}+T*14)'
        cph=f'(Y*{4*math.pi/max(24,h/6):.5f}+T*14)'
        vf=(f"geq=lum='lum(X+{amp}*sin({ph}),Y)':cb='cb(X+{amp}*.5*sin({cph}),Y)':cr='cr(X+{amp}*.5*sin({cph}),Y)'")
        run_ffmpeg(['-i',source,'-vf',vf,'-map','0:v','-map','0:a?',
                    '-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy',output])
        return {'tool':name,'output':output,'duration':probe(output).duration,'audio':'source0 copied, no added sound',
                'review':f'Rows shift up to {w*.012*intensity:.0f}px sideways in a travelling sine wave, eased in/out. Bends faces and lines; edges clamp. Not water simulation.','crop':'none'}
    elif name=='shear-pulse':
        env=f'pow(sin(PI*(T-{start})/{duration}),2)*between(T,{start},{end})'
        amp=f'{w*.04*intensity:.3f}*{env}'
        vf=(f"geq=lum='lum(X+{amp}*(Y/{h}-.5)*2,Y)':cb='cb(X+{amp}*(Y/{h/2:.1f}-.5)*2*.5,Y)':cr='cr(X+{amp}*(Y/{h/2:.1f}-.5)*2*.5,Y)'")
        run_ffmpeg(['-i',source,'-vf',vf,'-map','0:v','-map','0:a?',
                    '-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy',output])
        return {'tool':name,'output':output,'duration':probe(output).duration,'audio':'source0 copied, no added sound',
                'review':f'Rows lean sideways, up to {w*.04*intensity:.0f}px at top and bottom in opposite directions, eased in/out; edges clamp. Not a rolling-shutter simulation.','crop':'none'}
    elif name=='motion-trail':
        vf=f"split=2[clean][trail];[trail]tmix=frames=4:weights='1 2 3 6'[ghost];[clean][ghost]blend=all_expr='if(between(T,{start},{end}),B,A)'"
        run_ffmpeg(['-i',source,'-filter_complex',vf,'-map','0:a?','-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy',output])
    elif name=='punch-zoom':
        # Smooth sine-squared pulse, no duplicated holds or source-time cuts.
        z=f"1+if(between(on/30,{start},{end}),{.12*intensity}*pow(sin(PI*(on/30-{start})/{duration}),2),0)"
        vf=f"fps=30,zoompan=z='{z}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s={w}x{h}:fps=30"
        run_ffmpeg(['-i',source,'-vf',vf,'-map','0:v','-map','0:a?',
                    '-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy',output])
    else:
        if name=='impact-shake':
            pad=16
            vf=(f'pad=iw+{pad*2}:ih+{pad*2}:{pad}:{pad}:color=black,'
                f'fillborders=left={pad}:right={pad}:top={pad}:bottom={pad}:mode=smear,'
                f"crop={w}:{h}:x='{pad}+if({enable},{8*intensity}*sin(95*(t-{start}))*(1-(t-{start})/{duration}),0)':"
                f"y='{pad}+if({enable},{6*intensity}*cos(79*(t-{start}))*(1-(t-{start})/{duration}),0)'")
        else:
            vf=f"rgbashift=rh={round(7*intensity)}:bh={-round(7*intensity)}:edge=smear:enable='{enable}'"
        run_ffmpeg(['-i',source,'-vf',vf,'-map','0:v','-map','0:a?',
                    '-c:v','libx264','-preset','veryfast','-crf','19','-c:a','copy',output])
    if name=='exposure-flash':
        return {'tool':name,'output':output,'duration':probe(output).duration,'audio':'source0 copied, no added sound',
                'review':f'White flash: 40ms rise, eased decay, peak {min(.9,.45*intensity)*100:.0f}% white. Briefly hides content; not exposure correction.','crop':'none'}
    if name=='ghost-zoom':
        return {'tool':name,'output':output,'duration':probe(output).duration,'audio':'source0 copied, no added sound',
                'review':f'Enlarged copy ({(1+.08*intensity-1)*100:.0f}% larger) fades over the original, 55% at peak. Faces show a double outline; not a true zoom.','crop':'center-crop of the ghost copy only; base picture unchanged'}
    if name=='solarize-pulse':
        return {'tool':name,'output':output,'duration':probe(output).duration,'audio':'source0 copied, no added sound',
                'review':'Eased solarize (tent curve, bright tones fold back) at peak, then original returns. Highlights invert; not color correction.','crop':'none'}
    if name=='negative-flash':
        return {'tool':name,'output':output,'duration':probe(output).duration,'audio':'source0 copied, no added sound',
                'review':'Eased full RGB inversion at peak, then original returns. Faces turn negative; intentional, not color correction.','crop':'none'}
    if name=='posterize-pulse':
        return {'tool':name,'output':output,'duration':probe(output).duration,'audio':'source0 copied, no added sound',
                'review':f'{levels} quantized levels per RGB channel at peak; intentional banding and skin-color changes, not correction.','crop':'none'}
    if name=='split-screen':
        return {'tool':name,'output':output,'duration':probe(output).duration,
                'audio':'source0 audio only; the second clip stays silent',
                'review':'Two clips side by side in halves, each fitted with bars, not cropped. Output stops at the shorter clip: joining 5s to 3s gives 3s.',
                'crop':'each clip fitted to its half; no crop'}
    return {'tool':name,'output':output,'duration':probe(output).duration,
            'audio':'source0 copied, no added sound','review':'Selectable corner inset, geometric left-to-right reveal, source0 audio only. Not subject masking or tracking.' if name=='inset-reveal' else 'manual accent, inspect faces; not automatic active-speaker framing',
            'crop':f'{12*intensity:g}percent maximum center enlargement during eased pulse' if name=='punch-zoom' else 'none'}
