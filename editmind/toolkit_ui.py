"""Loopback-only toolkit UI. No uploads: enter paths to local files."""
from http.server import BaseHTTPRequestHandler,HTTPServer
import json
from pathlib import Path
import secrets
import threading
import webbrowser
from .toolkit import catalog,cut_gaps,transition,simple

PAGE='''<!doctype html><meta charset="utf-8"><title>EditMind toolkit</title><style>body{background:#101820;color:#ecf3fa;font:16px system-ui;margin:40px auto;max-width:1000px}h1{font-size:32px}.muted{color:#a7b7c6}input,select,button{font:inherit;padding:12px;border-radius:8px;border:1px solid #526678;background:#1b2b38;color:white;box-sizing:border-box}input{width:100%;margin:6px 0 15px}label{display:block}.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin:24px 0}button{text-align:left;cursor:pointer;min-height:90px}button:hover{background:#24495a}.options{display:flex;gap:20px}pre{white-space:pre-wrap;background:#192834;padding:18px;border-radius:8px}small{display:block;color:#a7b7c6;margin-top:7px}</style><h1>EditMind toolkit</h1><p class="muted">Local one-click actions. No uploads. Original files are protected.</p><label>Source file<input id="source" placeholder="/path/to/clip.mp4"></label><label>Second file, for transitions<input id="second" placeholder="/path/to/second.mp4"></label><label>New output file<input id="output" placeholder="/path/to/result.mp4"></label><div class="options"><label>Gap pace <select id="preset"><option>natural</option><option>aggressive</option></select></label><label>Transition <select id="effect"></select></label></div><div class="options"><label>Accent start(s), not split-screen<input id="start" type="number" value="1" step="0.1"></label><label>Accent duration(s)<input id="duration" type="number" value="0.45" step="0.05"></label><label>Intensity(.25-2)<input id="intensity" type="number" value="1" min=".25" max="2" step=".25"></label></div><div class="grid" id="tools"></div><p class="muted">20 FFmpeg transition algorithms in this batch, not200. Transitions use the first2s of each clip. Room noise may veto every silence cut. Inspect before sharing.</p><pre id="status">Ready. Choose local paths above.</pre><script>const token='__TOKEN__';const $=x=>document.getElementById(x);let busy=false;fetch('/catalog').then(x=>x.json()).then(c=>{for(const n of c.transitions){const o=document.createElement('option');o.value=n;o.textContent=n;$('effect').append(o)}for(const [id,label] of Object.entries(c.modern_moves||{}))c.tools.push({id,label,note:'Original local move, no sound added'});for(const t of c.tools){const b=document.createElement('button');b.textContent=t.label;const small=document.createElement('small');small.textContent=t.note||t.engine||'';b.append(small);b.onclick=async()=>{if(busy)return;busy=true;$('status').textContent='Working locally...';try{const r=await fetch('/run',{method:'POST',headers:{'Content-Type':'application/json','X-EditMind-Token':token},body:JSON.stringify({tool:t.id,source:$('source').value,second:$('second').value,output:$('output').value,preset:$('preset').value,effect:$('effect').value,start:$('start').value,duration:$('duration').value,intensity:$('intensity').value})});const result=await r.json();$('status').textContent=JSON.stringify(result,null,2)}catch(e){$('status').textContent=String(e)}finally{busy=false}};$('tools').append(b)}})</script>'''


def serve(port=8765,open_browser=True):
    token=secrets.token_urlsafe(32)
    class Handler(BaseHTTPRequestHandler):
        def reply(self,body,status=200,kind='application/json'):
            self.send_response(status);self.send_header('Content-Type',kind);self.end_headers();self.wfile.write(body.encode())
        def do_GET(self):
            if self.path=='/catalog':self.reply(json.dumps(catalog()))
            elif self.path=='/':self.reply(PAGE.replace('__TOKEN__',token),kind='text/html; charset=utf-8')
            else:self.reply('{}',404)
        def do_POST(self):
            if self.path!='/run' or self.headers.get('X-EditMind-Token')!=token:
                self.reply('{"error":"not allowed"}',403);return
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<16384:raise ValueError('invalid request size')
                d=json.loads(self.rfile.read(size));tool=d['tool']
                if tool=='cut-gaps':result=cut_gaps(d['source'],d['output'],d['preset'])
                elif tool=='transition':result=transition(d['source'],d['second'],d['output'],d['effect'])
                elif tool in ['punch-zoom','impact-shake','rgb-accent','split-screen']:
                    from .modern_moves import apply
                    result=apply(tool,d['source'],d['output'],float(d.get('start',1)),float(d.get('duration',.45)),d.get('second'),float(d.get('intensity',1)))
                elif tool in ['repair','extract-audio','fit-720p','contact-sheet']:result=simple(tool,d['source'],d['output'])
                else:raise ValueError('unknown tool')
                self.reply(json.dumps(result))
            except Exception as e:self.reply(json.dumps({'error':str(e)}),400)
        def log_message(self,*args):pass
    server=HTTPServer(('127.0.0.1',port),Handler)
    print(f'EditMind toolkit: http://127.0.0.1:{port}',flush=True)
    if open_browser:threading.Timer(.5,lambda:webbrowser.open(f'http://127.0.0.1:{port}')).start()
    server.serve_forever()


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=8765);p.add_argument('--no-browser',action='store_true');a=p.parse_args()
    serve(a.port,not a.no_browser)
