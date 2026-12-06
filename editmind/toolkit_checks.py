"""Bounded local toolkit checks, never a GPU/ASR quality certification."""
import importlib.util
import math
from pathlib import Path
import shutil
import sys
from .media import probe


def readiness():
    checks={name:bool(shutil.which(name)) for name in ['ffmpeg','ffprobe']}
    checks.update({name:importlib.util.find_spec(name) is not None for name in ['numpy','PIL']})
    checks['font']=(Path(__file__).resolve().parent.parent/'third_party/cairo/Cairo.ttf').is_file()
    checks['arabic_shaping']=False
    if checks['PIL']:
        from PIL import features
        checks['arabic_shaping']=features.check('raqm')
    from .filter_checks import installed
    try:filter_status={'count':len(installed()),'error':None}
    except ValueError as error:filter_status={'count':None,'error':str(error)}
    return {'filter_status':filter_status,'checks':checks,'ready':all(checks[k] for k in ['ffmpeg','ffprobe','numpy','PIL','font']),
            'note':'Local dependency presence only. No GPU benchmark, caption accuracy or speech-safe silence guarantee.'}


def _windows_long_paths_enabled():
    """True/False from the Windows registry, None when not on Windows."""
    if sys.platform!='win32':return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r'SYSTEM\CurrentControlSet\Control\FileSystem') as key:
            return bool(winreg.QueryValueEx(key,'LongPathsEnabled')[0])
    except (ImportError,OSError):return False


def path_budget(paths,reserve=64,limit=260):
    """Project the longest path the toolkit writes, including its own names.

    Windows allows 260 characters unless long paths are enabled. The toolkit
    writes staging files and render chunks beside the output, so a folder near
    the limit fails mid-render, which is the worst moment to find out.
    """
    longest=0;worst=None
    for value in paths:
        if not value:continue
        text=str(Path(value).expanduser())
        if len(text)>longest:longest,worst=len(text),text
    projected=longest+reserve
    return {'longest':longest,'reserve':reserve,'projected':projected,'limit':limit,'over':projected>limit,'path':worst}


def long_path_status(paths=(),limit=260):
    """Say plainly whether these folders leave room for the toolkit's names."""
    enabled=_windows_long_paths_enabled()
    budget=path_budget(paths,limit=limit)
    advice=''
    if budget['over'] and enabled is False:
        advice=('The folder path is {projected} characters and Windows allows {limit} unless long paths are on. '
                'Use a short folder such as C:\\editmind, or enable long paths '
                '(Set-ItemProperty HKLM:\\SYSTEM\\CurrentControlSet\\Control\\FileSystem -Name LongPathsEnabled -Value 1, '
                'then restart).').format(**budget)
    elif budget['over'] and enabled is None:
        advice='The folder path is {projected} characters. This platform has no {limit}-character limit, so it is allowed here.'.format(**budget)
    return {'windows':sys.platform=='win32','long_paths_enabled':enabled,'budget':budget,'advice':advice}


def source_facts(source):
    path=Path(source).expanduser()
    if not path.is_file():raise ValueError('source file not found')
    info=probe(str(path))
    return {'duration':info.duration,'width':info.width,'height':info.height,'has_audio':info.has_audio,'has_video':info.has_video,'fps':info.fps}


def preflight(d):
    from .toolkit import catalog,destination
    c=catalog();allowed={t['id'] for t in c['tools']}|set(c['modern_moves'])
    tool=d['tool']
    if tool not in allowed:raise ValueError('unknown tool')
    source=Path(d['source']).expanduser()
    if not source.is_file():raise ValueError('source file not found')
    d['source']=str(source.resolve())
    info=probe(d['source'])
    if not info.has_video:raise ValueError('source must contain video')
    destination(d['output'],d['source'],*([d['second']] if d.get('second') else []))
    if tool in ['blend-overlay','chroma-key','split-screen','inset-reveal','transition','logo-overlay','reaction-split','pip-frame','reactive-spiral','reactive-glitch'] and not Path(d.get('second','')).is_file():raise ValueError('second local file required')
    if tool in ['kinetic-title','callout'] and not d.get('title','').strip():raise ValueError('supply a label, not guessed captions')
    if tool in ['audio-duck','audio-waveform','extract-audio','repair','cut-gaps','reactive-spiral','reactive-glitch'] and not info.has_audio:raise ValueError('this action requires source audio')
    if tool=='transition' and d.get('effect')=='luma-reveal' and not Path(d.get('matte','')).is_file():raise ValueError('supplied PNG/JPEG matte required')
    if d.get('matte') and Path(d['matte']).resolve()==Path(d['output']).resolve():raise ValueError('matte source is protected')
    timed=set(c['modern_moves'])-{'split-screen','reaction-split'}|{'export-gif','extract-clip','reverse-excerpt','instant-replay','freeze-frame','export-frame'}
    if tool in timed:
        start=float(d.get('start',1));duration=float(d.get('duration',.45))
        if not math.isfinite(start) or start<0 or start>=info.duration:raise ValueError(f'start time outside source: choose 0 to {info.duration:.3f}s')
        if tool not in ['export-frame','freeze-frame'] and (not math.isfinite(duration) or duration<=0 or start+duration>info.duration+.001):raise ValueError(f'interval outside source: start {start:g}s + duration {duration:g}s exceeds {info.duration:.3f}s')
    if tool=='freeze-frame' and (not math.isfinite(duration) or not .1<=duration<=10 or start>=info.duration-.1):raise ValueError('freeze needs interior source time and .1-10s hold')
    if tool=='callout' and duration<.6:raise ValueError('callout duration must be at least .6s')
    from .filter_checks import verify,workload
    capability=verify(tool,d.get('effect'))
    return {'duration':info.duration,'width':info.width,'height':info.height,'has_audio':info.has_audio,'capability':capability,'workload':workload(tool,info),
            'paths':long_path_status([d['source'],d['output'],d.get('second','')])}
