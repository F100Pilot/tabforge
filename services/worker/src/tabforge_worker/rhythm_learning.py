"""Learn the quantizer's settings from a player's correct tabs (ADR-0021). Pure; no database.

Training data, one song per tab: the notes and beats its latest `ai` revision was quantized from
(`revision_features`, ADR-0020) and the correct tab of each of its tracks. For every candidate
`Rhythm` (tempo factor x triplet ratio) the notes are quantized again and compared with the
correct tab; the measure is the notes on time (`Comparison.timing_ok`) when the comparison lines
the transcription up at the correct tab's own tempo (scale 1), else none: counting twice or half
the beats is a rhythm error even if every attack lines up.

The tempo depends on the song, so the halves of one song would always agree: with `MIN_SONGS`
or more songs, each song is held out in turn and placed with the candidate best on the others,
and the result is accepted only if those held-out songs beat the default (`learning.choose`).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from itertools import product
from typing import Any, Literal

from tabforge_score.compare import NoteEvent as RefNote
from tabforge_score.compare import compare

from tabforge_worker.arrange.quantize import (
    DEFAULT_RHYTHM,
    TICKS_PER_BEAT,
    Rhythm,
    quantize,
    scale_beats,
)
from tabforge_worker.learning import choose
from tabforge_worker.ports import NoteEvent

MIN_SONGS = 2
MIN_NOTES = 200
MAX_SONGS = 30  # newest songs; bounds a refresh to seconds
TEMPO_FACTORS = (1.0, 0.5, 2.0)
TRIPLET_RATIOS = (0.0, 0.25, 0.5, 0.75, 1.0)
CANDIDATES: tuple[Rhythm, ...] = tuple(
    dict.fromkeys(
        [DEFAULT_RHYTHM, *(Rhythm(f, t) for f, t in product(TEMPO_FACTORS, TRIPLET_RATIOS))]
    )
)


@dataclass(frozen=True, slots=True)
class RhythmSong:
    tab: str
    notes: tuple[NoteEvent, ...]
    beats: tuple[float, ...]
    references: tuple[tuple[RefNote, ...], ...]  # one per track with a correct tab

    @property
    def reference_notes(self) -> int:
        return sum(len(r) for r in self.references)


@dataclass(frozen=True, slots=True)
class RhythmResult:
    status: Literal["ready", "insufficient"]
    rhythm: Rhythm | None  # accepted, better than the default; else None
    default_accuracy: float | None
    tuned_accuracy: float | None  # leave-one-song-out
    songs: int
    notes: int


def on_time(song: RhythmSong, rhythm: Rhythm) -> int:
    """Reference notes matched on time, at the reference's tempo, with `rhythm`."""
    quantized = quantize(
        song.notes, scale_beats(song.beats, rhythm.tempo_factor), triplet_ratio=rhythm.triplet_ratio
    )
    ai = [
        RefNote(onset=Fraction(event.start, TICKS_PER_BEAT), pitch=pitch, string=1, fret=0)
        for event in quantized.events
        for pitch in event.pitches
    ]
    total = 0
    for reference in song.references:
        result = compare(ai, reference)
        if result.scale == 1.0:
            total += result.timing_ok
    return total


def tune_rhythm(songs: Sequence[RhythmSong]) -> RhythmResult:
    used = [s for s in songs if s.reference_notes][:MAX_SONGS]
    notes = sum(s.reference_notes for s in used)
    if notes == 0:
        return RhythmResult("insufficient", None, None, None, len(used), 0)
    if len(used) < MIN_SONGS or notes < MIN_NOTES:
        default = sum(on_time(s, DEFAULT_RHYTHM) for s in used)
        return RhythmResult("insufficient", None, default / notes, None, len(used), notes)
    counts = [[on_time(song, candidate) for candidate in CANDIDATES] for song in used]
    choice = choose(counts, notes, cross_validate=True)
    return RhythmResult(
        "ready",
        CANDIDATES[choice.index] if choice.accepted else None,
        choice.default_accuracy,
        choice.tuned_accuracy,
        len(used),
        notes,
    )


def song_from_features(
    tab: str, features: Mapping[str, Any], references: Sequence[Sequence[Mapping[str, Any]]]
) -> RhythmSong:
    """A song from a `revision_features` row and its tracks' `tab_references.notes`."""
    return RhythmSong(
        tab,
        tuple(NoteEvent(float(a), float(b), int(p), int(v)) for a, b, p, v in features["notes"]),
        tuple(float(t) for t in features["beats"]),
        tuple(tuple(RefNote(**n) for n in notes) for notes in references),
    )


def rhythm_to_json(rhythm: Rhythm) -> dict[str, float]:
    return {"tempo_factor": rhythm.tempo_factor, "triplet_ratio": rhythm.triplet_ratio}


def rhythm_from_json(value: Any) -> Rhythm | None:
    """A stored rhythm, or None if absent or not one of the candidates."""
    if not isinstance(value, dict) or set(value) != {"tempo_factor", "triplet_ratio"}:
        return None
    try:
        rhythm = Rhythm(float(value["tempo_factor"]), float(value["triplet_ratio"]))
    except (TypeError, ValueError):
        return None
    return rhythm if rhythm in CANDIDATES else None
