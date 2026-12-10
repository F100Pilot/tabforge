"""Learning the quantizer's settings from the user's correct tabs (ADR-0021), without a database."""

import random

import pytest
from tabforge_score.compare import NoteEvent as RefNote

from tabforge_worker.arrange.quantize import DEFAULT_RHYTHM, Rhythm
from tabforge_worker.ports import NoteEvent
from tabforge_worker.rhythm_learning import (
    MIN_SONGS,
    RhythmSong,
    on_time,
    rhythm_from_json,
    rhythm_to_json,
    song_from_features,
    tune_rhythm,
)

QUARTER_S = 0.5  # 120 bpm


def _song(tab: str, beat_s: float, seed: int, quarters: int = 160) -> RhythmSong:
    """Quarter notes at 120 bpm; the beat tracker found beats every `beat_s` seconds."""
    rng = random.Random(seed)  # noqa: S311 (test data)
    pitches = [rng.randint(45, 70) for _ in range(quarters)]
    notes = tuple(
        NoteEvent(i * QUARTER_S, i * QUARTER_S + 0.4, p, 90) for i, p in enumerate(pitches)
    )
    beats = tuple(i * beat_s for i in range(int(quarters * QUARTER_S / beat_s) + 2))
    reference = tuple(
        RefNote(onset=float(i), pitch=p, string=1, fret=0) for i, p in enumerate(pitches)
    )
    return RhythmSong(tab, notes, beats, (reference,))


def test_on_time_counts_notes_only_at_the_reference_tempo() -> None:
    right = _song("a", QUARTER_S, seed=1)
    doubled = _song("b", QUARTER_S / 2, seed=2)  # the tracker counted twice the beats
    assert on_time(right, DEFAULT_RHYTHM) == 160
    assert on_time(doubled, DEFAULT_RHYTHM) == 0  # lines up only at half the tempo
    assert on_time(doubled, Rhythm(tempo_factor=0.5)) == 160


def test_learns_the_tempo_a_player_is_mistracked_at() -> None:
    songs = [_song(f"t{i}", QUARTER_S / 2, seed=i) for i in range(3)]
    result = tune_rhythm(songs)
    assert (result.status, result.songs, result.notes) == ("ready", 3, 480)
    assert result.rhythm is not None and result.rhythm.tempo_factor == 0.5
    assert result.default_accuracy == 0.0
    assert result.tuned_accuracy == pytest.approx(1.0)


def test_keeps_the_default_when_it_is_already_right() -> None:
    result = tune_rhythm([_song(f"t{i}", QUARTER_S, seed=i) for i in range(2)])
    assert result.status == "ready"
    assert result.rhythm is None
    assert result.default_accuracy == pytest.approx(1.0)


def test_one_song_is_not_enough() -> None:
    # Tempo is chosen per song: halves of one song would always agree, so hold out songs.
    assert MIN_SONGS == 2
    result = tune_rhythm([_song("t0", QUARTER_S / 2, seed=0)])
    assert (result.status, result.rhythm, result.songs) == ("insufficient", None, 1)
    assert result.default_accuracy == 0.0 and result.tuned_accuracy is None


def test_no_songs() -> None:
    result = tune_rhythm([])
    assert (result.status, result.default_accuracy, result.notes) == ("insufficient", None, 0)


def test_a_song_from_stored_features() -> None:
    features = {"notes": [[0.0, 0.4, 60, 90], [0.5, 0.9, 62, 80]], "beats": [0.0, 0.5, 1.0]}
    reference = [{"onset": 0.0, "pitch": 60, "string": 2, "fret": 1, "bar": 1}]
    song = song_from_features("t", features, [reference])
    assert song.notes[1] == NoteEvent(0.5, 0.9, 62, 80)
    assert song.beats == (0.0, 0.5, 1.0)
    assert song.references[0][0].pitch == 60


def test_rhythm_round_trips_through_json() -> None:
    rhythm = Rhythm(tempo_factor=2.0, triplet_ratio=0.25)
    assert rhythm_from_json(rhythm_to_json(rhythm)) == rhythm
    assert rhythm_from_json(None) is None
    assert rhythm_from_json({"tempo_factor": 3.0, "triplet_ratio": 0.5}) is None
    assert rhythm_from_json({"tempo_factor": 1.0}) is None
