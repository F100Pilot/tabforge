"""Where bar 1 starts (ADR-0022), on GuitarSet: `arrange.downbeat` against the previous rule.

GuitarSet annotates every beat's position in its 4/4 bar. Each microphone recording goes
through Basic Pitch (+ the clean-up) and the librosa beat tracker, as in the worker; notes and
beats are cached under <data>/eval/downbeat/. The grid is the one `quantize` uses (from the
beat at or before the first note); the right phase is that of the first grid beat within a
quarter of a beat of an annotated downbeat. Recordings where the tracker found a tempo more than
10 % off (double, half...) are left out: there the bars cannot be right whatever the phase.

Two cases per recording: as recorded, and 3 cuts that start at a random annotated beat (1-12),
as when the guitar comes in on another beat of the bar. Previous rule: phase 0.

Usage: uv run --extra ml --extra eval python eval/eval_downbeat.py [--workers N]
"""

import argparse
import bisect
import itertools
import json
import random
import statistics
import sys
from multiprocessing import Pool
from pathlib import Path

from _common import GUITARSET_DIRNAME, data_dir

from tabforge_worker.arrange.downbeat import downbeat_phase
from tabforge_worker.arrange.quantize import beat_grid
from tabforge_worker.ports import NoteEvent

TEST_PLAYERS = ("03", "04", "05")
CUTS = 3


def _cache(item: tuple[Path, Path]) -> None:
    wav, out = item
    if out.exists():
        return
    from tabforge_worker.adapters.basic_pitch import BasicPitchOnnxTranscriber
    from tabforge_worker.adapters.librosa_beats import LibrosaBeatTracker
    from tabforge_worker.arrange.clean import clean_notes

    notes = clean_notes(BasicPitchOnnxTranscriber().transcribe(wav))
    beats = LibrosaBeatTracker().beats(wav)
    rows = [[n.onset_s, n.offset_s, n.pitch, n.velocity] for n in notes]
    out.write_text(json.dumps({"notes": rows, "beats": beats}))


def _truth(grid: list[float], times: list[float], positions: list[int]) -> int | None:
    period = statistics.median(b - a for a, b in itertools.pairwise(times))
    for i, t in enumerate(grid):
        j = bisect.bisect_left(times, t)
        near = min((k for k in (j - 1, j) if 0 <= k < len(times)), key=lambda k: abs(times[k] - t))
        if abs(times[near] - t) <= 0.25 * period and positions[near] == 1:
            return i % 4
    return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    root = data_dir(None)
    cache = root / "eval" / "downbeat"
    cache.mkdir(parents=True, exist_ok=True)
    jams = sorted((root / GUITARSET_DIRNAME / "annotation").glob("*.jams"))
    audio = root / GUITARSET_DIRNAME / "audio_mono-mic"
    items = [(audio / f"{j.stem}_mic.wav", cache / f"{j.stem}.json") for j in jams]
    items = [(w, o) for w, o in items if w.exists()]
    if not items:
        print(f"no GuitarSet microphone audio under {audio}", file=sys.stderr)
        return 2
    with Pool(args.workers) as pool:
        pool.map(_cache, items, chunksize=4)

    rng = random.Random(1)  # noqa: S311 (reproducible cuts, not crypto)
    results: dict[tuple[bool, bool], list[tuple[bool, bool]]] = {}  # (test, cut) -> (old, new)
    skipped = 0
    for j in jams:
        cached = cache / f"{j.stem}.json"
        if not cached.exists():
            continue
        doc = json.loads(j.read_text())
        beat_rows = next(a for a in doc["annotations"] if a["namespace"] == "beat_position")["data"]
        times = [b["time"] for b in beat_rows]
        positions = [b["value"]["position"] for b in beat_rows]
        data = json.loads(cached.read_text())
        notes = [NoteEvent(a, b, p, v) for a, b, p, v in data["notes"]]
        tracked = sorted(data["beats"])
        if len(tracked) < 8 or not notes:
            skipped += 1
            continue
        tracked_period = statistics.median(b - a for a, b in itertools.pairwise(tracked))
        true_period = statistics.median(b - a for a, b in itertools.pairwise(times))
        if abs(tracked_period / true_period - 1) > 0.1:
            skipped += 1
            continue
        test = j.stem[:2] in TEST_PLAYERS
        for cut in [0, *(rng.randint(1, 12) for _ in range(CUTS))]:
            start = times[cut] if cut else -1.0
            kept = [n for n in notes if n.onset_s >= start - 0.05]
            beats = [b for b in tracked if b >= start - 0.3 * tracked_period] if cut else tracked
            if len(kept) < 4 or len(beats) < 8:
                continue
            grid = beat_grid(beats, kept[0].onset_s, max(n.offset_s for n in kept))
            truth = _truth(grid, times, positions)
            if truth is None or len(grid) < 8:
                continue
            new = downbeat_phase(kept, grid)
            results.setdefault((test, cut > 0), []).append((truth == 0, truth == new))

    print(f"left out (tempo off by more than 10 %, or too short): {skipped} of {len(jams)}")
    print("right phase           previous   new     cases")
    for test in (False, True):
        for cut in (False, True):
            rows = results.get((test, cut), [])
            if not rows:
                continue
            before = sum(o for o, _ in rows) / len(rows)
            after = sum(n for _, n in rows) / len(rows)
            label = f"{'03-05' if test else '00-02'} {'cut' if cut else 'as recorded'}"
            print(f"{label:<20}  {before:.3f}     {after:.3f}   {len(rows)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
