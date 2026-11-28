import numpy as np
from editmind import smartcutx as sc


def voice(db, seconds=2.0):
    t = np.arange(int(sc.SR * seconds)) / sc.SR
    return (10 ** ((db + 3.0103) / 20) * np.sin(2*np.pi*190*t)).astype('float32')


def test_missing_quiet_tail_protected(monkeypatch):
    pcm = np.concatenate([voice(-25), np.zeros(sc.SR), voice(-47)])
    monkeypatch.setattr(sc, 'decode_pcm', lambda path: pcm)
    words = [{'word':'first', 'start':0, 'end':2}]
    plan = sc.analyze_and_plan('unused', words, 'professional')
    assert all(r['end'] <= 3 or r['start'] >= 5 for r in plan['removals'])
    assert plan['activity_guard']['spans'] >= 2


def test_very_quiet_untranscribed_voice_protected(monkeypatch):
    monkeypatch.setattr(sc, 'decode_pcm', lambda path: voice(-57))
    assert not sc.analyze_and_plan('unused', [], 'professional')['removals']


def test_audio_guard_vetoes_lexical_filler():
    g = sc.Gap(1, 2, -45, 'silence')
    words = [{'word':'um', 'start':1, 'end':2},
             {'word':'veto', 'activity_veto':True, 'start':1.1, 'end':1.9}]
    assert not sc.plan_cuts(3, [g], words, 'professional')['removals']


def test_real_long_digital_silence_still_trimmed(monkeypatch):
    pcm = np.concatenate([voice(-25),np.zeros(3*sc.SR),voice(-47)])
    monkeypatch.setattr(sc, 'decode_pcm', lambda path: pcm)
    plan = sc.analyze_and_plan('unused', [], 'natural')
    assert plan['removed_seconds'] > 1
    assert all(2 < r['start'] < r['end'] < 5 for r in plan['removals'])
