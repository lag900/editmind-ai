from types import SimpleNamespace
from editmind.display_geometry import dimensions


def test_anamorphic_fit_cover_and_invalid_sar():
    info=SimpleNamespace(width=320,height=240,raw={'streams':[{'codec_type':'video','sample_aspect_ratio':'4:3'}]})
    assert dimensions(info,720,1280)==(720,404)
    w,h=dimensions(info,720,1280,cover=True);assert w>=720 and h>=1280
    w,h=dimensions(info,480,480,upscale=False);assert abs(w/h-16/9)<.02
    info.raw['streams'][0]['sample_aspect_ratio']='N/A'
    assert dimensions(info,320,240)==(320,240)
