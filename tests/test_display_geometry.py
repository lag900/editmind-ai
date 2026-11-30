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


def test_right_angle_rotation_dimensions():
    info=SimpleNamespace(width=320,height=180,raw={'streams':[{'codec_type':'video','side_data_list':[{'side_data_type':'Display Matrix','rotation':90}]}]})
    assert dimensions(info,720,1280)==(720,1280)


def test_transition_anamorphic_not_squeezed(tmp_path):
    import subprocess
    import numpy as np
    from PIL import Image
    from editmind.toolkit import transition
    src=tmp_path/'ana.mp4';matte=tmp_path/'matte.png'
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=s=320x240:r=30:d=2,setsar=4/3','-c:v','libx264',str(src)],check=True)
    Image.linear_gradient('L').save(matte)
    for name in ['wipe','luma-reveal']:
        out=tmp_path/f'{name}.mp4'
        transition(str(src),str(src),str(out),name,seconds=.4,length=1,width=320,height=180,matte=str(matte))
        data=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',str(out),'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']),np.uint8).reshape(180,320,3)
        # Complete16:9 fills16:9 canvas, no false side pillars.
        assert data[:,4:12].mean()>30 and data[:,308:316].mean()>30


def test_rotated_portrait_render_geometry(tmp_path):
    import subprocess
    import numpy as np
    from editmind.delivery_tools import apply
    src=tmp_path/'landscape.mp4';rot=tmp_path/'rot.mp4';out=tmp_path/'portrait.mp4'
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=s=320x180:r=24:d=1','-c:v','libx264',str(src)],check=True)
    subprocess.run(['ffmpeg','-v','error','-display_rotation','90','-i',str(src),'-c','copy',str(rot)],check=True)
    apply("portrait-backdrop",str(rot),str(out))
    def frame(path,vf):
        return np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',str(path),'-vf',vf,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']),np.uint8).astype(float)
    # Entire portrait canvas is the correctly rotated foreground, not a
    # squeezed central strip with blurred filler above and below.
    assert np.abs(frame(rot,'scale=180:320,setsar=1')-frame(out,'scale=180:320')).mean()<10


def test_inset_and_logo_anamorphic_display_geometry(tmp_path):
    import subprocess
    import numpy as np
    from PIL import Image
    from editmind.modern_moves import apply
    from editmind.graphic_accents import logo_overlay
    from editmind.media import probe
    src=tmp_path/'ana.mp4';secondary=tmp_path/'second.mp4';logo=tmp_path/'logo.png'
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=0x606060:s=320x240:r=30:d=2,setsar=4/3','-c:v','libx264',str(src)],check=True)
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=white:s=320x240:r=30:d=2,setsar=4/3','-c:v','libx264',str(secondary)],check=True)
    Image.new('RGB',(160,90),'white').save(logo)
    for name in ['inset-reveal','logo-overlay']:
        out=tmp_path/f'{name}.mp4'
        if name=='inset-reveal':apply(name,str(src),str(out),.2,1.6,second=str(secondary),placement='upper-left')
        else:logo_overlay(str(src),str(logo),str(out),.2,1.6,'upper-left')
        info=probe(str(out));assert info.raw['streams'][0]['sample_aspect_ratio']=='1:1'
        assert abs(info.width/info.height-16/9)<.02
        a=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss','0.8','-i',str(out),'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']),np.uint8).reshape(info.height,info.width,3)
        yy,xx=np.where(a.mean(axis=2)>220)
        assert abs((xx.max()-xx.min()+1)/(yy.max()-yy.min()+1)-16/9)<.15


def test_blend_and_key_anamorphic_not_false_pillars(tmp_path):
    import subprocess
    import numpy as np
    from editmind.modern_moves import apply
    from editmind.media import probe
    src=tmp_path/'green.mp4';second=tmp_path/'white.mp4'
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=0x00ff00:s=320x240:r=30:d=2,setsar=4/3','-c:v','libx264',str(src)],check=True)
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=white:s=320x240:r=30:d=2,setsar=4/3','-c:v','libx264',str(second)],check=True)
    for name in ['blend-overlay','chroma-key']:
        out=tmp_path/f'{name}.mp4'
        apply(name,str(src),str(out),.2,1.6,second=str(second),intensity=2,similarity=.2)
        info=probe(str(out));assert info.raw['streams'][0]['sample_aspect_ratio']=='1:1'
        assert abs(info.width/info.height-16/9)<.02
        a=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss','0.8','-i',str(out),'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']),np.uint8).reshape(info.height,info.width,3)
        assert a[:,4:12].mean()>235 and a[:,-12:-4].mean()>235
        assert a[:2].mean()>235 and a[-2:].mean()>235


def test_pan_and_pixel_region_display_coordinates(tmp_path):
    import subprocess
    import numpy as np
    from editmind.modern_moves import apply
    from editmind.media import probe
    src=tmp_path/'ana.mp4'
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=s=320x240:r=30:d=2,setsar=4/3','-c:v','libx264',str(src)],check=True)
    def frame(path,vf='null'):
        return np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss','0.8','-i',str(path),'-vf',vf,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']),np.uint8).astype(float)
    w,h=dimensions(probe(str(src)),1280,960,upscale=False)
    base=frame(src,f'scale={w}:{h},setsar=1').reshape(h,w,3)
    pan=tmp_path/'pan.mp4';pixel=tmp_path/'pixel.mp4'
    apply('pan-scan',str(src),str(pan),.2,1.6,region=[0,0,1,1],pan_end=[0,0])
    apply('pixelate-region',str(src),str(pixel),.2,1.6,region=[.5,0,.5,1],intensity=2)
    for out in [pan,pixel]:
        info=probe(str(out));assert (info.width,info.height)==(w,h)
        assert info.raw['streams'][0]['sample_aspect_ratio']=='1:1'
    assert np.abs(frame(pan).reshape(h,w,3)-base).mean()<8
    fx=frame(pixel).reshape(h,w,3)
    assert np.abs(fx[:,10:w//2-10]-base[:,10:w//2-10]).mean()<8
    assert np.abs(fx[:,w//2+10:]-base[:,w//2+10:]).mean()>6


def test_focus_and_progress_display_coordinate_pixels(tmp_path):
    import subprocess
    import numpy as np
    from editmind.modern_moves import apply
    from editmind.media import probe
    src=tmp_path/'gray.mp4'
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=0x808080:s=320x240:r=30:d=2,setsar=4/3','-c:v','libx264',str(src)],check=True)
    for name in ['focus-window','progress-bar']:
        out=tmp_path/f'{name}.mp4';apply(name,str(src),str(out),.2,1.6,region=[0,0,.5,1])
        info=probe(str(out));assert info.raw['streams'][0]['sample_aspect_ratio']=='1:1'
        assert abs(info.width/info.height-16/9)<.02
        a=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-ss','1.0','-i',str(out),'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']),np.uint8).reshape(info.height,info.width,3)
        if name=='focus-window':
            assert a[30:100,30:180].mean()>120
            assert a[30:100,250:390].mean()<90
        else:
            # Midpoint at half time, not coded-width position after SAR reset.
            y=info.height-10
            assert a[y,40,1]>180 and a[y,300].mean()<100


def test_callout_stroke_slice_normalize_anamorphic_output(tmp_path):
    import subprocess
    from editmind.callout import apply_callout
    from editmind.stroke_slice import apply
    from editmind.media import probe
    src=tmp_path/'a.mp4'
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=0x808080:s=320x240:r=30:d=2,setsar=4/3','-c:v','libx264',str(src)],check=True)
    outs=[]
    apply_callout(str(src),str(tmp_path/'c.mp4'),.2,1.0,'Label');outs.append(tmp_path/'c.mp4')
    apply('stroke-reveal',str(src),str(tmp_path/'s.mp4'),.2,1.0,points=[[.1,.8],[.9,.2]]);outs.append(tmp_path/'s.mp4')
    apply('time-slice',str(src),str(tmp_path/'t.mp4'),.6,1.0);outs.append(tmp_path/'t.mp4')
    for o in outs:
        i=probe(str(o));st=i.raw['streams'][0]
        assert st.get('sample_aspect_ratio','1:1')=='1:1' and abs(i.width/i.height-16/9)<.02
