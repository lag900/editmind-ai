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
    monkeypatch.setattr(hf.subprocess,'run',lambda *a,**k:calls.append((a,k)))
    out=tmp_path/'out.mp4'
    hf.composite('/source.mp4','/overlay.mov',str(out),9,4)
    cmd=calls[0][0][0]
    assert cmd[cmd.index('-c:a')+1]=='copy'
    assert '0:a' in cmd and '9' in cmd
    assert out.with_suffix('.hyperframes.json').exists()


def test_source_and_invalid_interval_refused(tmp_path):
    p=str(tmp_path/'source.mp4')
    with pytest.raises(ValueError):hf.composite(p,'x',p,0,4)
    with pytest.raises(ValueError):hf.composite(p,'x','y',-1,4)
