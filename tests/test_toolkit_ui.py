"""Real loopback endpoint checks, no browser or cloud required."""
import json
import re
import socket
import subprocess
import sys
import time
import urllib.request
import urllib.error
import pytest


def test_local_ui_runs_action_and_denies_unauthorized_post(tmp_path):
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];sock.close()
    src=tmp_path/'source.mp4';out=tmp_path/'output.mp4'
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=s=160x90:d=2','-f','lavfi','-i','sine=f=440:d=2',
                    '-c:a','aac','-c:v','libx264',str(src)],check=True)
    server=subprocess.Popen([sys.executable,'-m','editmind.toolkit_ui','--no-browser','--port',str(port)],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    base=f'http://127.0.0.1:{port}'
    try:
        for _ in range(60):
            try:page=urllib.request.urlopen(base,timeout=1).read().decode();break
            except OSError:time.sleep(.05)
        else:raise AssertionError('server did not start')
        token=re.search("const token='([^']+)'",page).group(1)
        req=urllib.request.Request(base+'/run',data=b'{}')
        with pytest.raises(urllib.error.HTTPError) as denied:urllib.request.urlopen(req)
        assert denied.value.code==403
        badhost=urllib.request.Request(base,headers={'Host':'attacker.invalid'})
        with pytest.raises(urllib.error.HTTPError) as denied:urllib.request.urlopen(badhost)
        assert denied.value.code==403
        with pytest.raises(urllib.error.HTTPError) as denied:urllib.request.urlopen(base+'/jobs')
        assert denied.value.code==403
        body={'tool':'impact-shake','source':str(src),'output':str(out),'start':.5,'duration':.5,'intensity':.75}
        req=urllib.request.Request(base+'/run',data=json.dumps(body).encode(),headers={'X-EditMind-Token':token,'Content-Type':'application/json'})
        result=json.load(urllib.request.urlopen(req,timeout=15))
        assert result['status']=='queued'
        job=result['job']
        listing=json.load(urllib.request.urlopen(urllib.request.Request(base+'/jobs',headers={'X-EditMind-Token':token})))
        assert listing['jobs'][-1]['job']==job
        assert listing['jobs'][-1]['tool']=='impact-shake'
        assert listing['jobs'][-1]['output']==str(out)
        for _ in range(100):
            req=urllib.request.Request(base+'/job/'+job,headers={'X-EditMind-Token':token})
            result=json.load(urllib.request.urlopen(req,timeout=5))
            if result['status'] in ['complete','failed']:break
            time.sleep(.05)
        assert result['status']=='complete',result
        assert out.is_file() and result['tool']=='impact-shake'
        image=urllib.request.urlopen(base+result['preview']).read()
        assert image.startswith(b'\xff\xd8')
        req=urllib.request.Request(base+result['video'],headers={'Range':'bytes=0-31'})
        response=urllib.request.urlopen(req)
        assert response.status==206 and response.read()==out.read_bytes()[:32]
        req=urllib.request.Request(base+result['video'],headers={'Range':'bytes=-16'})
        assert urllib.request.urlopen(req).read()==out.read_bytes()[-16:]
        for path,headers,code in [(result['video'],{'Range':'bytes=999999999-'},416),
                                  (result['video'],{'Sec-Fetch-Site':'cross-site'},403),
                                  ('/video/not-a-real-key',{},404)]:
            with pytest.raises(urllib.error.HTTPError) as denied:urllib.request.urlopen(urllib.request.Request(base+path,headers=headers))
            assert denied.value.code==code
        body={'tool':'cut-gaps','source':str(src),'preset':'natural'}
        req=urllib.request.Request(base+'/run',data=json.dumps(body).encode(),headers={'X-EditMind-Token':token})
        job=json.load(urllib.request.urlopen(req))['job']
        for _ in range(200):
            result=json.load(urllib.request.urlopen(urllib.request.Request(base+'/job/'+job,headers={'X-EditMind-Token':token})))
            if result['status'] in ['complete','failed']:break
            time.sleep(.05)
        assert result['status']=='complete'
        assert result['outcome']=='unchanged_no_safe_gaps'
        assert result['unchanged_payload']
        assert result['output']==str(tmp_path/'source-cut-gaps.mp4')

    finally:
        server.terminate();server.communicate(timeout=5)


def test_contextual_page_contract():
    from editmind.toolkit_ui import PAGE
    assert 'data-field="title"' in PAGE
    assert "'split-screen':['second']" in PAGE
    assert "callout:['start','duration','title','placement']" in PAGE
    assert 'id="run"' in PAGE
    assert 'Adds original synthesized sweep' in PAGE


def test_unique_output_suggestions(tmp_path):
    from editmind.toolkit_ui import suggested_output
    source=tmp_path/'clip.mp4';source.write_bytes(b'synthetic')
    assert suggested_output(str(source),'extract-audio').endswith('clip-extract-audio.wav')
    assert suggested_output(str(source),'contact-sheet').endswith('clip-contact-sheet.jpg')
    (tmp_path/'clip-cut-gaps.mp4').touch()
    assert suggested_output(str(source),'cut-gaps').endswith('clip-cut-gaps-2.mp4')
    with pytest.raises(ValueError):suggested_output(str(source),'../../escape')


def test_path_fields_read_left_to_right():
    """Arabic folder paths must read in their real order: LTR field plus a per-segment reading line."""
    from editmind.toolkit_ui import PAGE
    for field in ['source','second','output']:
        tag=re.search(r'<input id="%s"[^>]*>'%field,PAGE).group(0)
        assert 'dir="ltr"' in tag,tag
        assert 'class="path-input"' in tag,tag
        assert 'id="reads-%s"'%field in PAGE
    assert '.path-input{direction:ltr' in PAGE
    assert 'function readsAs(el,out)' in PAGE
    assert 'function refreshReads()' in PAGE
    assert "part==='/'||part==='\\\\'" in PAGE
    assert "s.dir='ltr'" in PAGE
