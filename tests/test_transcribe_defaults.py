import sys
from types import SimpleNamespace
from editmind.transcribe import transcribe


def test_vad_disabled_unless_explicit(monkeypatch):
    calls = []
    class FakeModel:
        def __init__(self, *a, **k): pass
        def transcribe(self, path, **kwargs):
            calls.append(kwargs)
            return [], SimpleNamespace(language='ar',language_probability=1)
    monkeypatch.setitem(sys.modules,'faster_whisper',SimpleNamespace(WhisperModel=FakeModel))
    transcribe('unused')
    assert calls[-1]['vad_filter'] is False
    assert calls[-1]['condition_on_previous_text'] is False
    transcribe('unused',vad_filter=True)
    assert calls[-1]['vad_filter'] is True
