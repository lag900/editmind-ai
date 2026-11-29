import json
import os
import subprocess
import sys


def test_renderer_rebuilds_base_when_timeline_changes(tmp_path):
    source = tmp_path/'source.mp4'
    subprocess.run(['ffmpeg','-y','-v','error','-f','lavfi','-i','testsrc2=s=320x180:r=30:d=2',
                    '-f','lavfi','-i','sine=f=250:r=16000:d=2','-c:v','libx264','-preset','ultrafast',
                    '-c:a','aac',str(source)],check=True)
    plan=tmp_path/'plan.json';tr=tmp_path/'transcript.json';tr.write_text(json.dumps({'segments':[]}))
    env=dict(os.environ)
    env.update({'CD_VIDEO':str(source),'CD_SC_PLAN':str(plan),'CD_TRANSCRIPT':str(tr),
                'CD_BASE':str(tmp_path/'base.mp4'),'CD_FINAL':str(tmp_path/'final.mp4'),
                'CD_MANIFEST':str(tmp_path/'manifest.json'),'CD_WORKDIR':str(tmp_path/'work'),
                'CD_CARDS':str(tmp_path/'cards'),'CD_RESTRAINED':'1','CD_MUSIC_BED':'0',
                'CD_REFRAME':'0','CD_ENHANCE_AUDIO':'0','CD_PREFILTER':'','CD_REUSE_FINAL':'0'})
    for duration in (2,1):
        plan.write_text(json.dumps({'clips':[{'source_start':0,'source_end':duration}],
                                    'profile':'natural','removed_seconds':0,'pacing_gate':'pass'}))
        run=subprocess.run([sys.executable,'scripts/creative_render.py'],env=env,capture_output=True,text=True,timeout=40)
        assert run.returncode==0,run.stderr
        m=json.loads((tmp_path/'manifest.json').read_text())
        assert abs(m['duration']-duration)<.15
        assert m['tracks']['V5']['rendered'] is False
    assert 'cache invalidated' in run.stdout
