import json
import subprocess
import sys
from pathlib import Path


def test_source_preserving_preview(tmp_path):
    source = tmp_path/'input.mp4'
    output = tmp_path/'output.mp4'
    subprocess.run(['ffmpeg','-v','error','-y','-f','lavfi','-i','testsrc2=s=320x180:r=30:d=2',
                    '-f','lavfi','-i','sine=f=250:r=16000:d=2','-c:v','libx264','-preset','ultrafast',
                    '-c:a','aac',str(source)],check=True)
    subprocess.run([sys.executable,'scripts/run_local.py',str(source),str(tmp_path/'review'),'--safe-preview'],check=True)
    output = tmp_path/'review'/'clip_preserved.mp4'
    m = json.loads(output.with_suffix('.json').read_text())
    assert m['cuts'] == [] and m['crop'] is None
    assert m['audible_quality_reviewed'] is False
    data = json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(output)]))
    assert abs(float(data['format']['duration'])-2)<.12
    assert data['streams'][0]['width']==320
    assert data['streams'][1]['sample_rate']=='48000'


def test_preview_refuses_source_overwrite(tmp_path):
    source=tmp_path/'source.mp4';source.write_bytes(b'original must survive')
    run=subprocess.run([sys.executable,'scripts/preserve_preview.py',str(source),str(source)],capture_output=True)
    assert run.returncode!=0
    assert source.read_bytes()==b'original must survive'
