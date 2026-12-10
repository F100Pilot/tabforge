"""Where bar 1 starts (ADR-0022): the beat phase with the bass notes and the chord changes."""

from tabforge_worker.arrange.downbeat import downbeat_phase
from tabforge_worker.ports import NoteEvent

BEAT = 0.5


def _bar_chords(first_downbeat: int, beats: int = 32) -> list[NoteEvent]:
    """A chord per beat; the chord (root in the bass) changes on every downbeat, which falls on
    grid beat `first_downbeat`, then every 4 beats."""
    roots = [40, 45, 43, 38]  # E A G D
    notes = []
    for i in range(beats):
        bar = (i - first_downbeat) // 4
        root = roots[bar % len(roots)]
        on = i * BEAT
        notes += [NoteEvent(on, on + 0.45, root, 100 if (i - first_downbeat) % 4 == 0 else 60)]
        notes += [NoteEvent(on, on + 0.45, root + 7, 70), NoteEvent(on, on + 0.45, root + 12, 70)]
    return notes


def test_finds_the_downbeat_from_chord_changes_and_bass() -> None:
    grid = [i * BEAT for i in range(32)]
    for phase in range(4):
        assert downbeat_phase(_bar_chords(phase), grid) == phase


def test_without_evidence_bar_one_starts_at_the_first_beat() -> None:
    grid = [i * BEAT for i in range(16)]
    same = [NoteEvent(i * BEAT, i * BEAT + 0.4, 52, 80) for i in range(16)]
    assert downbeat_phase(same, grid) == 0
    assert downbeat_phase([], grid) == 0
    assert downbeat_phase(same, [0.0, 0.5]) == 0
