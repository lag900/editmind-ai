"""Dependency diagnostics; --smoke runs real tiny synthetic renders locally."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile
import time
from .toolkit_checks import readiness, long_path_status


def smoke():
    from .modern_moves import apply
    from .toolkit import transition
    from .media import probe
    from .filter_checks import verify
    results=[]
    with tempfile.TemporaryDirectory(prefix='editmind-doctor-') as work:
        root=Path(work);source=root/'synthetic.mp4'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=s=160x90:r=30:d=2',
                        '-f','lavfi','-i','sine=f=400:d=2','-c:v','libx264','-c:a','aac',str(source)],check=True,timeout=30,capture_output=True)
        cases=['punch-zoom','lens-pulse','light-leak','halftone','pixelate-region','blend-overlay','pan-scan','chroma-key','kinetic-title']
        for name in cases+['zoom-through','tile-reveal','luma-reveal']:
            started=time.monotonic();output=root/(name+'.mp4')
            try:
                if name in cases:
                    verify(name)
                    apply(name,str(source),str(output),.5,.6,second=str(source),title='LOCAL TEST',region=[.1,.1,.75,.75],pan_end=[.2,.2])
                else:
                    verify('transition',name)
                    from PIL import Image
                    matte=root/'matte.png';Image.linear_gradient('L').save(matte)
                    transition(str(source),str(source),str(output),name,seconds=.4,length=1,width=160,height=90,matte=str(matte) if name=='luma-reveal' else None)
                info=probe(str(output));expected=2 if name in cases else 1.6
                if not info.has_video or not info.has_audio or abs(info.duration-expected)>.08:raise ValueError('unexpected output streams/duration')
                results.append({'action':name,'ok':True,'seconds':round(time.monotonic()-started,2)})
            except Exception as error:
                results.append({'action':name,'ok':False,'error':str(error)})
    return {'ok':all(r['ok'] for r in results),'renders':results,'note':'160x90 synthetic render/stream checks, not visual, speech, real-time or GPU quality certification. Temporary media removed.'}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--smoke',action='store_true');args=p.parse_args()
    report={'dependencies':readiness(),'paths':long_path_status([str(Path.cwd())])}
    if args.smoke:
        try:report['smoke']=smoke()
        except Exception as error:report['smoke']={'ok':False,'error':str(error)}
    print(json.dumps(report,indent=2))
    return 0 if report['dependencies']['ready'] and not report['dependencies']['filter_status']['error'] and report.get('smoke',{'ok':True})['ok'] else 1


if __name__=='__main__':raise SystemExit(main())
