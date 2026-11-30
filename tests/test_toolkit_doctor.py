import importlib.util
from pathlib import Path
import pytest
from editmind import toolkit_doctor


def test_real_doctor_smoke():
    result=toolkit_doctor.smoke()
    assert result['ok'] and len(result['renders'])==12
    assert all(r['ok'] for r in result['renders'])


def test_doctor_reports_failed_action(monkeypatch):
    from editmind import modern_moves
    def fail(*args,**kwargs):raise ValueError('synthetic failure')
    monkeypatch.setattr(modern_moves,'apply',fail)
    result=toolkit_doctor.smoke()
    assert not result['ok']
    assert sum(not r['ok'] for r in result['renders'])==9


def test_setup_platform_path_and_missing_ffmpeg(tmp_path,monkeypatch):
    spec=importlib.util.spec_from_file_location('setup_toolkit',Path(__file__).resolve().parents[1]/'scripts/setup_toolkit.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    monkeypatch.setattr(module.shutil,'which',lambda name:None)
    with pytest.raises(RuntimeError,match='FFmpeg check failed'):module.setup(tmp_path)
    assert not (tmp_path/'.venv-toolkit').exists()
    monkeypatch.setattr(module,'check_ffmpeg',lambda:([],['ok']))
    calls=[]
    monkeypatch.setattr(module.venv.EnvBuilder,'create',lambda self,target:None)
    monkeypatch.setattr(module.subprocess,'run',lambda args,**kwargs:calls.append(args))
    monkeypatch.setattr(module.sys,'platform','win32')
    module.setup(tmp_path)
    assert calls[0][0].endswith('Scripts/python.exe')
    assert calls[0][1:5]==['-m','pip','--disable-pip-version-check','install']
    assert calls[0][-1].endswith('requirements-toolkit.txt')
    assert calls[1][1:]==['-m','editmind.toolkit_doctor']
