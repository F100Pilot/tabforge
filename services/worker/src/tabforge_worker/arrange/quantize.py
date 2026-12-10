"""Rhythmic quantization: transcribed notes + beat times -> events on a tick grid.

Decisions (ADR-0002, M0 results):
- Onsets snap to a grid of 12 ticks per beat, which holds both sixteenths (3 ticks) and
  eighth-note triplets (4 ticks). A beat uses triplets only when they fit its onsets clearly
  better than sixteenths.
- Durations come from the next onset (legato), not from Basic Pitch offsets (offset F1 was
  0.55 in M0). Offsets are only used to detect rests of one beat or more.
- The grid starts at the beat at or before the first onset; bar 1 starts on the downbeat the
  caller found (`downbeat`, ADR-0022), with rests before a pickup. The meter is 4/4.
"""

import bisect
import itertools
import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass, field

from tabforge_worker.ports import NoteEvent

TICKS_PER_BEAT = 12
BEATS_PER_BAR = 4
TICKS_PER_BAR = TICKS_PER_BEAT * BEATS_PER_BAR
SIXTEENTH = 3
TRIPLET_EIGHTH = 4
DEFAULT_BEAT_S = 0.5  # 120 bpm when the beat tracker finds nothing usable
# A beat switches to triplets only if they cut the snapping error by more than half.
TRIPLET_ADVANTAGE = 0.5


@dataclass(frozen=True, slots=True)
class Rhythm:
    """The quantizer's learnable settings (ADR-0021)."""

    tempo_factor: float = 1.0  # beats from the tracker x this: 0.5, 1 or 2 (`scale_beats`)
    triplet_ratio: float = TRIPLET_ADVANTAGE  # `quantize(triplet_ratio=...)`


DEFAULT_RHYTHM = Rhythm()


@dataclass(frozen=True, slots=True)
class Event:
    """Notes struck together, from tick `start` until tick `end` (exclusive)."""

    start: int
    end: int
    pitches: tuple[int, ...]
    velocities: tuple[int, ...] = field(default=(), compare=False)


@dataclass(frozen=True, slots=True)
class Quantized:
    events: tuple[Event, ...]
    triplet_beats: frozenset[int]
    total_ticks: int
    tempo_bpm: int


class _Grid:
    def __init__(self, beats: Sequence[float], first: float, last: float) -> None:
        clean = sorted({b for b in beats if b >= 0})
        diffs = [b - a for a, b in itertools.pairwise(clean) if b > a]
        self.period = statistics.median(diffs) if diffs else DEFAULT_BEAT_S
        times = clean if len(clean) >= 2 else [first]
        while times[0] > first + 1e-9:
            times.insert(0, times[0] - self.period)
        while len(times) > 1 and times[1] <= first + 1e-9:
            times.pop(0)
        while times[-1] < last + self.period:
            times.append(times[-1] + self.period)
        self.times = times

    def locate(self, t: float) -> tuple[int, float]:
        """Beat index containing `t` and the position inside it (0..1)."""
        i = max(0, min(bisect.bisect_right(self.times, t) - 1, len(self.times) - 2))
        start, end = self.times[i], self.times[i + 1]
        return i, max(0.0, (t - start) / (end - start))


def beat_grid(beats: Sequence[float], first: float, last: float) -> list[float]:
    """The beat times `quantize` places notes on for notes from `first` to `last` (seconds)."""
    return list(_Grid(beats, first, last).times)


def _snap_error(fracs: list[float], divisions: int) -> float:
    return sum(abs(f - round(f * divisions) / divisions) for f in fracs)


def scale_beats(beats: Sequence[float], factor: float) -> list[float]:
    """The beat grid at another tempo (ADR-0021): 0.5 keeps every other beat, 2 adds the
    midpoints; 1 (or fewer than two beats) leaves it as it is. Sorted on the way."""
    ordered = sorted(beats)
    if factor == 1.0 or len(ordered) < 2:
        return ordered
    if factor == 0.5:
        return ordered[::2]
    if factor == 2.0:
        doubled = [t for a, b in itertools.pairwise(ordered) for t in (a, (a + b) / 2)]
        return [*doubled, ordered[-1]]
    raise ValueError(f"tempo factor must be 0.5, 1 or 2, not {factor}")


def quantize(
    notes: Sequence[NoteEvent],
    beats: Sequence[float],
    span: tuple[float, float] | None = None,
    triplet_ratio: float = TRIPLET_ADVANTAGE,
    downbeat: int = 0,
) -> Quantized:
    """Place notes on the tick grid. `beats` are beat times in seconds (any order).

    `span` (first onset, last offset) fixes where bar 1 starts and how far the grid goes, so
    that several tracks cut from the same notes (Lead/Rhythm, ADR-0010) share one grid; by
    default it is the span of `notes`. A beat uses triplets when they snap its onsets with
    less than `triplet_ratio` times the error of sixteenths (0: never; learnt, ADR-0021).
    `downbeat` (0-3) is the index of the first downbeat in the grid (`beat_grid`): the beats
    before it become the end of bar 1, after rests (ADR-0022).
    """
    if not notes and span is None:
        return Quantized((), frozenset(), TICKS_PER_BAR, _tempo(DEFAULT_BEAT_S))

    first = min([n.onset_s for n in notes] + ([span[0]] if span else []))
    last = max([n.offset_s for n in notes] + ([span[1]] if span else []))
    grid = _Grid(beats, first, last)
    if not notes:
        return Quantized((), frozenset(), TICKS_PER_BAR, _tempo(grid.period))

    pickup = (BEATS_PER_BAR - downbeat % BEATS_PER_BAR) % BEATS_PER_BAR  # beats of rest first
    by_beat: dict[int, list[float]] = {}
    for n in notes:
        i, f = grid.locate(n.onset_s)
        by_beat.setdefault(i + pickup, []).append(f)
    triplets = frozenset(
        i
        for i, fracs in by_beat.items()
        if len(fracs) >= 2 and _snap_error(fracs, 3) < triplet_ratio * _snap_error(fracs, 4)
    )

    def snap(t: float) -> int:
        i, f = grid.locate(t)
        i += pickup
        if i in triplets:
            return i * TICKS_PER_BEAT + round(f * 3) * TRIPLET_EIGHTH
        return i * TICKS_PER_BEAT + round(f * 4) * SIXTEENTH

    def step(tick: int) -> int:
        return TRIPLET_EIGHTH if tick // TICKS_PER_BEAT in triplets else SIXTEENTH

    grouped: dict[int, dict[int, tuple[int, int]]] = {}  # start -> pitch -> (velocity, off)
    for n in notes:
        start = snap(n.onset_s)
        off = snap(n.offset_s)
        slot = grouped.setdefault(start, {})
        velocity, previous_off = slot.get(n.pitch, (0, 0))
        slot[n.pitch] = (max(velocity, n.velocity), max(previous_off, off))

    starts = sorted(grouped)
    events: list[Event] = []
    for index, start in enumerate(starts):
        slot = grouped[start]
        off = max(max(o for _, o in slot.values()), start + step(start))
        if index + 1 < len(starts):
            nxt = starts[index + 1]
            end = off if off <= nxt - TICKS_PER_BEAT else nxt
        else:
            end = off
        pitches = tuple(sorted(slot))
        events.append(Event(start, end, pitches, tuple(slot[p][0] for p in pitches)))

    total = max(TICKS_PER_BAR, math.ceil(events[-1].end / TICKS_PER_BAR) * TICKS_PER_BAR)
    return Quantized(tuple(events), triplets, total, _tempo(grid.period))


def _tempo(beat_s: float) -> int:
    return max(20, min(400, round(60 / beat_s)))
