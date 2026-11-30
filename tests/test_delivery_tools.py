import subprocess
import numpy as np
import pytest
from editmind.delivery_tools import apply
from editmind.media import probe


def source(path,audio=True,duration=2):
    args=['ffmpeg','-v','error','-f','lavfi','-i',f'testsrc2=s=320x180:r=30:d={duration}']
    if audio:args+=['-f','lavfi','-i',f'sine=f=440:d={duration}','-c:a','aac']
    subprocess.run([*args,'-c:v','libx264',str(path)],check=True)


def test_portrait_keeps_whole_foreground_and_audio(tmp_path):
    src=tmp_path/'src.mp4';out=tmp_path/'out.mp4';source(src)
    r=apply('portrait-backdrop',str(src),str(out));info=probe(str(out))
    assert (info.width,info.height)==(720,1280) and info.has_audio
    assert abs(info.duration-2)<.05
    # Center band is fitted foreground, rather than zoomed/cropped source.
    def rgb(path,vf):
        return np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss','0.8','-i',str(path),'-vf',vf,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']),np.uint8).astype(float)
    assert np.abs(rgb(src,'scale=720:405')-rgb(out,'crop=720:405:0:436:exact=1')).mean()<18
    assert 'No subject tracking' in r['review']
    with pytest.raises(ValueError):apply('portrait-backdrop',str(src),str(out))


@pytest.mark.parametrize('audio',[True,False])
def test_fade_edges_has_black_ends_and_retains_duration(tmp_path,audio):
    src=tmp_path/'src.mp4';out=tmp_path/'out.mp4';source(src,audio)
    apply('fade-edges',str(src),str(out));info=probe(str(out))
    assert info.has_audio==audio and abs(info.duration-2)<.05
    data=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',str(out),'-vf','scale=1:1,format=gray','-f','rawvideo','-']),np.uint8)
    assert data[0]<3 and data[-1]<20 and data[30]>60
    if audio:
        samples=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',str(out),'-vn','-ar','48000','-ac','1','-f','f32le','-']),np.float32)
        rms=lambda a:np.sqrt(np.mean(a*a))
        assert rms(samples[:2400])<rms(samples[24000:26400])*.2
        assert rms(samples[93600:96000])<rms(samples[24000:26400])*.2


def test_anamorphic_portrait_uses_display_aspect(tmp_path):
    from editmind.display_geometry import dimensions
    src=tmp_path/'anamorphic.mp4';out=tmp_path/'out.mp4'
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=s=320x240:r=30:d=1,setsar=4/3','-c:v','libx264',str(src)],check=True)
    apply('portrait-backdrop',str(src),str(out));info=probe(str(out))
    assert info.raw['streams'][0]['sample_aspect_ratio']=='1:1'
    expected=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',str(src),'-vf','scale=720:404,setsar=1','-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']),np.uint8).astype(float)
    actual=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',str(out),'-vf','crop=720:404:0:438:exact=1','-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']),np.uint8).astype(float)
    assert np.abs(expected-actual).mean()<12
