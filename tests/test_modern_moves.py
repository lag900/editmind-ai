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

@pytest.mark.parametrize('name',MOVES)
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
