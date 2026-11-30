"""Loopback-only toolkit UI. No uploads: enter paths to local files."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import threading
import webbrowser
from .toolkit import catalog,cut_gaps,transition,simple

PAGE=(Path(__file__).parent/'web/toolkit.html').read_text(encoding='utf-8')


def suggested_output(source,tool):
    from .modern_moves import MOVES
    allowed={'mute-audio','export-gif','audio-waveform','portrait-backdrop','fade-edges','logo-overlay','export-frame','instant-replay','extract-clip','reverse-excerpt','freeze-frame','shot-changes','cut-gaps','transition','repair','extract-audio','fit-720p','contact-sheet','reactive-spiral','reactive-glitch'}|set(MOVES)
    if tool not in allowed:raise ValueError('unknown tool')
    src=Path(source).expanduser().resolve()
    if not src.is_file():raise ValueError('source file not found')
    suffix='.gif' if tool=='export-gif' else '.png' if tool in ['export-frame','audio-waveform'] else '.json' if tool=='shot-changes' else '.wav' if tool=='extract-audio' else '.jpg' if tool=='contact-sheet' else '.mp4'
    candidate=src.with_name(f'{src.stem}-{tool}{suffix}');index=2
    while candidate.exists():
        candidate=src.with_name(f'{src.stem}-{tool}-{index}{suffix}');index+=1
    return str(candidate)


def serve(port=8765,open_browser=True):
    token=secrets.token_urlsafe(32)
    previews={}
    temporary_previews=set()
    videos={}
    jobs={}
    work_lock=threading.Lock()
    def execute(d):
        tool=d['tool']
        if tool=='export-gif':
            from .preview_exports import gif
            result=gif(d['source'],d['output'],float(d.get('start',0)),float(d.get('duration',2)))
        elif tool=='export-frame':
            from .graphic_accents import export_frame
            result=export_frame(d['source'],d['output'],float(d.get('start',1)))
        elif tool=='logo-overlay':
            from .graphic_accents import logo_overlay
            result=logo_overlay(d['source'],d['second'],d['output'],float(d.get('start',0)),float(d.get('duration',2)),d.get('placement','upper-right'))
        elif tool=='instant-replay':
            from .temporal_tools import replay
            result=replay(d['source'],d['output'],float(d.get('start',0)),float(d.get('duration',2)))
        elif tool in ['extract-clip','reverse-excerpt']:
            from .temporal_tools import excerpt
            result=excerpt(d['source'],d['output'],float(d.get('start',0)),float(d.get('duration',2)),tool=='reverse-excerpt')
        elif tool=='freeze-frame':
            from .temporal_tools import freeze
            result=freeze(d['source'],d['output'],float(d.get('start',1)),float(d.get('duration',1)))
        elif tool=='shot-changes':
            from .temporal_tools import shot_changes
            result=shot_changes(d['source'],d['output'],float(d.get('threshold',.2)))
        elif tool=='cut-gaps':result=cut_gaps(d['source'],d['output'],d['preset'])
        elif tool in ('reactive-spiral','reactive-glitch'):
            from .presets import run_preset
            result=run_preset(tool,d['source'],d['second'],d['output'],float(d.get('seconds',.6)),float(d.get('a_start',0)),float(d.get('b_start',0)),float(d.get('length',3)),float(d.get('intensity',1)))
        elif tool=='transition':result=transition(d['source'],d['second'],d['output'],d['effect'],seconds=float(d.get('seconds',.4)),a_start=float(d.get('a_start',0)),b_start=float(d.get('b_start',0)),length=float(d.get('length',2)),matte=d.get('matte'))
        elif tool in ['letterbox-pulse','ink-map','defocus-pulse','vignette-pulse','color-isolate','emboss-relief','luma-grain','highlight-bloom','edge-wire','mirror-quad','audio-duck','perspective-tilt','stutter-hold','stroke-reveal','time-slice','pixelate-region','blend-overlay','pan-scan','chroma-key','light-leak','halftone','lens-pulse','posterize-pulse','negative-flash','exposure-flash','hue-spin','channel-lag','scanlines','solarize-pulse','wave-ripple','phone-filter','echo-pulse','ghost-zoom','shear-pulse','beat-zoom','beat-shake','beat-glow','beat-split','jump-punch','audio-visualizer','reaction-split','pip-frame','focus-window','progress-bar','motion-trail','inset-reveal','callout','speed-ramp','impact-sfx','kinetic-title','punch-zoom','impact-shake','rgb-accent','split-screen']:
            from .modern_moves import apply
            result=apply(tool,d['source'],d['output'],float(d.get('start',1)),float(d.get('duration',.45)),d.get('second'),float(d.get('intensity',1)),d.get('title'),d.get('placement'),[float(d.get(k,v)) for k,v in zip(['rx','ry','rw','rh'],[.1,.15,.4,.5])],[float(d.get('end_x',.2)),float(d.get('end_y',.2))],d.get('key_color','00ff00'),float(d.get('similarity',.1)),float(d.get('key_blend',.05)),d.get('blend_mode','screen'),json.loads(d['points']) if d.get('points') else None,float(d.get('delay',.3)))
        elif tool in ['mute-audio','audio-waveform','portrait-backdrop','fade-edges','repair','extract-audio','fit-720p','contact-sheet']:result=simple(tool,d['source'],d['output'])
        else:raise ValueError('unknown tool')
        if Path(d['output']).suffix.lower() in ['.mp4','.mov','.mkv']:
            if Path(d['output']).suffix.lower()=='.mp4':
                video_key='/video/'+secrets.token_urlsafe(32)
                videos[video_key]=str(Path(d['output']).resolve())
                result['video']=video_key
            import tempfile
            from .toolkit import run_ffmpeg
            target=Path(tempfile.gettempdir())/('editmind-preview-'+secrets.token_hex(12)+'.jpg')
            try:
                from .media import probe
                at=min(max(0,float(d.get('start',1))+.15),max(0,probe(d['output']).duration-.1))
                run_ffmpeg(['-ss',at,'-i',d['output'],'-frames:v',1,'-vf','scale=960:-2',target])
                if target.exists():
                    key='/preview/'+secrets.token_urlsafe(16);previews[key]=str(target);temporary_previews.add(str(target));result['preview']=key
            except Exception:
                target.unlink(missing_ok=True)
                result['preview_warning']='Output saved, but still preview could not be generated.'
        if tool in ['export-gif','export-frame','audio-waveform']:
            key='/preview/'+secrets.token_urlsafe(16);previews[key]=str(Path(d['output']).resolve());result['preview']=key
        return result
    class Handler(BaseHTTPRequestHandler):
        def valid_host(self):
            return self.headers.get('Host') in [f'127.0.0.1:{port}',f'localhost:{port}']
        def reply(self,body,status=200,kind='application/json'):
            self.send_response(status);self.send_header('Content-Type',kind);self.end_headers();self.wfile.write(body.encode())
        def do_GET(self):
            if not self.valid_host():self.reply('{}',403);return
            if self.path.startswith('/video/'):
                # Opaque per-session capabilities, never arbitrary filesystem paths.
                if self.headers.get('Sec-Fetch-Site')=='cross-site':self.reply('{}',403);return
                path=videos.get(self.path)
                if not path or not Path(path).is_file():self.reply('{}',404);return
                size=Path(path).stat().st_size;start=0;end=size-1;status=200
                requested=self.headers.get('Range')
                if requested:
                    import re
                    match=re.fullmatch(r'bytes=(\d*)-(\d*)',requested)
                    try:
                        if not match or not any(match.groups()):raise ValueError()
                        a,b=match.groups()
                        if a:start=int(a);end=min(int(b),size-1) if b else size-1
                        else:start=max(0,size-int(b))
                        if not 0<=start<=end<size:raise ValueError()
                    except ValueError:
                        self.send_response(416);self.send_header('Content-Range',f'bytes */{size}');self.end_headers();return
                    status=206
                self.send_response(status)
                self.send_header('Content-Type','video/mp4');self.send_header('Accept-Ranges','bytes')
                self.send_header('Cache-Control','no-store');self.send_header('Cross-Origin-Resource-Policy','same-origin')
                self.send_header('Content-Length',str(end-start+1))
                if status==206:self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
                self.end_headers()
                try:
                    with open(path,'rb') as stream:
                        stream.seek(start);remaining=end-start+1
                        while remaining:
                            data=stream.read(min(65536,remaining))
                            if not data:break
                            self.wfile.write(data);remaining-=len(data)
                except (BrokenPipeError,ConnectionResetError):pass
                return
            if self.path=='/jobs':
                if self.headers.get('X-EditMind-Token')!=token:self.reply('{}',403);return
                self.reply(json.dumps({'jobs':[{'job':k,'status':v['status'],'tool':v.get('tool'),'output':v.get('output')} for k,v in jobs.items()]}));return
            if self.path.startswith('/job/'):
                if self.headers.get('X-EditMind-Token')!=token:self.reply('{}',403);return
                self.reply(json.dumps(jobs.get(self.path[5:],{'error':'unknown job'})));return
            if self.path in previews:
                self.send_response(200);self.send_header('Content-Type','image/gif' if previews[self.path].endswith('.gif') else 'image/png' if previews[self.path].endswith('.png') else 'image/jpeg');self.end_headers();self.wfile.write(Path(previews[self.path]).read_bytes());return
            if self.path=='/readiness':
                from .toolkit_checks import readiness
                self.reply(json.dumps(readiness()))
            elif self.path=='/catalog':self.reply(json.dumps(catalog()))
            elif self.path=='/':self.reply(PAGE.replace('__TOKEN__',token),kind='text/html; charset=utf-8')
            else:self.reply('{}',404)
        def do_POST(self):
            if not self.valid_host() or self.path not in ['/run','/suggest-output','/probe-source'] or self.headers.get('X-EditMind-Token')!=token:
                self.reply('{"error":"not allowed"}',403);return
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<16384:raise ValueError('invalid request size')
                d=json.loads(self.rfile.read(size))
                if self.path=='/probe-source':
                    from .toolkit_checks import source_facts
                    self.reply(json.dumps(source_facts(d['source'])));return
                if self.path=='/suggest-output':
                    self.reply(json.dumps({'output':suggested_output(d['source'],d['tool'])}));return
                if not d.get('output'):d['output']=suggested_output(d['source'],d['tool'])
                from .toolkit_checks import preflight
                source_facts=preflight(d)
                if not work_lock.acquire(blocking=False):
                    self.reply(json.dumps({'error':'a render is already running; wait for it to finish'}),409);return
                key=secrets.token_urlsafe(16)
                jobs[key]={'job':key,'status':'queued','stage':'waiting for local worker','request':d.copy(),'source':source_facts,'tool':d['tool'],'output':str(Path(d['output']).resolve())}
                def worker():
                    try:
                        jobs[key]={'job':key,'status':'running','stage':'rendering locally','request':d.copy(),'tool':d['tool'],'output':str(Path(d['output']).resolve())}
                        result=execute(d)
                        result['output']=str(Path(d['output']).resolve())
                        result['preflight']=source_facts
                        if 'status' in result:result['outcome']=result.pop('status')
                        jobs[key]={**result,'request':d.copy(),'job':key,'status':'complete'}
                    except Exception as error:
                        jobs[key]={'job':key,'status':'failed','request':d.copy(),'tool':d['tool'],'output':str(Path(d['output']).resolve()),'error':str(error)}
                    finally:work_lock.release()
                threading.Thread(target=worker,daemon=True).start()
                self.reply(json.dumps({'job':key,'status':'queued'}),202)
            except Exception as e:self.reply(json.dumps({'error':str(e)}),400)
        def log_message(self,*args):pass
    server=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    print(f'EditMind toolkit: http://127.0.0.1:{port}',flush=True)
    if open_browser:threading.Timer(.5,lambda:webbrowser.open(f'http://127.0.0.1:{port}')).start()
    try:
        server.serve_forever()
    finally:
        server.server_close()
        for path in temporary_previews:Path(path).unlink(missing_ok=True)


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=8765);p.add_argument('--no-browser',action='store_true');a=p.parse_args()
    serve(a.port,not a.no_browser)
