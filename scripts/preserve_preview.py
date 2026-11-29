"""Source-preserving repair preview.

When transcript coverage is incomplete, no speech is cut. This is a safe
baseline, not an editorial finished cut. Unverified captions are omitted.
Audio is processed once, mild static picture correction, original framing.
"""
from __future__ import annotations
import argparse,json,subprocess
from pathlib import Path


def measure(path):
    r=subprocess.run(['ffmpeg','-hide_banner','-i',str(path),'-af','loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json','-f','null','-'],capture_output=True,text=True,check=True)
    return json.JSONDecoder().raw_decode(r.stderr[r.stderr.rfind('{'):])[0]


def main():
    a=argparse.ArgumentParser();a.add_argument('source');a.add_argument('output');args=a.parse_args()
    out=Path(args.output)
    if Path(args.source).resolve() == out.resolve():
        raise ValueError("output must not replace the source")
    out.parent.mkdir(parents=True,exist_ok=True)
    # No spectral subtraction on the unreviewed voice. The slow gain
    # envelope helps distant speech without a hard noise gate.
    audio='highpass=f=60,dynaudnorm=f=500:g=15:p=0.8:m=8:r=0.12:t=0.003,alimiter=limit=0.9:level=false'
    import tempfile
    handle=tempfile.NamedTemporaryFile(prefix=out.stem+'.stage-',suffix='.mp4',dir=out.parent,delete=False)
    tmp=Path(handle.name)
    handle.close()
    subprocess.run(['ffmpeg','-y','-v','error','-i',args.source,'-vf','fps=30,eq=contrast=1.015:brightness=0.004:saturation=1.02','-af',audio,'-c:v','libx264','-preset','veryfast','-crf','19','-pix_fmt','yuv420p','-c:a','aac','-ar','48000','-b:a','192k','-movflags','+faststart',str(tmp)],check=True)
    m=measure(tmp)
    norm=f"loudnorm=I=-16:TP=-1.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true"
    subprocess.run(['ffmpeg','-y','-v','error','-i',str(tmp),'-af',norm,'-c:v','copy','-c:a','aac','-ar','48000','-b:a','192k','-movflags','+faststart',str(out)],check=True)
    after=measure(out)
    out.with_suffix('.json').write_text(json.dumps({'source':args.source,'output':str(out),'status':'source-preserving repair preview, not finished edit','cuts':[],'crop':None,'captions':'omitted because text is unverified','audio_filter':audio,'master_after':after,'visual_filter':'static mild eq; no dynamic normalization','audible_quality_reviewed':False},indent=1))
    tmp.unlink();print(str(out),after['input_i'],after['input_tp'])

if __name__=='__main__':main()
