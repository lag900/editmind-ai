"""Conservative face-safe crop. Unknown face coverage means no crop.

This is a framing guard, not speaker identification. OpenCV's bundled
frontal/profile cascades run locally. All detected faces are protected.
"""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np


def safe_crop(width, height, boxes, coverage, max_zoom=1.25, margin=.35):
    if not boxes or coverage < .8:
        return [0, 0, width, height], 'insufficient face coverage'
    a=np.asarray(boxes,float)
    # Expand to include hair, headroom and chin, not only the face rectangle.
    x0=float(np.min(a[:,0]-margin*a[:,2])); x1=float(np.max(a[:,0]+(1+margin)*a[:,2]))
    y0=float(np.min(a[:,1]-.6*a[:,3])); y1=float(np.max(a[:,1]+1.4*a[:,3]))
    ch=max(height/max_zoom, y1-y0, (x1-x0)*height/width)
    if ch >= height or x0 < 0 or y0 < 0 or x1 > width or y1 > height:
        return [0,0,width,height], 'expanded face envelope requires full frame'
    ch=min(height, int(np.ceil(ch/2))*2); cw=min(width,int(np.ceil(ch*width/height/2))*2)
    x=int(np.clip((x0+x1-cw)/2, max(0,x1-cw), min(width-cw,x0)))//2*2
    y=int(np.clip((y0+y1-ch)/2, max(0,y1-ch), min(height-ch,y0)))//2*2
    return [x,y,cw,ch], 'all detected faces and head margins enclosed'


def detect(video, fps=5):
    import cv2
    cap=cv2.VideoCapture(str(video)); native=cap.get(cv2.CAP_PROP_FPS)
    W=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH));H=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    front=cv2.CascadeClassifier(cv2.data.haarcascades+'haarcascade_frontalface_default.xml')
    profile=cv2.CascadeClassifier(cv2.data.haarcascades+'haarcascade_profileface.xml')
    stride=max(1,round(native/fps)); frames=[];i=0
    while True:
        ok,im=cap.read()
        if not ok:break
        if i%stride==0:
            small=cv2.resize(im,(W//2,H//2));g=cv2.cvtColor(small,cv2.COLOR_BGR2GRAY)
            found=[]
            for model,flip in ((front,False),(profile,False),(profile,True)):
                gg=cv2.flip(g,1) if flip else g
                for x,y,w,h in model.detectMultiScale(gg,scaleFactor=1.1,minNeighbors=5,minSize=(24,24)):
                    if flip:x=gg.shape[1]-x-w
                    b=[int(2*x),int(2*y),int(2*w),int(2*h)]
                    if not any(abs(b[0]-c[0])+abs(b[1]-c[1]) < .5*(b[2]+c[2]) for c in found):found.append(b)
            frames.append({'t':round(i/native,3),'faces':found})
        i+=1
    cap.release()
    cov=sum(bool(f['faces']) for f in frames)/max(1,len(frames))
    crop,reason=safe_crop(W,H,[b for f in frames for b in f['faces']],cov)
    return {'width':W,'height':H,'fps':fps,'frames':frames,'coverage':cov,'crop':crop,'reason':reason,'not_active_speaker':True}

if __name__=='__main__':
    import sys
    r=detect(sys.argv[1]);Path(sys.argv[2]).write_text(json.dumps(r,indent=1));print({k:v for k,v in r.items() if k!='frames'})
