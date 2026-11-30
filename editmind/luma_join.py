"""Local static image luminance-order transition, no downloaded matte assets."""
from pathlib import Path
import tempfile
from .media import probe
from .toolkit import run_ffmpeg


def render(a,b,output,matte,seconds,a_start,b_start,length,width,height):
    from PIL import Image,ImageOps
    if not matte:raise ValueError('luma reveal requires a supplied local PNG/JPEG matte')
    total=2*length-seconds;offset=length-seconds
    with tempfile.TemporaryDirectory(prefix='editmind-matte-') as work:
        image=Path(work)/'mask.png'
        with Image.open(matte) as im:
            if im.format not in ['PNG','JPEG'] or im.width*im.height>16000000:
                raise ValueError('matte must be PNG/JPEG up to16megapixels')
            ImageOps.grayscale(im).save(image)
        filters=[]
        from .display_geometry import dimensions
        for i,src in enumerate([a,b]):
            fw,fh=dimensions(probe(src),width,height)
            pad=f'tpad=stop_mode=clone:stop_duration={offset}' if i==0 else f'tpad=start_mode=clone:start_duration={offset}'
            filters.append(f'[{i}:v]scale={fw}:{fh},setsar=1,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,setpts=PTS-STARTPTS,{pad},format=gbrp[v{i}]')
        # Dark pixels reveal first. Endpoints explicitly force all-A/all-B,
        # including pure black and pure white in the user's matte.
        value=f'if(lte(T,{offset}),0,if(gte(T,{length}),255,255*lte(r(X,Y),255*(T-{offset})/{seconds})))'
        filters.append(f"[2:v]scale={width}:{height},setsar=1,format=gbrp,geq=r='{value}':g='{value}':b='{value}'[mask]")
        filters.append('[v0][v1][mask]maskedmerge,format=yuv420p[v]')
        audio=probe(a).has_audio and probe(b).has_audio
        if audio:
            filters.extend(['[0:a]aresample=48000,asetpts=PTS-STARTPTS[a0]','[1:a]aresample=48000,asetpts=PTS-STARTPTS[a1]',f'[a0][a1]acrossfade=d={seconds}[audio]'])
        run_ffmpeg(['-ss',a_start,'-t',length,'-i',a,'-ss',b_start,'-t',length,'-i',b,
                    '-loop',1,'-framerate',30,'-i',image,'-filter_complex',';'.join(filters),'-map','[v]',
                    *(['-map','[audio]','-c:a','aac'] if audio else ['-an']),'-t',total,
                    '-c:v','libx264','-preset','veryfast','-crf','20','-movflags','+faststart',output])
    return {'tool':'transition','name':'luma-reveal','engine':'supplied static image luminance threshold and masked merge',
            'duration':probe(output).duration,'audio':'triangular crossfade' if audio else 'silent preview',
            'review':'Dark matte pixels reveal first. Matte stretched to output size. Hard threshold edges, not tracking or a video matte.'}
