"""Cheap installed-filter checks, not codec/filter-option or quality certification."""
from functools import lru_cache
from pathlib import Path
import re
import shutil
import subprocess


@lru_cache(maxsize=4)
def _installed(path,mtime,size):
    result=subprocess.run([path,'-hide_banner','-filters'],capture_output=True,text=True,encoding='utf-8',errors='replace',check=True,timeout=10)
    return frozenset(re.findall(r'^\s*[TSC.]{2,3}\s+(\w+)\s',result.stdout,re.M))


def installed():
    path=shutil.which('ffmpeg')
    if not path:raise ValueError('FFmpeg is missing; install it and restart the toolkit')
    stat=Path(path).stat()
    try:return _installed(str(Path(path).resolve()),stat.st_mtime_ns,stat.st_size)
    except (subprocess.SubprocessError,OSError) as e:raise ValueError('Could not inspect FFmpeg filters; check the local FFmpeg installation') from e


def required(tool,effect=None):
    # Deliberately scoped to distinctive recipe filters. Generic decode/encode,
    # formats, expressions, options and external pipelines are not certified.
    mapping={'letterbox-pulse':{'fps','sendcmd','drawbox'},'ink-map':{'lutrgb','blend'},'defocus-pulse':{'fps','sendcmd','gblur'},'vignette-pulse':{'vignette'},'color-isolate':{'colorhold','blend'},'emboss-relief':{'convolution','blend'},'luma-grain':{'noise','blend'},'highlight-bloom':{'lutrgb','gblur','blend'},'edge-wire':{'edgedetect','blend'},'mirror-quad':{'hflip','vflip','hstack','vstack','blend'},'export-gif':{'fps','scale','palettegen','paletteuse'},'audio-duck':{'volume'},'audio-waveform':{'showwavespic','aformat'},'portrait-backdrop':{'boxblur','overlay','scale','crop'},'fade-edges':{'fade','afade'},'perspective-tilt':{'perspective','fps'},'stutter-hold':{'fps','blend'},'stroke-reveal':{'overlay'},'time-slice':{'crop','hstack','overlay','setpts'},'pixelate-region':{'crop','scale','overlay'},'blend-overlay':{'blend','tpad','scale'},
        'light-leak':{'geq'},'halftone':{'geq','blend'},'lens-pulse':{'lenscorrection','sendcmd','fps'},
        'posterize-pulse':{'lutrgb','blend'},'negative-flash':{'lutrgb','blend'},'exposure-flash':{'lutrgb','blend'},'hue-spin':{'hue'},'channel-lag':{'tpad','mergeplanes','blend'},'scanlines':{'geq'},'echo-pulse':{'asplit','aecho','volume','amix'},'shear-pulse':{'geq'},'beat-zoom':{'sendcmd','crop','scale'},'beat-shake':{'sendcmd','crop','scale'},'beat-glow':{'sendcmd','eq'},'beat-split':{'sendcmd','rgbashift'},'jump-punch':{'sendcmd','crop','scale'},'reaction-split':{'vstack','amix','alimiter','pad'},'pip-frame':{'overlay','boxblur','colorchannelmixer','pad'},'audio-visualizer':{'showwaves','dynaudnorm','blend','pad'},'ghost-zoom':{'scale','crop','blend'},'phone-filter':{'asplit','highpass','lowpass','volume','amix'},'wave-ripple':{'geq'},'solarize-pulse':{'lutrgb','blend'},'motion-trail':{'tmix','blend'},'chroma-key':{'chromakey','overlay','blend'},
        'pan-scan':{'crop','scale'},'focus-window':{'lut','blend'},'progress-bar':{'geq','overlay','drawbox'},
        'inset-reveal':{'geq','overlay'},'kinetic-title':{'overlay','fade','drawbox'},'callout':{'overlay','fade','drawbox'},
        'split-screen':{'hstack','scale','pad'},'punch-zoom':{'zoompan','fps'},'rgb-accent':{'rgbashift'},
        'impact-shake':{'fillborders','crop'},'logo-overlay':{'overlay','scale'},'speed-ramp':{'setpts','atempo','concat'},
        'impact-sfx':{'zoompan','amix','alimiter'},'reverse-excerpt':{'reverse'},'freeze-frame':{'tpad','concat'},
        'instant-replay':{'concat'},'contact-sheet':{'tile','fps'},'fit-720p':{'scale','pad'}}
    if tool in ('reactive-spiral','reactive-glitch'):
        return required('beat-zoom' if tool=='reactive-spiral' else 'beat-split')|required('transition','spiral-wipe' if tool=='reactive-spiral' else 'glitch-blocks')
    if tool=='transition':
        if effect=='luma-reveal':return {'maskedmerge','geq','tpad','scale'}
        return {'xfade','scale','pad'}|({'boxblur'} if effect=='whip-pan' else {'zoompan'} if effect=='zoom-through' else set())
    return mapping.get(tool,set())


def verify(tool,effect=None):
    needed=required(tool,effect)
    missing=sorted(needed-installed()) if needed else []
    if missing:raise ValueError(f"{tool} unavailable: FFmpeg missing filters: {', '.join(missing)}. Install an FFmpeg build with these filters, then restart. No render started.")
    return {'checked_filters':sorted(needed),'scope':'Selected recipe filters only, not codecs/options, GPU or quality.'}


def workload(tool,info):
    if tool not in ('light-leak','halftone'):return None
    return {'kind':'CPU per-pixel processing','source_megapixel_frames':round(info.width*info.height*info.fps*info.duration/1e6,1),
            'note':'Whole source is decoded/processed, even for a short accent. No real-time or remaining-time estimate. Shorten/downscale a copy for a quicker trial.'}
