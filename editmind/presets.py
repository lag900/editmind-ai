"""One-click chained recipes built only from existing, separately tested tools."""
import json
import tempfile
from pathlib import Path
from .media import probe
from .toolkit import destination,transition

PRESETS={
 'reactive-spiral':{'move':'beat-zoom','transition':'spiral-wipe','about':'Loudness zoom on the outgoing clip, then spiral wipe into the next'},
 'reactive-glitch':{'move':'beat-split','transition':'glitch-blocks','about':'Loudness red-blue split on the outgoing clip, then glitch-block swap into the next'},
}


def run_preset(name,a,b,output,seconds=.6,a_start=0,b_start=0,length=3,intensity=1,width=1280,height=720):
    from .modern_moves import apply as move
    if name not in PRESETS:raise ValueError('unknown preset')
    destination(output,a,b)
    if not probe(a).has_audio:raise ValueError('first clip needs audio: the move follows its loudness')
    with tempfile.TemporaryDirectory(prefix='editmind-preset-') as work:
        mid=str(Path(work)/'a.mp4')
        move(PRESETS[name]['move'],a,mid,a_start,length,intensity=intensity)
        facts=transition(mid,b,output,PRESETS[name]['transition'],seconds,a_start=a_start,b_start=b_start,length=length,width=width,height=height)
    facts.update({'tool':'preset','preset':name,'steps':[PRESETS[name]['move'],PRESETS[name]['transition']],
        'review':'The move follows loudness only, then the transition joins the next clip. Inspect the boundary; not tuned for faces or speech.'})
    Path(output+'.tool.json').write_text(json.dumps(facts,indent=2))
    return facts
