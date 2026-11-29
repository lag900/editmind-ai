"""Exercise the outer driver, including source-bound review preservation."""
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace
import pytest


def driver():
    spec=importlib.util.spec_from_file_location('run_local',Path('scripts/run_local.py'))
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize('same_source',[True,False])
def test_review_survives_asr_upgrade_only_for_same_source(monkeypatch,tmp_path,same_source):
    module=driver();source=tmp_path/'input.mp4';source.write_bytes(b'new source')
    out=tmp_path/'output';out.mkdir()
    key=hashlib.sha256(source.read_bytes()).hexdigest() if same_source else 'different-source'
    (out/'source_sha256.txt').write_text(key)
    (out/'audio.wav').write_bytes(b'audio')
    (out/'clip_transcript_small.json').write_text(json.dumps({'settings':{'vad_filter':True}}))
    corrected=out/'clip_transcript_corrected.json'
    original=json.dumps({'caption_reviewed':True,'segments':[{'text':'human reviewed words'}]})
    corrected.write_text(original)
    audit=out/'clip_transcript_audit.json';audit.write_text('human review audit')
    (out/'clip_sc.json').write_text('{}')
    monkeypatch.setattr(module,'pick_device',lambda:'cpu')
    monkeypatch.setattr(sys,'argv',['run_local.py',str(source),str(out),'--draft'])
    import editmind.transcribe
    monkeypatch.setattr(editmind.transcribe,'transcribe',lambda *a,**k:SimpleNamespace(
        to_dict=lambda:{'segments':[],'settings':{'vad_filter':False}}))
    def run(cmd,**kwargs):
        if cmd[0]=='ffmpeg':Path(cmd[-1]).write_bytes(b'regenerated audio')
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(module.subprocess,'run',run)
    assert module.main()==0
    assert corrected.exists() is same_source
    if same_source:
        assert corrected.read_text()==original
        assert audit.read_text()=='human review audit'
        assert not list(out.glob('clip_transcript_corrected.json.*.bak'))
    else:
        assert list(out.glob('clip_transcript_corrected.json.source-change-*.bak'))
    assert not (out/'clip_sc.json').exists()
