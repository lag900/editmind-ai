"""Experimental local active-speaker evidence. Never an identity classifier.

YuNet face landmarks align a lower-face patch; motion there minus upper
face motion is combined with audio activity. Ambiguity stays unknown.
This heuristic does not establish who spoke and must be visually reviewed.
"""
from pathlib import Path
import json,subprocess
import numpy as np


def choose_candidate(items, audio_db):
    ranked=sorted(items,key=lambda x:x['score'],reverse=True)
    if audio_db <= -42 or not ranked or ranked[0]['score'] <= .012:
        return None
    if len(ranked)>1 and ranked[0]['score'] <= 1.6*ranked[1]['score']:
        return None
    return ranked[0]['id']


def analyze(video, model, fps=6):
    import cv2
    cap=cv2.VideoCapture(str(video));rate=cap.get(cv2.CAP_PROP_FPS);W=int(cap.get(3));H=int(cap.get(4))
    det=cv2.FaceDetectorYN.create(str(model),'',(W//2,H//2),.65,.3,5000)
    a=subprocess.check_output(['ffmpeg','-v','error','-i',str(video),'-vn','-ac','1','-ar','16000','-f','f32le','-'])
    audio=np.frombuffer(a,dtype=np.float32);samples=[];tracks={};next_id=0;stride=max(1,round(rate/fps));i=0
    while True:
        ok,im=cap.read()
        if not ok:break
        if i%stride:i+=1;continue
        t=i/rate;small=cv2.resize(im,(W//2,H//2));gray=cv2.cvtColor(small,cv2.COLOR_BGR2GRAY);_,faces=det.detect(small);items=[];used=set()
        for f in ([] if faces is None else faces):
            x,y,w,h=f[:4];cx=x+w/2;cy=y+h/2
            opts=[(np.hypot(cx-v['center'][0],cy-v['center'][1])/max(w,v['width']),k) for k,v in tracks.items() if k not in used and t-v['t']<1]
            cost,k=min(opts,default=(9,next_id))
            if cost>1.0:k=next_id;next_id+=1
            used.add(k)
            # Align to eyes and mouth midpoint before motion measurement.
            pts=np.array([f[4:6],f[6:8],(f[10:12]+f[12:14])/2],np.float32)
            M=cv2.getAffineTransform(pts,np.array([[20,20],[60,20],[40,60]],np.float32))
            patch=cv2.warpAffine(gray,M,(80,80)).astype(np.float32)/255
            old=tracks.get(k);mouth=head=0.
            if old and t-old['t']<.4:
                diff=np.abs(patch-old['patch']);mouth=float(diff[48:74,18:62].mean());head=float(diff[12:38,12:68].mean())
            motion=max(0,mouth-head*.7)
            tracks[k]={'center':(cx,cy),'width':w,'t':t,'patch':patch}
            items.append({'id':k,'bbox':[round(float(z*2),1) for z in f[:4]],'confidence':round(float(f[-1]),3),'mouth_motion':round(mouth,5),'head_motion':round(head,5),'score':round(motion,5)})
        seg=audio[max(0,int((t-.08)*16000)):int((t+.08)*16000)];db=20*np.log10(float(np.sqrt(np.mean(seg**2)))+1e-9) if len(seg) else -180
        candidate=choose_candidate(items,db)
        samples.append({'t':round(t,3),'audio_db':round(float(db),2),'candidate':candidate,'faces':items});i+=1
    cap.release()
    return {'experimental':True,'method':'YuNet face landmarks + aligned lower-face motion minus upper-face motion + audio RMS; unknown allowed','width':W,'height':H,'fps':fps,'samples':samples}

if __name__=='__main__':
    import sys
    r=analyze(sys.argv[1],sys.argv[2]);Path(sys.argv[3]).write_text(json.dumps(r,indent=1));print('frames',len(r['samples']),'unknown',sum(x['candidate'] is None for x in r['samples']))
