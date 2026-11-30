from types import SimpleNamespace
from editmind.display_geometry import dimensions


def test_anamorphic_fit_cover_and_invalid_sar():
    info=SimpleNamespace(width=320,height=240,raw={'streams':[{'codec_type':'video','sample_aspect_ratio':'4:3'}]})
    assert dimensions(info,720,1280)==(720,404)
    w,h=dimensions(info,720,1280,cover=True);assert w>=720 and h>=1280
    w,h=dimensions(info,480,480,upscale=False);assert abs(w/h-16/9)<.02
    info.raw['streams'][0]['sample_aspect_ratio']='N/A'
    assert dimensions(info,320,240)==(320,240)


def test_fit_and_split_anamorphic_square_pixels(tmp_path):
    import subprocess
    import numpy as np
    from editmind.toolkit import simple
    from editmind.modern_moves import apply
    from editmind.media import probe
    src=tmp_path/'ana.mp4';fit=tmp_path/'fit.mp4';split=tmp_path/'split.mp4'
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=s=320x240:r=30:d=1,setsar=4/3','-c:v','libx264',str(src)],check=True)
    simple('fit-720p',str(src),str(fit));apply('split-screen',str(src),str(split),0,.5,second=str(src))
    f=probe(str(fit));s=probe(str(split))
    assert (f.width,f.height)==(1280,720)
    assert f.raw['streams'][0]['sample_aspect_ratio']=='1:1'
    assert s.raw['streams'][0]['sample_aspect_ratio']=='1:1'
    assert abs(s.width/s.height-16/9)<.02
    def frame(p,vf):return np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',str(p),'-vf',vf,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']),np.uint8).astype(float)
    # Each half contains a complete16:9 image at the expected fitted height.
    w,h=dimensions(probe(str(src)),s.width//2,s.height)
    assert np.abs(frame(src,f'scale={w}:{h},setsar=1')-frame(split,f'crop={w}:{h}:0:{(s.height-h)//2}:exact=1')).mean()<15
