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
