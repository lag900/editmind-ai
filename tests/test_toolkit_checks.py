import subprocess
import pytest
from editmind.toolkit_checks import readiness,preflight


def test_readiness_is_not_quality_claim():
    r=readiness();assert r['checks']['font'];assert 'No GPU benchmark' in r['note']


def test_preflight_bad_source_and_interval(tmp_path):
    with pytest.raises(ValueError,match='not found'):preflight({'tool':'extract-clip','source':str(tmp_path/'missing.mp4'),'output':str(tmp_path/'out.mp4')})
    src=str(tmp_path/'src.mp4');subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=red:s=160x90:d=2','-c:v','libx264',src],check=True)
    d={'tool':'extract-clip','source':src,'output':str(tmp_path/'out.mp4'),'start':1,'duration':2}
    with pytest.raises(ValueError,match='interval'):preflight(d)
    d.update(tool='cut-gaps')
    with pytest.raises(ValueError,match='audio'):preflight(d)


def test_source_facts_measured(tmp_path):
    from editmind.toolkit_checks import source_facts
    src=str(tmp_path/'clip.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=red:s=160x90:r=30:d=2','-c:v','libx264',src],check=True)
    r=source_facts(src)
    assert r['duration']==2 and r['width']==160 and r['height']==90
    assert not r['has_audio'] and r['has_video']
