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
    c=catalog();assert len(c['transitions'])==23
    assert len(set(TRANSITIONS.values()))==20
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
