"""Job queue on Postgres with FOR UPDATE SKIP LOCKED (ADR-0001).

A job is leased by setting locked_at; stages refresh it. A `running` job whose lease
expired (worker crashed) is claimed again, until it has used `max_attempts`.
"""

import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import psycopg
from tabforge_score import Score
from tabforge_score.compare import tuning_name

from tabforge_worker.arrange.fretting import Weights
from tabforge_worker.arrange.quantize import Rhythm
from tabforge_worker.separation import DEFAULT_SEPARATION

MAX_ATTEMPTS_ERROR = "max_attempts_exceeded"

_CLAIM = """
WITH next AS (
    SELECT j.id
    FROM jobs j
    WHERE j.status = 'queued'
       OR (j.status = 'running' AND j.locked_at < now() - make_interval(secs => %(lease_s)s))
    ORDER BY j.created_at
    FOR UPDATE SKIP LOCKED
    LIMIT 1
)
UPDATE jobs
SET status = 'running', stage = NULL, error_code = NULL,
    attempts = jobs.attempts + 1, locked_at = now(), updated_at = now()
FROM next, audio_assets a
WHERE jobs.id = next.id AND a.id = jobs.audio_id
RETURNING jobs.id, jobs.audio_id, jobs.attempts, a.source_kind, a.user_id,
          a.storage_key, a.content_type, jobs.tab_id, jobs.separation
"""


@dataclass(frozen=True, slots=True)
class ClaimedJob:
    id: uuid.UUID
    audio_id: uuid.UUID
    attempts: int
    source_kind: str
    owner_id: uuid.UUID
    storage_key: str
    content_type: str
    # Set for "Transcrever outra vez" (ADR-0018): the tab gets a new revision, not a new tab.
    tab_id: uuid.UUID | None = None
    # Demucs stems for a band recording (ADR-0019); None = the default.
    separation: str | None = None
    # The owner's tuned string/fret weights (ADR-0011), set by the worker loop; None = default.
    weights: Weights | None = None
    # The owner's learnt quantizer settings (ADR-0021), set by the worker loop; None = default.
    rhythm: Rhythm | None = None


def claim_next(conn: psycopg.Connection[Any], lease_s: int, max_attempts: int) -> ClaimedJob | None:
    """Lease the oldest runnable job, or return None. Jobs over the attempt limit fail."""
    while True:
        with conn.transaction():
            row = conn.execute(_CLAIM, {"lease_s": lease_s}).fetchone()
            if row is None:
                return None
            job = ClaimedJob(*row)
            if job.attempts <= max_attempts:
                return job
            _fail(conn, job.id, MAX_ATTEMPTS_ERROR)


def set_stage(conn: psycopg.Connection[Any], job_id: uuid.UUID, stage: str) -> None:
    """Record the current stage and renew the lease."""
    with conn.transaction():
        conn.execute(
            "UPDATE jobs SET stage = %s, locked_at = now(), updated_at = now() "
            "WHERE id = %s AND status = 'running'",
            (stage, job_id),
        )


def complete(
    conn: psycopg.Connection[Any],
    job: ClaimedJob,
    score: dict[str, Any],
    duration_ms: int | None = None,
    sha256: str | None = None,
    features: dict[str, Any] | None = None,
) -> uuid.UUID | None:
    """Store the generated tab and its first revision, and mark the job done (one transaction).

    A rerun (`job.tab_id`, ADR-0018) adds the revision to that tab instead, keeping its title,
    correct tabs and history; if the tab was deleted meanwhile, a new tab is made.

    Returns None, storing nothing, when the owner deleted their account meanwhile (US-07): the
    job is gone with them. KEY SHARE on the user row orders this against a concurrent delete
    (which waits, then cascades to the new tab) instead of deadlocking on the tab's foreign key.
    """
    title = f"Transcrição {datetime.now(UTC):%Y-%m-%d}"
    with conn.transaction():
        owner = conn.execute(
            "SELECT 1 FROM users u JOIN audio_assets a ON a.user_id = u.id "
            "JOIN jobs j ON j.audio_id = a.id WHERE j.id = %s FOR KEY SHARE OF u",
            (job.id,),
        ).fetchone()
        if owner is None:
            return None
        conn.execute(
            "UPDATE audio_assets SET duration_ms = COALESCE(%s, duration_ms), "
            "sha256 = COALESCE(%s, sha256) WHERE id = %s",
            (duration_ms, sha256, job.audio_id),
        )
        existing = None
        if job.tab_id is not None:  # a rerun: the tab may have been deleted meanwhile
            existing = conn.execute(
                "SELECT id FROM tabs WHERE id = %s AND owner_id = %s FOR UPDATE",
                (job.tab_id, job.owner_id),
            ).fetchone()
        if existing is not None:
            tab_id: uuid.UUID = existing[0]
            conn.execute(
                "UPDATE tabs SET tuning = %s WHERE id = %s", (_tuning_label(score), tab_id)
            )
        else:
            tab_id = _scalar(
                conn,
                "INSERT INTO tabs (owner_id, title, tuning) VALUES (%s, %s, %s) RETURNING id",
                (job.owner_id, title, _tuning_label(score)),
            )
        separation = (job.separation or DEFAULT_SEPARATION) if job.source_kind == "mix" else None
        revision_id = _scalar(
            conn,
            "INSERT INTO tab_revisions (tab_id, score, source, separation) "
            "VALUES (%s, %s::jsonb, 'ai', %s) RETURNING id",
            (tab_id, json.dumps(score), separation),
        )
        if features is not None:  # the rhythm learning quantizes again from these (ADR-0020)
            conn.execute(
                "INSERT INTO revision_features (revision_id, features) VALUES (%s, %s::jsonb)",
                (revision_id, json.dumps(features)),
            )
            # New training data when the tab has a correct tab (ADR-0021): refresh the profile.
            conn.execute(
                "INSERT INTO fretting_profiles (user_id, status, requested_at) "
                "SELECT %s, 'stale', now() WHERE EXISTS "
                "(SELECT 1 FROM tab_references WHERE tab_id = %s) "
                "ON CONFLICT (user_id) DO UPDATE SET status = 'stale', requested_at = now()",
                (job.owner_id, tab_id),
            )
        conn.execute(
            "UPDATE tabs SET current_revision_id = %s WHERE id = %s", (revision_id, tab_id)
        )
        conn.execute(
            "UPDATE jobs SET status = 'done', tab_id = %s, locked_at = NULL, updated_at = now() "
            "WHERE id = %s",
            (tab_id, job.id),
        )
    return tab_id


def _tuning_label(score: dict[str, Any]) -> str:
    """The tab's tuning name ("E standard", "Drop D"...), detected by the pipeline (ADR-0013)."""
    tunings = {tuple(t.tuning) for t in Score.model_validate(score).track_list()}
    return tuning_name(tunings.pop()) if len(tunings) == 1 else "Várias afinações"


def fail(conn: psycopg.Connection[Any], job_id: uuid.UUID, error_code: str) -> None:
    with conn.transaction():
        _fail(conn, job_id, error_code)


def _fail(conn: psycopg.Connection[Any], job_id: uuid.UUID, error_code: str) -> None:
    conn.execute(
        "UPDATE jobs SET status = 'failed', error_code = %s, locked_at = NULL, updated_at = now() "
        "WHERE id = %s",
        (error_code, job_id),
    )


def _scalar(conn: psycopg.Connection[Any], sql: str, params: tuple[Any, ...]) -> uuid.UUID:
    row = conn.execute(sql, params).fetchone()
    if row is None:
        raise RuntimeError("INSERT ... RETURNING returned no row")
    value: uuid.UUID = row[0]
    return value
