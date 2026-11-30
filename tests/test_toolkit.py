import json
import subprocess
import pytest
from editmind.toolkit import TRANSITIONS,catalog,transition,cut_gaps,destination
from editmind.media import probe

@pytest.fixture(scope='module')
def pair(tmp_path_factory):
    root=tmp_path_factory.mktemp('toolkit')
    sources=[]
    for n,color in enumerate(['red','blue']):
        p=root/f'{n}.mp4'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',f'color={color}:s=160x90:r=30:d=2',
                        '-c:v','libx264',str(p)],check=True);sources.append(str(p))
    return root,sources

@pytest.mark.parametrize('name',list(TRANSITIONS))
def test_every_transition_really_renders(pair,name):
    root,sources=pair;out=str(root/(name+'.mp4'))
    result=transition(*sources,out,name,width=160,height=90)
    assert abs(result['duration']-3.6)<.1
    assert probe(out).width==160


def test_catalog_does_not_claim_two_hundred():
    c=catalog();assert len(c['transitions'])==38
    assert len(set(TRANSITIONS.values()))==25
    assert c['planned_transition_target']==200


def test_output_protected(pair):
    root,sources=pair
    with pytest.raises(ValueError):destination(sources[0],sources[0])
    with pytest.raises(ValueError):destination(sources[0],sources[1])


def test_real_gap_cut_removes_silence_but_keeps_quiet_tone(tmp_path):
    src=str(tmp_path/'gaps.mp4');out=str(tmp_path/'cut.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=green:s=160x90:r=30:d=5',
                    '-f','lavfi','-i',"sine=f=440:r=16000:d=5",
                    '-af',"volume='if(between(t,1,3),0,0.02)':eval=frame",
                    '-c:v','libx264','-c:a','pcm_s16le','-f','matroska',src],check=True)
    result=cut_gaps(src,out)
    assert result['removed_seconds']>1
    assert result['output_duration']>2
    assert result['activity_guard']['threshold_db']==-60
    assert result['status']=='trimmed'
    assert result['audio_diagnostics']['candidate_silent_gaps']>=1


def test_whip_recipe_renders(pair):
    root,sources=pair
    result=transition(*sources,str(root/'whip.mp4'),'whip-pan',width=160,height=90)
    assert abs(result['duration']-3.6)<.1
    assert result['engine']=='original slide+blur recipe over FFmpeg'


def test_no_safe_gap_is_reported_honestly(tmp_path):
    src=str(tmp_path/'active.mp4');out=str(tmp_path/'out.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=green:s=160x90:r=30:d=2',
                    '-f','lavfi','-i','sine=f=440:r=16000:d=2','-c:v','libx264','-c:a','aac',src],check=True)
    result=cut_gaps(src,out)
    assert result['status']=='unchanged_no_safe_gaps'
    assert result['removed_seconds']==0
    assert result['unchanged_payload']
    from pathlib import Path
    assert Path(src).read_bytes()==Path(out).read_bytes()
    assert result['audio_diagnostics']['frames_below_guard_pct']<1


def test_staging_cleanup_and_race_protection(tmp_path):
    from editmind.toolkit import staged_output,run_ffmpeg
    out=tmp_path/'result.mp4'
    with pytest.raises(RuntimeError):
        with staged_output(out) as stage:
            from pathlib import Path
            Path(stage).write_bytes(b'partial')
            raise RuntimeError('failed render')
    assert not out.exists() and not list(tmp_path.glob('.*stage*'))
    with pytest.raises(FileExistsError):
        with staged_output(out) as stage:
            Path(stage).write_bytes(b'new render')
            out.write_bytes(b'other writer')
    assert out.read_bytes()==b'other writer'
    assert not list(tmp_path.glob('.*stage*'))
    bad=tmp_path/'bad.mp4'
    with pytest.raises(subprocess.CalledProcessError):run_ffmpeg(['-f','lavfi','-i','invalid_filter',bad])
    assert not bad.exists() and not list(tmp_path.glob('.*stage*'))


@pytest.mark.parametrize('name',['zoom-through','tile-reveal'])
@pytest.mark.parametrize('audio',[True,False])
def test_authored_join_pixels_duration_audio(tmp_path,name,audio):
    import numpy as np
    sources=[]
    for i,color in enumerate(['red','blue']):
        p=str(tmp_path/f'{i}.mp4')
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',f'color={color}:s=160x90:r=30:d=2',
                        *(['-f','lavfi','-i',f'sine=f={400+i*200}:d=2'] if audio else []),
                        '-c:v','libx264',*(['-c:a','aac'] if audio else []),p],check=True)
        sources.append(p)
    out=str(tmp_path/'joined.mp4')
    result=transition(*sources,out,name,seconds=.8,length=2,width=160,height=90)
    assert abs(result['duration']-3.2)<.04
    assert probe(out).has_audio==audio
    def frame(t):
        return np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',out,
                              '-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']),np.uint8).reshape(90,160,3).astype(float)
    assert frame(1)[...,0].mean()>230 and frame(2.2)[...,2].mean()>230
    early,late=frame(1.4),frame(1.8)
    for im in [early,late]:
        assert np.min(np.max(im,axis=2))>200  # no black wedges or opacity fade
    if name=='zoom-through':
        assert early[...,0].mean()>230 and late[...,2].mean()>230
    else:
        assert early[...,2].mean()<late[...,2].mean()
        assert early[...,2].mean()>10 and late[...,0].mean()>10


def test_luma_matte_order_endpoints_and_source_protection(pair,tmp_path):
    from PIL import Image
    import numpy as np
    root,sources=pair;mask=tmp_path/'mask.png'
    im=Image.new('L',(160,90),255);im.paste(0,(0,0,80,90));im.save(mask)
    out=str(tmp_path/'luma.mp4')
    result=transition(*sources,out,'luma-reveal',seconds=.8,length=2,width=160,height=90,matte=str(mask))
    assert abs(result['duration']-3.2)<.04 and not probe(out).has_audio
    def frame(t):
        return np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',out,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']),np.uint8).reshape(90,160,3)
    assert frame(1)[...,0].mean()>240
    mid=frame(1.6);assert mid[:,10:70,2].mean()>240 and mid[:,90:150,0].mean()>240
    assert frame(2.2)[...,2].mean()>240
    with pytest.raises(ValueError):transition(*sources,str(mask),'luma-reveal',matte=str(mask))
    with pytest.raises(ValueError):transition(*sources,str(tmp_path/'bad.mp4'),'luma-reveal')


def test_cli_transition_source_start_parity(tmp_path):
    sources=[]
    for i in range(2):
        p=str(tmp_path/f'{i}.mp4');sources.append(p)
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=red:s=160x90:r=30:d=1',
                        '-f','lavfi','-i','color=blue:s=160x90:r=30:d=2','-filter_complex','[0:v][1:v]concat=n=2:v=1:a=0[v]',
                        '-map','[v]','-c:v','libx264',p],check=True)
    out=str(tmp_path/'cli.mp4')
    import sys
    subprocess.run([sys.executable,'-m','editmind.toolkit','transition',*sources,out,'--name','wipe','--a-start','1.2','--b-start','1.1','--length','1','--seconds','.4'],check=True,capture_output=True)
    import numpy as np
    data=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss','0.1','-i',out,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']),np.uint8).reshape(-1,3)
    assert data[:,2].mean()>240 and data[:,0].mean()<5


def test_luma_audio_and_invalid_image(tmp_path):
    from PIL import Image
    sources=[]
    for i in range(2):
        p=str(tmp_path/f'{i}.mp4');sources.append(p)
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=red:s=160x90:r=30:d=2',
                        '-f','lavfi','-i',f'sine=f={400+i*200}:d=2','-c:v','libx264','-c:a','aac',p],check=True)
    mask=tmp_path/'mask.png';Image.new('L',(20,20),128).save(mask)
    out=str(tmp_path/'luma.mp4');transition(*sources,out,'luma-reveal',width=160,height=90,matte=str(mask))
    assert probe(out).has_audio
    invalid=tmp_path/'bad.gif';Image.new('L',(20,20)).save(invalid)
    with pytest.raises(ValueError,match='PNG/JPEG'):
        transition(*sources,str(tmp_path/'bad.mp4'),'luma-reveal',matte=str(invalid))
    assert not (tmp_path/'bad.mp4').exists()


@pytest.mark.parametrize('name',['clock-wipe','wavy-wipe','diamond-iris','glitch-blocks','checker-flip','spiral-wipe','zigzag-wipe','bar-slide','ring-steps'])
def test_expression_transitions_progress_and_endpoints(tmp_path,name):
    import numpy as np
    sources=[]
    for i,color in enumerate(['red','blue']):
        p=str(tmp_path/f'{i}.mp4')
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',f'color={color}:s=160x90:r=30:d=2','-c:v','libx264',p],check=True);sources.append(p)
    out=str(tmp_path/'j.mp4');result=transition(*sources,out,name,seconds=.8,length=2,width=160,height=90)
    assert abs(result['duration']-3.2)<.04
    def frame(t):
        return np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',out,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']),np.uint8).reshape(90,160,3).astype(float)
    assert frame(1)[...,0].mean()>230 and frame(2.2)[...,2].mean()>230
    blue=[frame(t)[...,2].mean() for t in (1.3,1.5,1.7,1.9)]
    assert blue[-1]>blue[0]+10 and blue==sorted(blue)
    for t in (1.5,1.7):
        im=frame(t);assert (np.max(im,axis=2)>150).mean()>.93  # hard edges only; no black wedges


@pytest.mark.parametrize('name',['reactive-spiral','reactive-glitch'])
def test_preset_chains_move_then_transition(tmp_path,name):
    from editmind.presets import run_preset
    a=str(tmp_path/'a.mp4');b=str(tmp_path/'b.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=s=160x90:r=30:d=3','-f','lavfi','-i',"aevalsrc='if(between(t,1,1.8),0.6,0.05)*sin(2*PI*300*t)':s=16000:d=3",'-c:v','libx264','-c:a','aac','-t','3',a],check=True)
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=blue:s=160x90:r=30:d=3','-f','lavfi','-i','sine=f=440:d=3','-c:v','libx264','-c:a','aac','-t','3',b],check=True)
    out=str(tmp_path/'o.mp4');r=run_preset(name,a,b,out,seconds=.5,length=2.5,width=160,height=90)
    assert r['tool']=='preset' and len(r['steps'])==2 and abs(r['duration']-4.5)<.05 and probe(out).has_audio
    silent=str(tmp_path/'s.mp4');subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=black:s=160x90:r=30:d=3','-c:v','libx264',silent],check=True)
    with pytest.raises(ValueError,match='audio'):run_preset(name,silent,b,str(tmp_path/'x.mp4'),length=2.5,width=160,height=90)
