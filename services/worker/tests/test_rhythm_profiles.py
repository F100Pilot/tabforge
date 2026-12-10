"""The rhythm profile on Postgres (ADR-0021): stored features + correct tabs -> learnt rhythm."""

import json
import random
import uuid
from typing import Any

import psycopg
import pytest
from psycopg.types.json import Jsonb
from test_profiles import _row, _stale, _user

from tabforge_worker import profiles, queue
from tabforge_worker.arrange.quantize import Rhythm
from tabforge_worker.pipeline import STUB_SCORE

pytestmark = pytest.mark.db

Conn = psycopg.Connection[Any]
QUARTER_S = 0.5


def _song(conn: Conn, user: uuid.UUID, beat_s: float, seed: int, quarters: int = 160) -> uuid.UUID:
    """A tab with a correct tab (quarter notes) and an ai revision whose features have beats
    every `beat_s` seconds (QUARTER_S / 2: the tracker counted twice the beats)."""
    rng = random.Random(seed)  # noqa: S311 (test data)
    pitches = [rng.randint(45, 70) for _ in range(quarters)]
    tab = conn.execute(
        "INSERT INTO tabs (owner_id, title) VALUES (%s, 'Song') RETURNING id", (user,)
    ).fetchone()
    assert tab is not None
    revision = conn.execute(
        "INSERT INTO tab_revisions (tab_id, score, source) VALUES (%s, %s, 'ai') RETURNING id",
        (tab[0], Jsonb(STUB_SCORE)),
    ).fetchone()
    assert revision is not None
    features = {
        "notes": [[i * QUARTER_S, i * QUARTER_S + 0.4, p, 90] for i, p in enumerate(pitches)],
        "beats": [i * beat_s for i in range(int(quarters * QUARTER_S / beat_s) + 2)],
        "side_ratios": None,
    }
    conn.execute(
        "INSERT INTO revision_features (revision_id, features) VALUES (%s, %s)",
        (revision[0], Jsonb(features)),
    )
    reference = [
        {"onset": float(i), "pitch": p, "string": 1, "fret": 0, "bar": 1 + i // 4}
        for i, p in enumerate(pitches)
    ]
    conn.execute(
        "INSERT INTO tab_references (tab_id, filename, track, notes) VALUES (%s, 's.gp', 'L', %s)",
        (tab[0], json.dumps(reference)),
    )
    tab_id: uuid.UUID = tab[0]
    return tab_id


def test_refresh_learns_and_stores_the_rhythm(conn: Conn) -> None:
    user = _user(conn)
    for seed in range(2):
        _song(conn, user, QUARTER_S / 2, seed)
    _stale(conn, user)
    refreshed = profiles.refresh_next(conn)
    assert refreshed is not None and refreshed.rhythm.status == "ready"
    row = _row(conn, user)
    assert (row["rhythm_status"], row["rhythm_songs"]) == ("ready", 2)
    assert row["rhythm"]["tempo_factor"] == 0.5
    assert row["rhythm_tuned_accuracy"] > row["rhythm_default_accuracy"]
    rhythm = profiles.accepted_rhythm(conn, user)
    assert rhythm is not None and rhythm.tempo_factor == 0.5


def test_one_song_is_stored_as_insufficient(conn: Conn) -> None:
    user = _user(conn)
    _song(conn, user, QUARTER_S / 2, seed=1)
    _stale(conn, user)
    profiles.refresh_next(conn)
    row = _row(conn, user)
    assert (row["rhythm_status"], row["rhythm"], row["rhythm_songs"]) == ("insufficient", None, 1)
    assert profiles.accepted_rhythm(conn, user) is None


def test_only_the_latest_ai_revision_with_features_counts(conn: Conn) -> None:
    user = _user(conn)
    tab = _song(conn, user, QUARTER_S / 2, seed=3)
    conn.execute(  # a newer ai revision without features (made before ADR-0020) is skipped
        "INSERT INTO tab_revisions (tab_id, score, source) VALUES (%s, %s, 'ai')",
        (tab, Jsonb(STUB_SCORE)),
    )
    songs = profiles.load_rhythm_songs(conn, user)
    assert [s.tab for s in songs] == [str(tab)]
    assert len(songs[0].references) == 1


def test_accepted_rhythm_ignores_unknown_values(conn: Conn) -> None:
    user = _user(conn)
    _stale(conn, user)
    conn.execute(
        "UPDATE fretting_profiles SET rhythm = %s, rhythm_status = 'ready' WHERE user_id = %s",
        (Jsonb({"tempo_factor": 3.0, "triplet_ratio": 0.5}), user),
    )
    assert profiles.accepted_rhythm(conn, user) is None
    conn.execute(
        "UPDATE fretting_profiles SET rhythm = %s WHERE user_id = %s",
        (Jsonb({"tempo_factor": 2.0, "triplet_ratio": 0.25}), user),
    )
    assert profiles.accepted_rhythm(conn, user) == Rhythm(2.0, 0.25)


def test_a_new_transcription_of_a_tab_with_a_correct_tab_marks_the_profile(conn: Conn) -> None:
    from test_queue import _job

    _job(conn)
    job = queue.claim_next(conn, lease_s=600, max_attempts=3)
    assert job is not None
    first = queue.complete(conn, job, STUB_SCORE, features={"notes": [], "beats": []})
    assert first is not None
    assert conn.execute(
        "SELECT count(*) FROM fretting_profiles WHERE user_id = %s", (job.owner_id,)
    ).fetchone() == (0,)  # no correct tab: nothing to learn
    conn.execute(
        "INSERT INTO tab_references (tab_id, filename, track, notes) VALUES (%s, 'a', 'L', '[]')",
        (first,),
    )
    conn.execute(
        "INSERT INTO jobs (audio_id, tab_id) SELECT audio_id, tab_id FROM jobs WHERE tab_id = %s",
        (first,),
    )
    rerun = queue.claim_next(conn, lease_s=600, max_attempts=3)
    assert rerun is not None
    queue.complete(conn, rerun, STUB_SCORE, features={"notes": [], "beats": []})
    assert _row(conn, job.owner_id)["status"] == "stale"
