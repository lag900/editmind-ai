import os
from pathlib import Path
from types import SimpleNamespace
import pytest
from editmind import filter_checks as fc


def test_real_installed_and_required():
    filters=fc.installed()
    assert {'scale','overlay','geq'}<=filters
    assert fc.verify('halftone')['checked_filters']==['blend','geq']


def test_missing_filter_refuses_before_render(monkeypatch):
    monkeypatch.setattr(fc,'installed',lambda:frozenset({'scale','pad'}))
    with pytest.raises(ValueError,match='rgbashift.*No render started'):
        fc.verify('rgb-accent')
    assert fc.verify('fit-720p')['checked_filters']==['pad','scale']


def test_cache_rechecks_changed_executable(tmp_path,monkeypatch):
    executable=tmp_path/'ffmpeg';executable.write_text('first')
    monkeypatch.setattr(fc.shutil,'which',lambda name:str(executable))
    calls=[]
    def fake(*args,**kwargs):
        calls.append(1);return SimpleNamespace(stdout=' T.. scale V->V scale\n ... geq V->V expression\n')
    monkeypatch.setattr(fc.subprocess,'run',fake);fc._installed.cache_clear()
    assert 'geq' in fc.installed();fc.installed();assert len(calls)==1
    executable.write_text('changed executable');fc.installed();assert len(calls)==2
    fc._installed.cache_clear()


def test_workload_is_not_time_prediction():
    w=fc.workload('halftone',SimpleNamespace(width=1280,height=720,fps=30,duration=5))
    assert w['source_megapixel_frames']==138.2
    assert 'remaining-time' in w['note']
    assert fc.workload('punch-zoom',None) is None
