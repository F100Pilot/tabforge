"""Where bar 1 starts: the beat of the grid (mod 4) that is the downbeat (ADR-0022).

There is no downbeat tracker. In 4/4 guitar parts, chords change and bass notes fall mostly on
the first beat of the bar, so each of the four phases gets the mean, over its beats, of:
- how much the sounding pitch classes change from the previous beat (Jaccard distance), and
- the velocity of the attacks in the low quarter of the pitches, on the beat;
each feature normalised by its mean over all beats, with equal weights. The best phase wins; on
a tie, or with nothing to go on, the first beat (phase 0, the previous rule).

Chosen on GuitarSet players 00-02 with Basic Pitch notes and librosa beats; players 03-05
(docs/eval/M3-downbeat.md): right phase 0.36 -> 0.45 from the start of the excerpt, 0.21 ->
0.45 when the guitar comes in on another beat.
"""

import bisect
import itertools
import statistics
from collections.abc import Sequence

from tabforge_worker.ports import NoteEvent

BEATS_PER_BAR = 4
CHANGE_WEIGHT = 0.5
BASS_WEIGHT = 0.5
LOW_SHARE = 0.25  # bass notes: the lowest quarter of the pitches
ON_BEAT = 1 / 8  # of a beat: an attack this close counts as on the beat
MIN_BEATS = 2 * BEATS_PER_BAR


def _normalised(values: list[float]) -> list[float]:
    mean = sum(values) / len(values)
    return [v / mean for v in values] if mean else [0.0] * len(values)


def downbeat_phase(notes: Sequence[NoteEvent], grid: Sequence[float]) -> int:
    """Index (0-3) of the first downbeat among the beat times `grid` (in order)."""
    if len(grid) < MIN_BEATS or not notes:
        return 0
    period = statistics.median(b - a for a, b in itertools.pairwise(grid))
    tolerance = period * ON_BEAT
    pitches = sorted(n.pitch for n in notes)
    low = pitches[int(len(pitches) * LOW_SHARE)]
    count = len(grid)
    bass = [0.0] * count
    classes: list[set[int]] = [set() for _ in range(count)]
    for note in notes:
        i = bisect.bisect_left(grid, note.onset_s - tolerance)
        if i < count and abs(grid[i] - note.onset_s) <= tolerance and note.pitch <= low:
            bass[i] += note.velocity
        first = max(0, bisect.bisect_right(grid, note.onset_s) - 1)
        for j in range(first, min(count, bisect.bisect_left(grid, note.offset_s))):
            classes[j].add(note.pitch % 12)
    change = [0.0] + [
        len(classes[i] ^ classes[i - 1]) / len(classes[i] | classes[i - 1])
        if classes[i] | classes[i - 1]
        else 0.0
        for i in range(1, count)
    ]
    combined = [
        CHANGE_WEIGHT * c + BASS_WEIGHT * b
        for c, b in zip(_normalised(change), _normalised(bass), strict=True)
    ]
    scores = [statistics.fmean(combined[phase::BEATS_PER_BAR]) for phase in range(BEATS_PER_BAR)]
    best = max(scores)
    return scores.index(best)  # the first phase on a tie
