"""The real transcription pipeline: S3 audio -> ffmpeg -> (Demucs) -> Basic Pitch + beats -> Score.

An isolated guitar stem gives a Score v2 (one guitar). A band mix gives a Score v3 with the
tracks "Lead" and "Rhythm", split from the notes of the Demucs guitar stem (ADR-0010).

Models are created lazily, once per worker process, through the factories (Demucs and Basic
Pitch take seconds to load). Temporary files live in one directory per job, removed at the end.
"""

import hashlib
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, Protocol

from tabforge_worker.arrange.clean import clean_notes
from tabforge_worker.arrange.fretting import DEFAULT_WEIGHTS
from tabforge_worker.arrange.quantize import DEFAULT_RHYTHM
from tabforge_worker.arrange.tracks import arrange_guitar, arrange_lead_rhythm
from tabforge_worker.arrange.tuning import detect_tuning
from tabforge_worker.media import MediaError, normalize_to_wav, probe_duration_s
from tabforge_worker.pipeline import (
    PipelineError,
    PipelineResult,
    Stage,
    StageCallback,
    plan_stages,
)
from tabforge_worker.ports import BeatTracker, NoteEvent, Separator, StereoAnalyzer, Transcriber
from tabforge_worker.queue import ClaimedJob
from tabforge_worker.separation import stems_for

MAX_DURATION_S = 600.0  # US-01: 10 minutes


class AudioSource(Protocol):
    def download(self, key: str, dst: Path) -> None: ...


class _Lazy[T]:
    def __init__(self, factory: Callable[[], T]) -> None:
        self._factory = factory
        self._value: T | None = None

    def get(self) -> T:
        if self._value is None:
            self._value = self._factory()
        return self._value


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


class RealPipeline:
    def __init__(
        self,
        source: AudioSource,
        transcriber: Callable[[], Transcriber],
        separator: Callable[[], Separator],
        beat_tracker: Callable[[], BeatTracker],
        stereo: Callable[[], StereoAnalyzer],
        max_duration_s: float = MAX_DURATION_S,
        tuning: tuple[int, ...] | None = None,  # None: detected from the notes (ADR-0013)
    ) -> None:
        self._source = source
        self._transcriber = _Lazy(transcriber)
        self._separator = _Lazy(separator)
        self._beats = _Lazy(beat_tracker)
        self._stereo = _Lazy(stereo)
        self._max_duration_s = max_duration_s
        self._tuning = tuning

    def process(self, job: ClaimedJob, on_stage: StageCallback) -> PipelineResult:
        stages = plan_stages(job.source_kind)
        with tempfile.TemporaryDirectory(prefix="tabforge-job-") as tmp:
            work = Path(tmp)
            on_stage(Stage.NORMALIZING)
            original = work / "input"
            self._source.download(job.storage_key, original)
            sha = _sha256(original)
            try:
                duration = probe_duration_s(original, job.content_type)
                if duration > self._max_duration_s:
                    raise PipelineError(
                        "audio_too_long", f"{duration:.0f}s > {self._max_duration_s:.0f}s"
                    )
                audio = work / "audio.wav"
                normalize_to_wav(original, job.content_type, audio)
            except MediaError as exc:
                raise PipelineError("audio_unreadable", str(exc)) from exc

            guitar = audio
            if Stage.SEPARATING in stages:
                on_stage(Stage.SEPARATING)
                guitar = self._separator.get().isolate_guitar(
                    audio, work, stems_for(job.separation)
                )

            on_stage(Stage.TRANSCRIBING)
            # Quiet notes: harmonics and other instruments leaking into the stem (M3-notes).
            notes = clean_notes(self._transcriber.get().transcribe(guitar))
            beats = self._beats.get().beats(audio)

            on_stage(Stage.ARRANGING)
            weights = job.weights or DEFAULT_WEIGHTS  # the owner's tuned weights (ADR-0011)
            rhythm = job.rhythm or DEFAULT_RHYTHM  # the owner's learnt quantizer (ADR-0021)
            tuning = self._tuning or detect_tuning(notes, weights).tuning
            ratios = None
            if job.source_kind == "mix":
                ratios = self._stereo.get().side_ratios(guitar, notes)
                score = arrange_lead_rhythm(notes, beats, ratios, tuning, weights, rhythm)
            else:
                score = arrange_guitar(notes, beats, tuning, weights, rhythm)
        return PipelineResult(
            score.model_dump(mode="json"),
            round(duration * 1000),
            sha,
            features=features(notes, beats, ratios),
        )


def features(
    notes: Sequence[NoteEvent], beats: Sequence[float], ratios: Sequence[float] | None
) -> dict[str, Any]:
    """The quantizer's inputs, rounded to the millisecond (ADR-0020)."""
    return {
        "notes": [[round(n.onset_s, 3), round(n.offset_s, 3), n.pitch, n.velocity] for n in notes],
        "beats": [round(b, 3) for b in beats],
        "side_ratios": None if ratios is None else [round(r, 4) for r in ratios],
    }
