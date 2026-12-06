import subprocess
import pytest
from editmind.toolkit_checks import readiness,preflight


def test_readiness_is_not_quality_claim():
    r=readiness();assert r['checks']['font'];assert 'No GPU benchmark' in r['note']


def test_preflight_bad_source_and_interval(tmp_path):
    with pytest.raises(ValueError,match='not found'):preflight({'tool':'extract-clip','source':str(tmp_path/'missing.mp4'),'output':str(tmp_path/'out.mp4')})
    src=str(tmp_path/'src.mp4');subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=red:s=160x90:d=2','-c:v','libx264',src],check=True)
    d={'tool':'extract-clip','source':src,'output':str(tmp_path/'out.mp4'),'start':1,'duration':2}
    with pytest.raises(ValueError,match='interval'):preflight(d)
    d.update(tool='cut-gaps')
    with pytest.raises(ValueError,match='audio'):preflight(d)


def test_source_facts_measured(tmp_path):
    from editmind.toolkit_checks import source_facts
    src=str(tmp_path/'clip.mp4')
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=red:s=160x90:r=30:d=2','-c:v','libx264',src],check=True)
    r=source_facts(src)
    assert r['duration']==2 and r['width']==160 and r['height']==90
    assert not r['has_audio'] and r['has_video']


class _FakeKey:
    def __enter__(self): return self
    def __exit__(self, *exc): return False


def _fake_winreg(value):
    import types
    mod = types.ModuleType('winreg')
    mod.HKEY_LOCAL_MACHINE = object()
    mod.OpenKey = lambda *a, **k: _FakeKey()
    mod.QueryValueEx = lambda key, name: (value, 4)
    return mod


def test_path_budget_projects_toolkit_names():
    from editmind.toolkit_checks import path_budget
    b = path_budget(['C:\\a\\b.mp4'])
    assert b['longest'] == len('C:\\a\\b.mp4')
    assert b['projected'] == b['longest'] + b['reserve']
    assert not b['over'] and b['path'] == 'C:\\a\\b.mp4'


def test_long_path_advice_on_windows_without_long_paths(monkeypatch):
    import sys
    from editmind import toolkit_checks as tc
    monkeypatch.setattr(sys, 'platform', 'win32')
    monkeypatch.setitem(sys.modules, 'winreg', _fake_winreg(0))
    long = 'C:\\Users\\Name\\Videos\\' + 'd' * 200 + '\\clip.mp4'
    status = tc.long_path_status([long])
    assert status['windows'] is True and status['long_paths_enabled'] is False
    assert status['budget']['over'] is True
    assert 'C:\\editmind' in status['advice'] and '260' in status['advice']


def test_long_path_silent_when_windows_long_paths_on(monkeypatch):
    import sys
    from editmind import toolkit_checks as tc
    monkeypatch.setattr(sys, 'platform', 'win32')
    monkeypatch.setitem(sys.modules, 'winreg', _fake_winreg(1))
    status = tc.long_path_status(['C:\\Users\\Name\\' + 'd' * 200 + '\\clip.mp4'])
    assert status['long_paths_enabled'] is True
    assert status['budget']['over'] is True and status['advice'] == ''


def test_long_path_elsewhere_has_no_260_limit(monkeypatch):
    import sys
    from editmind import toolkit_checks as tc
    monkeypatch.setattr(sys, 'platform', 'linux')
    status = tc.long_path_status(['/' + 'd' * 250 + '/x.mp4'])
    assert status['long_paths_enabled'] is None
    assert 'no 260' in status['advice']
