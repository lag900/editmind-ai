import importlib.util
import json
from pathlib import Path
import subprocess
import pytest

spec = importlib.util.spec_from_file_location('sampler', Path(__file__).resolve().parents[1] / 'scripts/toolkit_sampler.py')
sampler = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sampler)


def test_manifest_guards(tmp_path):
    p = tmp_path / 'local.mp4'
    p.touch()
    for entries in [[], [{'path': str(p), 'label': 'bad\ntext'}],
                    [{'path': str(p), 'label': 'label', 'seconds': float('nan')}],
                    [{'path': str(p), 'label': 'label', 'seconds': 6}] * 6]:
        with pytest.raises(ValueError):
            sampler.validate(entries)
    assert sampler.validate([{'path': str(p), 'label': 'good'}])[0]['seconds'] == 3


def test_real_sampler_silent_duration_and_no_clobber(tmp_path):
    source = tmp_path / 'source.mp4'
    subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'color=red:s=160x90:r=30:d=1',
                    '-f', 'lavfi', '-i', 'sine=duration=1', '-c:v', 'libx264', '-c:a', 'aac', str(source)], check=True)
    manifest = tmp_path / 'manifest.json'
    manifest.write_text(json.dumps([{'path': str(source), 'label': 'W' * 48, 'seconds': .5},
                                    {'path': str(source), 'label': 'Second tool', 'seconds': .5}]))
    output = tmp_path / 'output.mp4'
    facts = sampler.build(manifest, output)
    assert facts['sections'] == 2
    assert abs(facts['seconds'] - 1) < .04
    streams = json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', str(output)]))['streams']
    assert [s['codec_type'] for s in streams] == ['video']
    assert (streams[0]['width'], streams[0]['height']) == (960, 640)
    before = output.read_bytes()
    with pytest.raises(ValueError, match='existing'):
        sampler.build(manifest, output)
    assert output.read_bytes() == before
    manifest.write_text(json.dumps([{'path': str(source), 'label': 'Too long', 'seconds': 2}]))
    with pytest.raises(ValueError, match='exceeds'):
        sampler.build(manifest, tmp_path / 'bad.mp4')
    assert not (tmp_path / 'bad.mp4').exists()
