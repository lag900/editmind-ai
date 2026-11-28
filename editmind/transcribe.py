"""Speech-to-text via faster-whisper (local, CTranslate2-based).

Local-first: models download once from HuggingFace and run offline after.
No cloud API is ever called for transcription.

GPU-unvalidated: device="cuda" with int8 float16 compute is the intended
path for the RTX 4050 6 GB target, but it has NOT been benchmarked on that
machine yet. The tested path today is CPU + int8, which works everywhere.
Word-level timestamps are enabled because captions and cut safety depend
on them (spec sections 9 and 17).
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Word:
    start: float
    end: float
    word: str
    probability: float | None = None


@dataclass
class Segment:
    start: float
    end: float
    text: str
    words: list[Word] = field(default_factory=list)


@dataclass
class Transcript:
    language: str
    language_probability: float
    segments: list[Segment]
    vad_filter: bool = False

    def to_dict(self) -> dict:
        return {
            "settings": {"vad_filter": self.vad_filter, "condition_on_previous_text": False},
            "language": self.language,
            "language_probability": self.language_probability,
            "segments": [
                {
                    "start": s.start,
                    "end": s.end,
                    "text": s.text,
                    "words": [
                        {"start": w.start, "end": w.end, "word": w.word,
                         "probability": w.probability}
                        for w in s.words
                    ],
                }
                for s in self.segments
            ],
        }


def transcribe(
    path: str,
    model_size: str = "small",
    device: str = "cpu",
    compute_type: str = "int8",
    language: str | None = None,
    vad_filter: bool = False,
) -> Transcript:
    """Transcribe a media file with word-level timestamps.

    Raises RuntimeError with a clear message when faster-whisper is not
    installed - we never substitute a fake transcript.
    """
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError(
            "faster-whisper is not installed. Run: pip install faster-whisper "
            "(models download once, then run fully offline)."
        ) from exc

    model = WhisperModel(model_size, device=device, compute_type=compute_type)
    segments_iter, info = model.transcribe(
        path,
        language=language,
        word_timestamps=True,
        vad_filter=vad_filter,  # Off: pre-filter discarded quiet speakers in real clips.
        condition_on_previous_text=False,
    )
    segments: list[Segment] = []
    for seg in segments_iter:
        words = [
            Word(start=w.start, end=w.end, word=w.word, probability=w.probability)
            for w in (seg.words or [])
            if w.start is not None and w.end is not None
        ]
        segments.append(Segment(start=seg.start, end=seg.end, text=seg.text.strip(), words=words))
    return Transcript(
        language=info.language,
        language_probability=info.language_probability,
        segments=segments,
        vad_filter=vad_filter,
    )
