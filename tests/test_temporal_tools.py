import subprocess
import numpy as np
import pytest
from editmind.temporal_tools import freeze,shot_changes
from editmind.media import probe

@pytest.fixture
def clip(tmp_path):
    p=str(tmp_path/'clip.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',"color=black:s=160x90:r=30:d=3,drawbox=color=white:t=fill:enable='gte(t,1.5)'",'-f','lavfi','-i','sine=f=440:d=3','-c:v','libx264','-c:a','aac',p],check=True)
    return p

def test_freeze_hold_audio_and_duration(clip,tmp_path):
    out=str(tmp_path/'f.mp4');r=freeze(clip,out,1,1)
    assert abs(probe(out).duration-4)<.08
    a=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',out,'-ac','1','-ar','16000','-f','f32le','-']),np.float32)
    assert np.max(np.abs(a[18000:30000]))<.001
    assert np.max(np.abs(a[35000:40000]))>.05

def test_measured_boundary(clip,tmp_path):
    r=shot_changes(clip,str(tmp_path/'report.json'))
    assert r['count']==1 and abs(r['candidates'][0]['time']-1.5)<=.21
    with pytest.raises(ValueError):freeze(clip,str(tmp_path/'bad.mp4'),0,1)
    with pytest.raises(ValueError):shot_changes(clip,str(tmp_path/'bad.json'),float('nan'))


def test_freeze_resumed_picture_and_audio_shift_together(tmp_path):
    source=str(tmp_path/'marker.mp4');out=str(tmp_path/'frozen.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',"color=black:s=160x90:r=30:d=4,drawbox=color=white:t=fill:enable='between(t,2.5,2.7)'",'-f','lavfi','-i',r'aevalsrc=0.5*sin(2*PI*1000*t)*between(t\,2.5\,2.7):s=48000:d=4','-c:v','libx264','-c:a','aac',source],check=True)
    freeze(source,out,1.5,1)
    v=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',out,'-vf','scale=1:1,format=gray','-f','rawvideo','-']),np.uint8)
    a=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',out,'-ac','1','-ar','48000','-f','f32le','-']),np.float32)
    a=a[:len(a)//480*480];rms=np.sqrt(np.mean(a.reshape(-1,480)**2,axis=1))
    vo=np.flatnonzero(v>100)[0]/30;ao=np.flatnonzero(rms>.08)[0]/100
    assert abs(vo-3.5)<.04 and abs(ao-3.5)<.04
    assert abs(vo-ao)<.04


def test_extract_and_reverse_preserve_requested_range(tmp_path):
    from editmind.temporal_tools import excerpt
    src=str(tmp_path/'gradient.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',"nullsrc=s=160x90:r=30:d=4,geq=lum='255*T/4':cb=128:cr=128",'-f','lavfi','-i','sine=f=400:d=4','-c:v','libx264','-c:a','aac',src],check=True)
    values=[]
    for reverse in (False,True):
        out=str(tmp_path/('reverse.mp4' if reverse else 'extract.mp4'))
        r=excerpt(src,out,1,2,reverse)
        assert abs(r['duration']-2)<.08
        assert probe(out).has_audio== (not reverse)
        v=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',out,'-vf','scale=1:1,format=gray','-f','rawvideo','-']),np.uint8)
        assert (v[-1]>v[0]) != reverse
        values.append(v)
    assert abs(int(values[0][0])-int(values[1][-1]))<4
    with pytest.raises(ValueError):excerpt(src,str(tmp_path/'bad.mp4'),3,2)


def test_reverse_refuses_memory_heavy_request_before_decoding(tmp_path,monkeypatch):
    from editmind.temporal_tools import excerpt
    from types import SimpleNamespace
    import editmind.temporal_tools as tools
    monkeypatch.setattr(tools,'probe',lambda p:SimpleNamespace(duration=20,width=3840,height=2160))
    monkeypatch.setattr(tools,'run_ffmpeg',lambda args:pytest.fail('must refuse before decoding'))
    with pytest.raises(ValueError,match='buffer'):excerpt('unused',str(tmp_path/'huge.mp4'),0,2,True)
    with pytest.raises(ValueError,match='limited'):excerpt('unused',str(tmp_path/'long.mp4'),0,9,True)


def test_replay_repeats_selected_frames_and_audio(clip,tmp_path):
    from editmind.temporal_tools import replay
    out=str(tmp_path/'replay.mp4');r=replay(clip,out,.5,2)
    assert abs(r['duration']-4)<.08 and probe(out).has_audio
    v=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',out,'-vf','scale=1:1,format=gray','-f','rawvideo','-']),np.uint8)
    assert len(v)==120
    assert np.max(np.abs(v[:60].astype(float)-v[60:].astype(float)))<5
    with pytest.raises(ValueError):replay(clip,str(tmp_path/'bad.mp4'),2,2)
