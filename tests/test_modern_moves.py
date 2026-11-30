import subprocess
import pytest
from editmind.modern_moves import apply,MOVES
from editmind.media import probe

@pytest.fixture(scope='module')
def source(tmp_path_factory):
    p=tmp_path_factory.mktemp('moves')/'source.mp4'
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=s=320x180:r=30:d=3',
                    '-f','lavfi','-i','sine=f=300:d=3','-c:v','libx264','-c:a','aac',str(p)],check=True)
    return str(p)

@pytest.mark.parametrize('name',[n for n in MOVES if n not in ('audio-duck','phone-filter','echo-pulse','beat-zoom','beat-shake','beat-glow','beat-split','jump-punch','audio-visualizer','reaction-split','pip-frame','callout','speed-ramp','impact-sfx')])
def test_real_move_keeps_duration_audio_and_size(source,tmp_path,name):
    out=str(tmp_path/(name+'.mp4'));result=apply(name,source,out,start=1,duration=.4,second=source,title='TOOL DEMO')
    info=probe(out);assert abs(info.duration-probe(source).duration)<.08
    assert info.width==320 and info.height==180
    def audio_hash(path):
        return subprocess.check_output(['ffmpeg','-v','error','-i',path,'-map','0:a','-c:a','copy','-f','hash','-hash','sha256','-'])
    assert audio_hash(source)==audio_hash(out)


def test_bad_interval_refused(source,tmp_path):
    with pytest.raises(ValueError):apply('impact-shake',source,str(tmp_path/'x.mp4'),float('nan'))

@pytest.mark.parametrize('intensity',[0,float('nan'),3])
def test_bad_intensity_refused(source,tmp_path,intensity):
    with pytest.raises(ValueError):apply('impact-shake',source,str(tmp_path/'x.mp4'),intensity=intensity)

@pytest.mark.parametrize('name',['speed-ramp','impact-sfx'])
@pytest.mark.parametrize('audio',[True,False])
def test_timed_moves(source,tmp_path,name,audio):
    if not audio:
        silent=str(tmp_path/'silent.mp4')
        subprocess.run(['ffmpeg','-v','error','-i',source,'-an','-c:v','copy',silent],check=True)
        source=silent
    out=str(tmp_path/(name+'.mp4'))
    result=apply(name,source,out,start=.5,duration=1.8)
    info=probe(out)
    assert abs(info.duration-result.get('expected_duration',3))<.13
    assert info.has_audio==(audio or name=='impact-sfx')
    assert (info.width,info.height)==(320,180)

@pytest.mark.parametrize('name',['speed-ramp','impact-sfx'])
def test_timed_rejects_bad_range(source,tmp_path,name):
    with pytest.raises(ValueError):apply(name,source,str(tmp_path/'bad.mp4'),start=2,duration=2)


def test_speed_ramp_marked_audio_video_sync(tmp_path):
    import numpy as np
    src=str(tmp_path/'markers.mp4');out=str(tmp_path/'ramped.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',
                    "color=black:s=160x90:r=30:d=8,drawbox=color=white:t=fill:enable='between(t,0.5,0.6)+between(t,3,3.1)+between(t,6,6.1)'",
                    '-f','lavfi','-i',r'aevalsrc=0.5*sin(2*PI*1000*t)*(between(t\,0.5\,0.6)+between(t\,3\,3.1)+between(t\,6\,6.1)):s=48000:d=8',
                    '-c:v','libx264','-c:a','aac',src],check=True)
    result=apply('speed-ramp',src,out,1.2,3.6)
    v=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',out,'-vf','scale=1:1,format=gray','-f','rawvideo','-']),np.uint8)
    a=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',out,'-ac','1','-ar','48000','-f','f32le','-']),np.float32)
    a=a[:len(a)//480*480];rms=np.sqrt(np.mean(a.reshape(-1,480)**2,axis=1))
    def onsets(x):
        return [g[0] for g in np.split(x,np.flatnonzero(np.diff(x)>1)+1) if len(g)]
    vo=np.array(onsets(np.flatnonzero(v>100)))/30
    ao=np.array(onsets(np.flatnonzero(rms>.08)))/100
    assert len(vo)==len(ao)==3
    assert np.max(np.abs(vo-ao))<.05
    assert abs(probe(out).duration-result['expected_duration'])<.04


def test_callout_audio_and_bounds(source,tmp_path):
    out=str(tmp_path/'callout.mp4')
    apply('callout',source,out,.5,1,title='Supplied label')
    assert abs(probe(out).duration-3)<.08
    def audio_hash(path):
        return subprocess.check_output(['ffmpeg','-v','error','-i',path,'-map','0:a','-c:a','copy','-f','hash','-hash','sha256','-'])
    assert audio_hash(source)==audio_hash(out)
    with pytest.raises(ValueError):apply('callout',source,str(tmp_path/'bad.mp4'),1,.2,title='label')
    with pytest.raises(ValueError):apply('callout',source,str(tmp_path/'bad2.mp4'),1,1,title='x'*33)


def test_inset_needs_second_and_valid_range(source,tmp_path):
    with pytest.raises(ValueError):apply('inset-reveal',source,str(tmp_path/'no.mp4'),.5,1)
    with pytest.raises(ValueError):apply('inset-reveal',source,str(tmp_path/'range.mp4'),2,2,second=source)


def test_bundled_font_available_and_placement_validated(source,tmp_path):
    from editmind.toolkit_font import toolkit_font
    import hashlib
    assert hashlib.sha256(toolkit_font().read_bytes()).hexdigest()=='667c987182391c91f4e57a2f455b1794fb5e3ee6ca4ef3383e86bb690fa9c964'
    for name in ['callout','inset-reveal']:
        with pytest.raises(ValueError):apply(name,source,str(tmp_path/(name+'.mp4')),.5,1,second=source,title='label',placement='center')


def test_label_fit_never_truncates_and_rejects_controls():
    from editmind.toolkit_font import fitted_size
    assert fitted_size('W'*32,30,280,50)<30
    assert fitted_size('Python مع أدوات محلية',30,500,50)>7
    for value in ['   ','a\tb','a\rb','a\x00b']:
        with pytest.raises(ValueError):fitted_size(value,20,300,40)
    with pytest.raises(ValueError):fitted_size('W'*60,20,10,10)


def test_focus_region_refuses_outside_source(source,tmp_path):
    with pytest.raises(ValueError):apply('focus-window',source,str(tmp_path/'bad.mp4'),.5,1,region=[.9,.1,.5,.5])


def test_graphics_pixels_match_region_and_progress(tmp_path):
    import numpy as np
    source=str(tmp_path/'gray.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=gray:s=320x180:r=30:d=3','-c:v','libx264',source],check=True)
    def frame(path,t):
        return np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',path,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']),np.uint8).reshape(180,320,3)
    focus=str(tmp_path/'focus.mp4');apply('focus-window',source,focus,.5,2,region=[.1,.1,.4,.5])
    before=frame(focus,.2);during=frame(focus,1.5);after=frame(focus,2.8)
    assert abs(int(during[40,50,0])-int(before[40,50,0]))<5
    assert during[140,250,0]<before[140,250,0]*.8
    assert np.mean(np.abs(before.astype(float)-after.astype(float)))<3
    progress=str(tmp_path/'progress.mp4');apply('progress-bar',source,progress,.5,2)
    early=frame(progress,.8);late=frame(progress,2.2)
    def colored(im):return np.sum((im[:,:,1].astype(float)-im[:,:,0])>30)
    assert colored(late)>colored(early)*2
    assert colored(frame(progress,2.8))<10


@pytest.mark.parametrize('name',['lens-pulse','posterize-pulse','negative-flash'])
def test_spatial_pulse_changes_peak_and_resets(tmp_path,name):
    import numpy as np
    source=str(tmp_path/'grid.mp4');out=str(tmp_path/'out.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','nullsrc=s=320x180:r=30:d=3',
                    '-vf',"geq=lum='32+190*X/W':cb=128:cr=128,drawgrid=w=40:h=30:t=2:c=white",'-c:v','libx264',source],check=True)
    apply(name,source,out,.5,1,intensity=2)
    def frame(path,t):
        return np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',path,
                             '-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']),np.uint8).reshape(180,320,3).astype(float)
    for t in [.2,1.8]:
        assert np.mean(np.abs(frame(source,t)-frame(out,t)))<6
    assert np.mean(np.abs(frame(source,1)-frame(out,1)))>8
    if name=='lens-pulse':
        # No unmapped black corner wedges at maximum supported coefficient.
        im=frame(out,1)
        for ys,xs in [(slice(0,8),slice(0,8)),(slice(-8,None),slice(-8,None))]:
            assert im[ys,xs].mean()>15


@pytest.mark.parametrize('name',['light-leak','halftone'])
def test_texture_peak_and_reset(tmp_path,name):
    import numpy as np
    source=str(tmp_path/'gray.mp4');out=str(tmp_path/'out.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=gray:s=320x180:r=30:d=3','-c:v','libx264',source],check=True)
    apply(name,source,out,.5,1,intensity=1)
    def frame(t):
        return np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',out,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']),np.uint8).reshape(180,320,3).astype(float)
    before,peak,after=frame(.2),frame(1),frame(1.8)
    assert np.mean(np.abs(before-after))<3
    assert np.mean(np.abs(before-peak))>8
    if name=='light-leak':
        assert peak[:,145:175,0].mean()>peak[:,145:175,2].mean()+15
        assert peak[:,145:175,0].mean()>peak[:,:20,0].mean()+15
    else:
        assert np.std(peak[:,:,0])>30
        assert np.max(np.abs(peak[:,:,0]-peak[:,:,2]))<8


def test_manual_pan_bounds_and_key_pixels(tmp_path):
    import numpy as np
    src=str(tmp_path/'grid.mp4');keysrc=str(tmp_path/'green.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',"nullsrc=s=320x180:r=30:d=3,geq=lum='32+190*X/W':cb=128:cr=128",'-c:v','libx264',src],check=True)
    out=str(tmp_path/'pan.mp4');apply('pan-scan',src,out,.5,1,region=[0,.1,.5,.5],pan_end=[.5,.1])
    def frame(path,t):
        return np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',path,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']),np.uint8).reshape(180,320,3).astype(float)
    assert frame(out,1.8).mean()>frame(out,.2).mean()+70
    assert abs(frame(out,1.8).mean()-frame(out,2.5).mean())<2
    for region,end in [([.8,0,.5,.5],[0,0]),([0,0,.5,.4],[0,0]),([0,0,.5,.5],[float('nan'),0])]:
        with pytest.raises(ValueError):apply('pan-scan',src,str(tmp_path/'bad.mp4'),.5,1,region=region,pan_end=end)
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=c=0x00ff00:s=320x180:r=30:d=3,drawbox=x=120:y=40:w=80:h=100:c=red:t=fill','-c:v','libx264',keysrc],check=True)
    key=str(tmp_path/'key.mp4');apply('chroma-key',keysrc,key,.5,1,second=src,similarity=.12,key_blend=.02)
    before,mid,after=frame(key,.2),frame(key,1),frame(key,2)
    assert before[20,20,1]>240 and after[20,20,1]>240
    assert abs(mid[20,20,0]-mid[20,20,1])<8
    assert mid[80,160,0]>240 and mid[80,160,1]<10
    with pytest.raises(ValueError):apply('chroma-key',keysrc,str(tmp_path/'badkey.mp4'),.5,1,second=src,key_color='bad;filter')


@pytest.mark.parametrize('mode',['screen','multiply'])
def test_blend_pixel_math_and_interval(tmp_path,mode):
    import numpy as np
    sources=[]
    for i,color in enumerate(['gray','white']):
        p=str(tmp_path/f'{i}.mp4');sources.append(p)
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',f'color={color}:s=160x90:r=30:d=3','-c:v','libx264',p],check=True)
    out=str(tmp_path/'blend.mp4');apply('blend-overlay',sources[0],out,.5,1,second=sources[1],blend_mode=mode)
    def avg(t):
        return np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',out,'-frames:v','1','-pix_fmt','gray','-f','rawvideo','-']),np.uint8).mean()
    assert abs(avg(.2)-avg(2))<3
    if mode=='screen':assert avg(1)>avg(.2)+35
    else:assert abs(avg(1)-avg(.2))<5


def test_pixelation_static_region_and_reset(tmp_path):
    import numpy as np
    src=str(tmp_path/'src.mp4');out=str(tmp_path/'out.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',"nullsrc=s=320x180:r=30:d=3,geq=lum='if(mod(X+Y,4),200,30)':cb=128:cr=128",'-c:v','libx264',src],check=True)
    apply('pixelate-region',src,out,.5,1,region=[.25,.2,.5,.6],intensity=2)
    def frame(t):
        return np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',out,'-frames:v','1','-pix_fmt','gray','-f','rawvideo','-']),np.uint8).reshape(180,320).astype(float)
    before,mid,after=frame(.2),frame(1),frame(2)
    assert mid[50:120,100:200].std()<before[50:120,100:200].std()*.3
    assert np.abs(before[:30]-mid[:30]).mean()<5
    assert np.abs(before-after).mean()<5
    with pytest.raises(ValueError):apply('pixelate-region',src,str(tmp_path/'bad.mp4'),.5,1,region=[.9,0,.5,.5])


def test_stroke_grows_then_disappears(tmp_path):
    import numpy as np
    src=str(tmp_path/'gray.mp4');out=str(tmp_path/'stroke.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=gray:s=320x180:r=30:d=3','-c:v','libx264',src],check=True)
    apply('stroke-reveal',src,out,.5,1.5,points=[[.1,.8],[.9,.2]])
    def count(t):
        a=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',out,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']),np.uint8).reshape(-1,3).astype(float)
        return ((a[:,1]-a[:,0])>30).sum()
    assert count(.2)<5 and count(2.5)<5
    assert count(1.6)>count(.7)*2
    with pytest.raises(ValueError):apply('stroke-reveal',src,str(tmp_path/'bad.mp4'),.5,1,points=[[2,0],[0,0]])


def test_time_slice_exact_temporal_order(tmp_path):
    import numpy as np
    src=str(tmp_path/'ramp.mp4');out=str(tmp_path/'slice.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',"nullsrc=s=300x180:r=30:d=3,geq=lum='30+50*T':cb=128:cr=128",'-c:v','libx264',src],check=True)
    apply('time-slice',src,out,1,1,delay=.3)
    def frame(t):
        return np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',out,'-frames:v','1','-pix_fmt','gray','-f','rawvideo','-']),np.uint8).reshape(180,300).astype(float)
    mid=frame(1.5);means=[mid[:,i:i+100].mean() for i in [0,100,200]]
    assert means[0]>means[1]+10 and means[1]>means[2]+10
    assert frame(.5).std()<3 and frame(2.5).std()<3
    with pytest.raises(ValueError):apply('time-slice',src,str(tmp_path/'bad.mp4'),.1,1,delay=.3)


def test_mixed_frame_rates_split_is_bounded(tmp_path):
    sources=[]
    for i,(size,fps) in enumerate([('320x180',24),('180x320',60)]):
        p=str(tmp_path/f'{i}.mp4');sources.append(p)
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',f'testsrc2=s={size}:r={fps}:d=2','-c:v','libx264',p],check=True)
    out=str(tmp_path/'split.mp4');apply('split-screen',sources[0],out,.5,.5,second=sources[1])
    info=probe(out);assert info.fps==30 and abs(info.duration-2)<.05


def test_stroke_scratch_cap_4k_without_large_render(tmp_path,monkeypatch):
    from editmind import stroke_slice as module
    from types import SimpleNamespace
    source=tmp_path/'dummy.mp4';source.touch();out=tmp_path/'out.mp4'
    monkeypatch.setattr(module,'probe',lambda path:SimpleNamespace(width=3840,height=2160,duration=3,raw={'streams':[{'codec_type':'video'}]}))
    monkeypatch.setattr(module,'run_ffmpeg',lambda args:None)
    r=module.apply('stroke-reveal',str(source),str(out),.5,1,points=[[0,0],[1,1],[0,1]])
    assert max(r['scratch']['canvas'])<=1920
    assert r['scratch']['single_rgba_bytes']<=1920*1920*4
    assert r['scratch']['png_bytes']<10*1024*1024


def test_perspective_peak_geometry_and_reset(tmp_path):
    import numpy as np
    src=str(tmp_path/'grid.mp4');out=str(tmp_path/'tilt.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=s=320x180:r=30:d=3,drawgrid=w=40:h=30:t=2:c=white','-c:v','libx264',src],check=True)
    apply('perspective-tilt',src,out,.5,1,intensity=1)
    def f(path,t):
        return np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',path,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']),np.uint8).astype(float)
    assert np.abs(f(src,.2)-f(out,.2)).mean()<6
    assert np.abs(f(src,2)-f(out,2)).mean()<6
    assert np.abs(f(src,1)-f(out,1)).mean()>10


def test_stutter_repeats_picture_not_duration(tmp_path):
    import numpy as np
    src=str(tmp_path/'ramp.mp4');out=str(tmp_path/'held.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',"nullsrc=s=160x90:r=30:d=3,geq=lum='20+50*T':cb=128:cr=128",'-c:v','libx264',src],check=True)
    apply('stutter-hold',src,out,.5,1.5,intensity=2)
    data=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',out,'-vf','scale=1:1,format=gray','-f','rawvideo','-']),np.uint8)
    delta=np.abs(np.diff(data.astype(float)))
    assert (delta[20:50]<.1).sum()>20
    assert (delta[65:85]>.1).sum()>10
    assert abs(probe(out).duration-3)<.05


def test_edge_wire_monochrome_and_mirror_symmetry(tmp_path):
    import numpy as np
    src=str(tmp_path/'grid.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=s=320x180:r=30:d=3','-c:v','libx264',src],check=True)
    def f(path,t):return np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',path,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']),np.uint8).reshape(180,320,3).astype(float)
    for name in ['edge-wire','mirror-quad']:
        out=str(tmp_path/f'{name}.mp4');apply(name,src,out,.5,1)
        assert np.abs(f(src,.2)-f(out,.2)).mean()<6
        assert np.abs(f(src,2)-f(out,2)).mean()<6
        peak=f(out,1)
        if name=='edge-wire':
            assert np.abs(peak[:,:,0]-peak[:,:,1]).mean()<3
            assert peak.mean()<55
        else:
            assert np.abs(peak-peak[:,::-1]).mean()<6
            assert np.abs(peak-peak[::-1,:]).mean()<6


def test_grain_variance_and_thresholded_bloom(tmp_path):
    import numpy as np
    src=str(tmp_path/'gray.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=0x606060:s=320x180:r=30:d=3,drawbox=x=140:y=60:w=40:h=60:c=white:t=fill','-c:v','libx264',src],check=True)
    def f(path,t):return np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',path,'-frames:v','1','-pix_fmt','gray','-f','rawvideo','-']),np.uint8).reshape(180,320).astype(float)
    for name in ['luma-grain','highlight-bloom']:
        out=str(tmp_path/f'{name}.mp4');apply(name,src,out,.5,1)
        assert np.abs(f(src,.2)-f(out,.2)).mean()<3
        assert np.abs(f(src,2)-f(out,2)).mean()<3
        peak=f(out,1);base=f(src,1)
        if name=='luma-grain':assert peak[:40,:100].std()>base[:40,:100].std()+2
        else:
            assert peak[75:105,130:138].mean()>base[75:105,130:138].mean()+2
            assert np.abs(peak[:30,:100]-base[:30,:100]).mean()<3


def test_color_isolation_and_relief_pixel_evidence(tmp_path):
    import numpy as np
    src=str(tmp_path/'patches.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=0x606060:s=320x180:r=30:d=3,drawbox=x=40:y=40:w=80:h=100:c=0x00ff00:t=fill,drawbox=x=200:y=40:w=80:h=100:c=red:t=fill','-c:v','libx264',src],check=True)
    def f(path,t):return np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',path,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']),np.uint8).reshape(180,320,3).astype(float)
    for name in ['color-isolate','emboss-relief']:
        out=str(tmp_path/f'{name}.mp4');apply(name,src,out,.5,1)
        assert np.abs(f(src,.2)-f(out,.2)).mean()<4
        assert np.abs(f(src,2)-f(out,2)).mean()<4
        peak=f(out,1)
        if name=='color-isolate':
            green=peak[65:115,60:100].mean(axis=(0,1));red=peak[65:115,220:260].mean(axis=(0,1))
            assert green[1]>green[0]+100 and green[1]>green[2]+100
            assert red.max()-red.min()<4
        else:
            assert np.abs(peak[:,:,0]-peak[:,:,1]).mean()<3
            assert peak[:,37:43].std()>15
            assert abs(peak[10:30,10:30].mean()-128)<5


@pytest.mark.parametrize('key_color,similarity,key_blend',[('oops',.1,.05),('00ff00',float('nan'),.05),('00ff00',.1,2)])
def test_color_isolate_rejects_bad_key(source,tmp_path,key_color,similarity,key_blend):
    with pytest.raises(ValueError):apply('color-isolate',source,str(tmp_path/'bad.mp4'),key_color=key_color,similarity=similarity,key_blend=key_blend)


def test_defocus_and_vignette_spatial_evidence(tmp_path):
    import numpy as np
    src=str(tmp_path/'bars.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=0x808080:s=320x180:r=30:d=3,drawgrid=w=16:h=16:t=2:c=white','-c:v','libx264',src],check=True)
    def f(path,t):return np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',path,'-frames:v','1','-pix_fmt','gray','-f','rawvideo','-']),np.uint8).reshape(180,320).astype(float)
    base=f(src,1)
    for name in ['defocus-pulse','vignette-pulse']:
        out=str(tmp_path/f'{name}.mp4');apply(name,src,out,.5,1)
        assert np.abs(f(src,.2)-f(out,.2)).mean()<4
        assert np.abs(f(src,2)-f(out,2)).mean()<4
        peak=f(out,1)
        if name=='defocus-pulse':
            assert np.abs(np.diff(peak,axis=1)).mean()<np.abs(np.diff(base,axis=1)).mean()*.5
            assert np.abs(np.diff(peak,axis=0)).mean()<np.abs(np.diff(base,axis=0)).mean()*.5
        else:
            assert peak[:20,:20].mean()<base[:20,:20].mean()-20
            assert np.abs(peak[85:95,155:165]-base[85:95,155:165]).mean()<5


@pytest.mark.parametrize('name',['defocus-pulse','vignette-pulse'])
def test_optical_rejects_invalid_interval(source,tmp_path,name):
    with pytest.raises(ValueError):apply(name,source,str(tmp_path/'bad.mp4'),duration=.1)


def test_letterbox_masks_not_squeeze_and_ink_mapping(tmp_path):
    import numpy as np
    src=str(tmp_path/'gray.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=0x808080:s=320x180:r=30:d=3,drawbox=x=140:y=50:w=40:h=80:c=white:t=fill','-c:v','libx264',src],check=True)
    def f(path,t):return np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',path,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']),np.uint8).reshape(180,320,3).astype(float)
    base=f(src,1)
    for name in ['letterbox-pulse','ink-map']:
        out=str(tmp_path/f'{name}.mp4');apply(name,src,out,.5,1,key_color='2080ff')
        assert np.abs(f(src,.2)-f(out,.2)).mean()<4
        assert np.abs(f(src,2)-f(out,2)).mean()<4
        peak=f(out,1)
        if name=='letterbox-pulse':
            assert peak[:18].mean()<3 and peak[-18:].mean()<3
            assert np.abs(peak[30:150]-base[30:150]).mean()<4
        else:
            rgb=peak[70:110,150:170].mean(axis=(0,1))
            assert np.abs(rgb-[32,128,255]).max()<8


def test_ink_rejects_invalid_hex(source,tmp_path):
    with pytest.raises(ValueError):apply('ink-map',source,str(tmp_path/'bad.mp4'),key_color='red')


def test_negative_flash_inverts_at_peak(tmp_path):
    import numpy as np
    src=str(tmp_path/'s.mp4');out=str(tmp_path/'o.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=0xc86428:s=160x90:r=30:d=3','-c:v','libx264','-crf','12',src],check=True)
    apply('negative-flash',src,out,.5,1.0)
    def px(t):
        a=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',out,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']),np.uint8).reshape(90,160,3);return a[45,80].astype(float)
    assert abs(px(.1)-[200,100,40]).max()<12 and abs(px(1.0)-[55,155,215]).max()<14 and abs(px(2.0)-[200,100,40]).max()<12


def test_exposure_flash_rises_fast_decays_and_resets(tmp_path):
    import numpy as np
    src=str(tmp_path/'s.mp4');out=str(tmp_path/'o.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=0x204060:s=160x90:r=30:d=3','-c:v','libx264','-crf','12',src],check=True)
    apply('exposure-flash',src,out,.5,1.0,intensity=2)
    def px(t):
        a=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',out,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']),np.uint8).reshape(90,160,3);return a[45,80].astype(float).mean()
    base=px(.1);assert abs(px(2.0)-base)<4
    assert px(.55)>base+80 and px(.55)>px(1.0)>base+5


def test_hue_spin_rotates_peak_and_resets(tmp_path):
    import numpy as np
    src=str(tmp_path/'s.mp4');out=str(tmp_path/'o.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=0xd02020:s=160x90:r=30:d=3','-c:v','libx264','-crf','12',src],check=True)
    apply('hue-spin',src,out,.5,1.0,intensity=1)
    def px(t):
        a=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',out,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']),np.uint8).reshape(90,160,3);return a[45,80].astype(float)
    assert px(.1)[0]>px(.1)[1]+80 and px(2.0)[0]>px(2.0)[1]+80
    p=px(1.0);assert p[0]<p[1]+30 and p[2]+p[1]>p[0]+80  # red rotated to cyan


def test_channel_lag_separates_channels_only_inside_interval(tmp_path):
    import numpy as np
    src=str(tmp_path/'m.mp4');out=str(tmp_path/'o.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',"nullsrc=s=320x180:r=30:d=3,format=gray,geq=lum='if(between(X,20+80*T,60+80*T),255,0)',format=yuv420p",'-c:v','libx264','-crf','12',src],check=True)
    apply('channel-lag',src,out,1.0,1.0)
    def edges(t):
        a=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',out,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']),np.uint8).reshape(180,320,3).astype(int)[90]
        return [np.where(a[:,c]>128)[0][-1] for c in range(3)]
    inside=edges(1.5);assert inside[1]-inside[2]>=2 and inside[2]-inside[0]>=2
    assert max(edges(.5))-min(edges(.5))<=1 and max(edges(2.5))-min(edges(2.5))<=2


def test_channel_lag_keeps_static_color(tmp_path):
    import numpy as np
    src=str(tmp_path/'c.mp4');out=str(tmp_path/'o.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=0xc86428:s=160x90:r=30:d=3','-c:v','libx264','-crf','12',src],check=True)
    apply('channel-lag',src,out,1.0,1.0)
    a=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss','1.5','-i',out,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']),np.uint8).reshape(90,160,3)[45,80].astype(int)
    assert abs(a-[200,100,40]).max()<10


def test_scanlines_darken_rows_only_inside_interval(tmp_path):
    import numpy as np
    src=str(tmp_path/'g.mp4');out=str(tmp_path/'o.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=0x808080:s=160x96:r=30:d=3','-c:v','libx264','-crf','12',src],check=True)
    apply('scanlines',src,out,.5,1.0,intensity=2)
    def col(t):
        return np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',out,'-frames:v','1','-pix_fmt','gray','-f','rawvideo','-']),np.uint8).reshape(96,160)[:,80].astype(float)
    p=col(1.0);assert p[0::4].mean()<p[1::4].mean()-40
    for t in (.1,2.0):
        q=col(t);assert abs(q[0::4].mean()-q[1::4].mean())<4


def test_solarize_pulse_folds_highlights_and_resets(tmp_path):
    import numpy as np
    src=str(tmp_path/'s.mp4');out=str(tmp_path/'o.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','nullsrc=s=160x90:r=30:d=3,format=gray,geq=lum=255*X/W,format=yuv420p','-c:v','libx264','-crf','12',src],check=True)
    apply('solarize-pulse',src,out,.5,1.0)
    def row(t):
        return np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',out,'-frames:v','1','-pix_fmt','gray','-f','rawvideo','-']),np.uint8).reshape(90,160)[45].astype(int)
    a,b,c=row(.1),row(1.0),row(2.0)
    assert abs(a-c).max()<6 and a[150]>220 and b[150]<60 and abs(b[40]-a[40]*2)<30


def test_wave_ripple_shifts_rows_inside_interval_only(tmp_path):
    import numpy as np
    src=str(tmp_path/'v.mp4');out=str(tmp_path/'o.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',"nullsrc=s=320x180:r=30:d=3,format=gray,geq=lum='if(between(X,150,170),255,0)',format=yuv420p",'-c:v','libx264','-crf','12',src],check=True)
    apply('wave-ripple',src,out,.5,1.5,intensity=2)
    def centers(t):
        a=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',out,'-frames:v','1','-pix_fmt','gray','-f','rawvideo','-']),np.uint8).reshape(180,320)
        return np.array([np.where(r>128)[0].mean() for r in a])
    assert np.ptp(centers(1.25))>4 and np.ptp(centers(.1))<1 and np.ptp(centers(2.4))<1


def test_phone_filter_cuts_lows_only_inside_interval(tmp_path):
    import numpy as np
    src=str(tmp_path/'a.mp4');out=str(tmp_path/'o.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=black:s=64x64:r=30:d=4','-f','lavfi','-i','sine=f=100:d=4','-f','lavfi','-i','sine=f=1000:d=4','-filter_complex','[1:a][2:a]amix=inputs=2:normalize=0[a]','-map','0:v','-map','[a]','-c:v','libx264','-c:a','aac','-t','4',src],check=True)
    apply('phone-filter',src,out,1.0,2.0)
    def band(t):
        raw=subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',out,'-t','0.5','-vn','-ac','1','-ar','16000','-f','s16le','pipe:1'])
        x=np.frombuffer(raw,np.int16).astype(float);s=np.abs(np.fft.rfft(x*np.hanning(len(x))));f=np.fft.rfftfreq(len(x),1/16000)
        return s[(f>80)&(f<120)].max(),s[(f>900)&(f<1100)].max()
    lo_in,hi_in=band(1.7);lo_out,hi_out=band(3.3);lo_pre,hi_pre=band(.2)
    assert lo_in<lo_pre*.2 and hi_in>hi_pre*.7 and lo_out>lo_pre*.7


def test_echo_pulse_adds_repeats_only_inside_interval(tmp_path):
    import numpy as np
    src=str(tmp_path/'c.mp4');out=str(tmp_path/'o.mp4')
    # Two short clicks: one at 1.5s (inside), one at 3.5s (outside); silence elsewhere.
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=black:s=64x64:r=30:d=5','-f','lavfi','-i',"aevalsrc='if(between(t,1.5,1.51)+between(t,3.5,3.51),0.8*sin(2*PI*800*t),0)':s=16000:d=5",'-map','0:v','-map','1:a','-c:v','libx264','-c:a','aac','-t','5',src],check=True)
    apply('echo-pulse',src,out,1.0,2.0)
    x=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',out,'-vn','-ac','1','-ar','16000','-f','s16le','pipe:1']),np.int16).astype(float)
    def peak(a,b):return np.abs(x[int(a*16000):int(b*16000)]).max()
    assert peak(1.66,1.74)>1500 and peak(3.66,3.74)<600


def test_ghost_zoom_overlays_enlarged_copy_then_resets(tmp_path):
    import numpy as np
    src=str(tmp_path/'g.mp4');out=str(tmp_path/'o.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',"nullsrc=s=320x180:r=30:d=3,format=gray,geq=lum='if(between(X,140,180),255,0)',format=yuv420p",'-c:v','libx264','-crf','12',src],check=True)
    apply('ghost-zoom',src,out,.5,1.0,intensity=2)
    def row(t):
        return np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',out,'-frames:v','1','-pix_fmt','gray','-f','rawvideo','-']),np.uint8).reshape(180,320)[90].astype(int)
    a,b,c=row(.1),row(1.0),row(2.0)
    assert abs(a-c).mean()<2
    # Enlarged bar (16% wider) adds mid-gray halo just outside the original bar edge.
    assert a[138]<10 and 40<b[138]<160 and b[160]>200


def test_shear_pulse_leans_rows_opposite_ways_and_resets(tmp_path):
    import numpy as np
    src=str(tmp_path/'v.mp4');out=str(tmp_path/'o.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',"nullsrc=s=320x180:r=30:d=3,format=gray,geq=lum='if(between(X,150,170),255,0)',format=yuv420p",'-c:v','libx264','-crf','12',src],check=True)
    apply('shear-pulse',src,out,.5,1.0,intensity=2)
    def cx(t,y):
        a=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',out,'-frames:v','1','-pix_fmt','gray','-f','rawvideo','-']),np.uint8).reshape(180,320)
        return np.where(a[y]>128)[0].mean()
    top,bot,mid=cx(1.0,5),cx(1.0,174),cx(1.0,90)
    assert abs(top-bot)>12 and abs(mid-160)<3 and abs(cx(.1,5)-cx(.1,174))<1 and abs(cx(2.0,5)-cx(2.0,174))<1


def test_beat_zoom_follows_measured_loudness(tmp_path):
    import numpy as np
    src=str(tmp_path/'a.mp4');out=str(tmp_path/'o.mp4')
    # Quiet tone, loud burst 1.0-1.5s; bar that fills the centre 100px of a 320px frame.
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',"nullsrc=s=320x180:r=30:d=3,format=gray,geq=lum='if(between(X,110,210),255,0)',format=yuv420p",'-f','lavfi','-i',"aevalsrc='if(between(t,1.0,1.5),0.6,0.02)*sin(2*PI*300*t)':s=16000:d=3",'-c:v','libx264','-crf','10','-c:a','aac','-t','3',src],check=True)
    apply('beat-zoom',src,out,.2,2.5,intensity=2)
    def width(t):
        a=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',out,'-frames:v','1','-pix_fmt','gray','-f','rawvideo','-']),np.uint8).reshape(180,320)[90]
        return (a>128).sum()
    quiet,loud,after=width(.5),width(1.3),width(2.6)
    assert loud>quiet*1.12 and abs(after-width(.05))<3


def test_beat_zoom_rejects_silence(tmp_path):
    src=str(tmp_path/'s.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=black:s=64x64:r=30:d=3','-f','lavfi','-i','anullsrc=r=16000:cl=mono','-c:v','libx264','-c:a','aac','-t','3',src],check=True)
    with pytest.raises(ValueError):apply('beat-zoom',src,str(tmp_path/'o.mp4'),.2,2,intensity=1)


def test_beat_shake_moves_only_with_loudness(tmp_path):
    import numpy as np
    src=str(tmp_path/'a.mp4');out=str(tmp_path/'o.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',"testsrc2=s=320x180:r=30:d=3",'-f','lavfi','-i',"aevalsrc='if(between(t,1.0,1.8),0.6,0.02)*sin(2*PI*300*t)':s=16000:d=3",'-c:v','libx264','-crf','10','-c:a','aac','-t','3',src],check=True)
    r=apply('beat-shake',src,out,.2,2.5,intensity=2)
    assert r['tool']=='beat-shake'
    def fr(p,t):return np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',p,'-frames:v','1','-pix_fmt','gray','-f','rawvideo','-']),np.uint8).reshape(180,320).astype(float)
    quiet=np.abs(fr(out,.5)-fr(src,.5)).mean();loud=np.abs(fr(out,1.4)-fr(src,1.4)).mean();after=np.abs(fr(out,2.8)-fr(src,2.8)).mean()
    assert loud>quiet*2 and after<3


def test_beat_glow_brightens_only_when_loud(tmp_path):
    import numpy as np
    src=str(tmp_path/'a.mp4');out=str(tmp_path/'o.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',"color=gray:s=160x90:r=30:d=3",'-f','lavfi','-i',"aevalsrc='if(between(t,1.0,1.8),0.6,0.02)*sin(2*PI*300*t)':s=16000:d=3",'-c:v','libx264','-crf','10','-c:a','aac','-t','3',src],check=True)
    r=apply('beat-glow',src,out,.2,2.5,intensity=2);assert r['tool']=='beat-glow'
    def m(p,t):return np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',p,'-frames:v','1','-pix_fmt','gray','-f','rawvideo','-']),np.uint8).mean()
    assert m(out,1.4)>m(src,1.4)+15 and abs(m(out,.5)-m(src,.5))<8 and abs(m(out,2.8)-m(src,2.8))<3


def test_beat_split_separates_channels_only_when_loud(tmp_path):
    import numpy as np
    src=str(tmp_path/'a.mp4');out=str(tmp_path/'o.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',"color=black:s=320x180:r=30:d=3,drawbox=x=140:y=60:w=40:h=60:color=white:t=fill",'-f','lavfi','-i',"aevalsrc='if(between(t,1.0,1.8),0.6,0.02)*sin(2*PI*300*t)':s=16000:d=3",'-c:v','libx264','-crf','10','-pix_fmt','yuv444p','-c:a','aac','-t','3',src],check=True)
    r=apply('beat-split',src,out,.2,2.5,intensity=2);assert r['tool']=='beat-split'
    def sep(t):
        a=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',out,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']),np.uint8).reshape(180,320,3)[90].astype(float)
        return abs(np.argmax(a[:,0]>128)-np.argmax(a[:,2]>128))
    assert sep(1.4)>=3 and sep(.5)<=1 and sep(2.8)==0


def test_jump_punch_is_a_hard_step(tmp_path):
    import numpy as np
    src=str(tmp_path/'a.mp4');out=str(tmp_path/'o.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',"nullsrc=s=320x180:r=30:d=3,format=gray,geq=lum='if(between(X,110,210),255,0)',format=yuv420p",'-c:v','libx264','-crf','10','-t','3',src],check=True)
    r=apply('jump-punch',src,out,1.0,1.0,intensity=2);assert r['tool']=='jump-punch'
    def width(t):
        a=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',out,'-frames:v','1','-pix_fmt','gray','-f','rawvideo','-']),np.uint8).reshape(180,320)[90]
        return (a>128).sum()
    before,at,inside,after=width(.9),width(1.05),width(1.9),width(2.2)
    assert abs(before-100)<4 and abs(after-100)<4 and abs(at-inside)<4 and inside>before*1.25


def test_audio_visualizer_draws_only_in_window_and_needs_audio(tmp_path):
    import numpy as np
    src=str(tmp_path/'a.mp4');out=str(tmp_path/'o.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=black:s=320x180:r=30:d=3','-f','lavfi','-i','sine=f=300:d=3','-c:v','libx264','-c:a','aac','-t','3',src],check=True)
    r=apply('audio-visualizer',src,out,1.0,1.0);assert r['tool']=='audio-visualizer'
    def m(t):return np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',out,'-frames:v','1','-pix_fmt','gray','-f','rawvideo','-']),np.uint8).mean()
    assert m(1.5)>m(.5)+1 and m(2.5)<m(1.5)
    silent=str(tmp_path/'s.mp4');subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=black:s=64x64:r=30:d=2','-c:v','libx264',silent],check=True)
    with pytest.raises(ValueError):apply('audio-visualizer',silent,str(tmp_path/'x.mp4'),.2,1)


def test_reaction_split_stacks_and_mixes_both_audios(tmp_path):
    import numpy as np
    a=str(tmp_path/'a.mp4');b=str(tmp_path/'b.mp4');out=str(tmp_path/'o.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=red:s=160x90:r=30:d=2','-f','lavfi','-i','sine=f=300:d=2','-c:v','libx264','-c:a','aac','-t','2',a],check=True)
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=blue:s=160x90:r=30:d=3','-f','lavfi','-i','sine=f=900:d=3','-c:v','libx264','-c:a','aac','-t','3',b],check=True)
    r=apply('reaction-split',a,out,second=b);p=probe(out)
    assert r['tool']=='reaction-split' and p.height>=2*90 and p.width==160 and abs(p.duration-2)<.1 and p.has_audio
    px=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss','1','-i',out,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']),np.uint8).reshape(p.height,160,3)
    assert px[20,80,0]>200 and px[-20,80,2]>200
    pcm=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',out,'-t','1.5','-f','s16le','-ac','1','-ar','16000','-']),np.int16).astype(float)
    spec=abs(np.fft.rfft(pcm));f=np.fft.rfftfreq(len(pcm),1/16000)
    assert spec[(abs(f-300)<30)].max()>spec.max()*.25 and spec[(abs(f-900)<30)].max()>spec.max()*.25


def test_pip_frame_shows_border_inside_window_only(tmp_path):
    import numpy as np
    a=str(tmp_path/'a.mp4');b=str(tmp_path/'b.mp4');out=str(tmp_path/'o.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=black:s=320x180:r=30:d=3','-c:v','libx264','-t','3',a],check=True)
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=blue:s=160x90:r=30:d=3','-c:v','libx264','-t','3',b],check=True)
    r=apply('pip-frame',a,out,1.0,1.0,second=b);assert r['tool']=='pip-frame'
    def fr(t):return np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',out,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']),np.uint8).reshape(180,320,3).astype(int)
    inside,before,after=fr(1.5),fr(.5),fr(2.5)
    assert (inside[...,2]>150).sum()>1500 and (inside>200).all(axis=2).sum()>100 and before.max()<5 and after.max()<5


@pytest.mark.parametrize('name',['beat-zoom','beat-shake','jump-punch','beat-split','beat-glow','audio-visualizer'])
def test_trend_and_reactive_moves_handle_rotated_phone_video(tmp_path,name):
    src=str(tmp_path/'a.mp4');rot=str(tmp_path/'r.mp4');out=str(tmp_path/'o.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=s=320x180:r=30:d=3','-f','lavfi','-i',"aevalsrc='if(between(t,1,1.8),0.6,0.05)*sin(2*PI*300*t)':s=16000:d=3",'-c:v','libx264','-c:a','aac','-t','3',src],check=True)
    subprocess.run(['ffmpeg','-v','error','-display_rotation','90','-i',src,'-c','copy',rot],check=True)
    apply(name,rot,out,.3,1.5,intensity=1)
    p=probe(out);assert (p.width,p.height)==(180,320)
