from pathlib import Path
import pytest
from editmind import hyperframes_backend as hf


def test_local_render_disables_telemetry_and_no_network_install(monkeypatch):
    calls=[]
    monkeypatch.setattr(hf.subprocess,'run',lambda *a,**k:calls.append((a,k)))
    hf.render_overlay('/local/cli.mjs','/project','/output.mov','/usr/bin/google-chrome')
    cmd=calls[0][0][0];env=calls[0][1]['env']
    assert cmd[:2]==['node','/local/cli.mjs']
    assert 'npx' not in cmd and 'cloud' not in cmd
    assert env['HYPERFRAMES_NO_TELEMETRY']=='1' and env['DO_NOT_TRACK']=='1'
    assert '--workers' in cmd and '--no-best-effort' in cmd


def test_composite_keeps_original_speech(monkeypatch,tmp_path):
    calls=[]
    def encode(*a, **k):
        calls.append((a,k))
        Path(a[0][-1]).write_bytes(b'encoded')
    monkeypatch.setattr(hf.subprocess,'run',encode)
    out=tmp_path/'out.mp4'
    hf.composite('/source.mp4','/overlay.mov',str(out),9,4)
    cmd=calls[0][0][0]
    assert cmd[cmd.index('-c:a')+1]=='copy'
    assert '0:a?' in cmd and '9' in cmd
    assert out.with_suffix('.hyperframes.json').exists()


def test_source_and_invalid_interval_refused(tmp_path):
    p=str(tmp_path/'source.mp4')
    with pytest.raises(ValueError):hf.composite(p,'x',p,0,4)
    with pytest.raises(ValueError):hf.composite(p,'x','y',-1,4)


@pytest.mark.parametrize('start,duration', [(float('nan'),4),(0,float('inf')),(-1,4),(0,0)])
def test_nonfinite_intervals_refused(start,duration):
    with pytest.raises(ValueError):hf.composite('a','b','c',start,duration)

def test_overlay_cannot_be_overwritten(tmp_path):
    p=str(tmp_path/'overlay.mov')
    with pytest.raises(ValueError):hf.composite('source',p,p,0,4)

def test_hardlink_input_cannot_be_overwritten(tmp_path):
    source=tmp_path/'source.mp4';source.write_bytes(b'original')
    out=tmp_path/'out.mp4';out.hardlink_to(source)
    with pytest.raises(ValueError):hf.composite(str(source),'overlay',str(out),0,4)
    assert source.read_bytes()==b'original'

def test_encode_failure_preserves_existing_output(monkeypatch,tmp_path):
    out=tmp_path/'out.mp4';out.write_bytes(b'good')
    def fail(*a,**k):
        Path(a[0][-1]).write_bytes(b'partial')
        raise hf.subprocess.CalledProcessError(1,a[0])
    monkeypatch.setattr(hf.subprocess,'run',fail)
    with pytest.raises(hf.subprocess.CalledProcessError):
        hf.composite('source','overlay',str(out),0,4)
    assert out.read_bytes()==b'good'
    assert not list(tmp_path.glob('.hyperframes-*'))

def test_build_rejects_before_render_if_source_overwritten(tmp_path):
    p=str(tmp_path/'input.mp4')
    with pytest.raises(ValueError):hf.build(p,p,'cli','browser',0)

@pytest.mark.parametrize('width,height,duration,start', [(640,360,8,0),(1280,720,3,0),(1280,720,8,5)])
def test_build_refuses_bad_geometry_or_interval(monkeypatch,tmp_path,width,height,duration,start):
    import json
    paths=[]
    for name in ('source','cli','browser'):
        p=tmp_path/name;p.write_bytes(b'local');paths.append(str(p))
    class Probe:
        stdout=json.dumps({'streams':[{'codec_type':'video','width':width,'height':height}],
                           'format':{'duration':str(duration)}})
    monkeypatch.setattr(hf.subprocess,'run',lambda *a,**k:Probe())
    monkeypatch.setattr(hf,'render_overlay',lambda *a:pytest.fail('must not render'))
    with pytest.raises(ValueError):hf.build(paths[0],str(tmp_path/'out.mp4'),paths[1],paths[2],start)


def test_real_silent_composite_keeps_duration_and_no_audio(tmp_path):
    import json
    source=tmp_path/'source.mp4';overlay=tmp_path/'overlay.mov';out=tmp_path/'out.mp4'
    hf.subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=blue:s=160x90:r=10:d=2',
                       '-c:v','libx264','-pix_fmt','yuv420p',str(source)],check=True)
    hf.subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=red:s=20x20:r=10:d=1',
                       '-c:v','qtrle',str(overlay)],check=True)
    hf.composite(str(source),str(overlay),str(out),.5,1)
    result=hf.subprocess.run(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(out)],
                             capture_output=True,text=True,check=True)
    data=json.loads(result.stdout)
    assert abs(float(data['format']['duration'])-2)<.12
    assert all(s['codec_type']!='audio' for s in data['streams'])
    def pixel(t):
        return hf.subprocess.run(['ffmpeg','-v','error','-ss',str(t),'-i',str(out),
                                  '-frames:v','1','-vf','crop=2:2:0:0,format=rgb24','-f','rawvideo','-'],
                                 capture_output=True,check=True).stdout[:3]
    before,during,after=pixel(.2),pixel(.8),pixel(1.8)
    assert before[2]>before[0]+100 and after[2]>after[0]+100
    assert during[0]>during[2]+100


def test_full_scene_uses_alpha_transition_not_audio_change(monkeypatch,tmp_path):
    calls=[]
    def encode(cmd,**kwargs):
        calls.append(cmd);Path(cmd[-1]).write_bytes(b'encoded')
    monkeypatch.setattr(hf.subprocess,'run',encode)
    hf.composite('source','scene',str(tmp_path/'out.mp4'),16.2,8,fade=True)
    cmd=calls[0];filt=cmd[cmd.index('-filter_complex')+1]
    assert 'fade=t=in' in filt and 'fade=t=out' in filt
    assert 'setpts=PTS+16.2/TB' in filt
    assert '-itsoffset' not in cmd and cmd[cmd.index('-c:a')+1]=='copy'


def test_scene_registry_has_distinct_modes():
    assert hf.SCENES['ai-video']['duration']==8
    assert hf.SCENES['ai-video']['mode']=='full-screen'
    assert hf.SCENES['ai-network']['mode']=='overlay'
