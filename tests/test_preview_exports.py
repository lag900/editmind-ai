import subprocess
import pytest
from PIL import Image
from editmind.preview_exports import gif,mute
from editmind.media import probe


def source(path):
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=s=320x180:r=30:d=3','-f','lavfi','-i','sine=f=440:d=3','-c:v','libx264','-c:a','aac',str(path)],check=True)


def test_mute_drops_audio_copies_video(tmp_path):
    src=tmp_path/'src.mp4';out=tmp_path/'muted.mp4';source(src)
    mute(str(src),str(out));assert not probe(str(out)).has_audio
    def video(p):return subprocess.check_output(['ffmpeg','-v','error','-i',str(p),'-map','0:v:0','-c','copy','-f','hash','-hash','sha256','-'])
    assert video(src)==video(out)
    with pytest.raises(ValueError):mute(str(src),str(out))


def test_gif_real_frames_loop_and_bounded_size(tmp_path):
    src=tmp_path/'src.mp4';out=tmp_path/'preview.gif';source(src)
    gif(str(src),str(out),.5,1.5);im=Image.open(out)
    assert im.n_frames==18 and im.info['loop']==0
    assert max(im.size)<=480 and not probe(str(out)).has_audio
    assert abs(probe(str(out)).duration-1.5)<.1
    for start,duration in [(0,9),(-1,1),(2,2)]:
        with pytest.raises(ValueError):gif(str(src),str(tmp_path/'bad.gif'),start,duration)


def test_anamorphic_gif_has_square_pixel_display_geometry(tmp_path):
    src=tmp_path/'ana.mp4';out=tmp_path/'ana.gif'
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=s=320x240:r=30:d=1,setsar=4/3','-c:v','libx264',str(src)],check=True)
    gif(str(src),str(out),0,.5);im=Image.open(out)
    assert abs(im.width/im.height-16/9)<.02
    assert probe(str(out)).raw['streams'][0]['sample_aspect_ratio']=='1:1'
