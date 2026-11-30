import subprocess
import numpy as np
import pytest
from PIL import Image
from editmind.audio_tools import duck,waveform
from editmind.media import probe


def source(path):
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=s=160x90:r=30:d=3','-f','lavfi','-i','sine=f=440:d=3','-c:v','libx264','-c:a','aac',str(path)],check=True)


def test_duck_gain_recovers_and_video_is_identical(tmp_path):
    src=tmp_path/'src.mp4';out=tmp_path/'out.mp4';source(src)
    r=duck(str(src),str(out),.5,1.5,1)
    a=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',str(out),'-ar','48000','-ac','1','-f','f32le','-']),np.float32)
    rms=lambda t:np.sqrt(np.mean(a[int(t*48000):int((t+.1)*48000)]**2))
    assert .28<rms(1)/rms(.2)<.42
    assert .9<rms(2.5)/rms(.2)<1.1
    def video(p):return subprocess.check_output(['ffmpeg','-v','error','-i',str(p),'-map','0:v:0','-c','copy','-f','hash','-hash','sha256','-'])
    assert video(src)==video(out) and abs(probe(str(out)).duration-3)<.05
    assert r['gain_floor']==.35
    with pytest.raises(ValueError):duck(str(src),str(tmp_path/'bad.mp4'),.5,float('nan'))


def test_waveform_real_png_and_no_clobber(tmp_path):
    src=tmp_path/'src.mp4';out=tmp_path/'wave.png';source(src)
    r=waveform(str(src),str(out));im=Image.open(out)
    assert im.size==(1600,450) and r['duration']==3
    pixels=np.array(im);assert (pixels[70:340,:,1]>130).sum()>1000
    with pytest.raises(ValueError):waveform(str(src),str(out))
    with pytest.raises(ValueError):waveform(str(src),str(tmp_path/'bad.jpg'))
