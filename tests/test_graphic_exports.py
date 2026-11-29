import subprocess
import pytest
from PIL import Image
from editmind.graphic_accents import logo_overlay,export_frame
from editmind.media import probe


def test_logo_frame_and_source_protection(tmp_path):
    src=str(tmp_path/'source.mp4');logo=str(tmp_path/'logo.png')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=blue:s=320x180:r=30:d=3','-f','lavfi','-i','sine=f=400:d=3','-c:v','libx264','-c:a','aac',src],check=True)
    Image.new('RGBA',(100,60),(255,0,0,255)).save(logo)
    out=str(tmp_path/'out.mp4');logo_overlay(src,logo,out,.5,1)
    assert abs(probe(out).duration-3)<.08 and probe(out).has_audio
    def audio_hash(path):
        return subprocess.check_output(['ffmpeg','-v','error','-i',path,'-map','0:a','-c:a','copy','-f','hash','-hash','sha256','-'])
    assert audio_hash(src)==audio_hash(out)
    badlogo=str(tmp_path/'logo.gif');Image.new('RGB',(20,20)).save(badlogo)
    with pytest.raises(ValueError):logo_overlay(src,badlogo,str(tmp_path/'badlogo.mp4'),.5,1)
    frame=str(tmp_path/'frame.png');export_frame(out,frame,1)
    with Image.open(frame) as im:
        assert im.size==(320,180)
        assert im.getpixel((260,30))[0]>180
    with pytest.raises(ValueError):logo_overlay(src,logo,logo)
    with pytest.raises(ValueError):export_frame(src,str(tmp_path/'bad.png'),4)
