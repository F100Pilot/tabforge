"""GET /v1/results (ADR-0018): every track with a correct tab, latest AI revision vs previous."""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from tabforge_score import Score
from tabforge_score.compare import score_events

pytestmark = pytest.mark.db

ME = "dev@tabforge.local"
STANDARD = [64, 59, 55, 50, 45, 40]
RIGHT = [(6, 1), (6, 3), (5, 0), (5, 2)]  # the correct tab: one bar of quarters


def _score(frets: list[tuple[int, int]]) -> dict[str, Any]:
    return {
        "schema_version": 2,
        "tempo_bpm": 100,
        "time_signature": [4, 4],
        "tuning": STANDARD,
        "bars": [
            {"beats": [{"duration": 4, "notes": [{"string": s, "fret": f}]} for s, f in frets]}
        ],
    }


def _double(frets: list[tuple[int, int]]) -> dict[str, Any]:
    """The same notes at twice the tempo: each quarter becomes a half note (two beats)."""
    return {
        **_score(frets),
        "bars": [
            {"beats": [{"duration": 2, "notes": [{"string": s, "fret": f}]} for s, f in pair]}
            for pair in (frets[:2], frets[2:])
        ],
    }


def _notes(frets: list[tuple[int, int]]) -> list[dict[str, Any]]:
    return [
        {"onset": float(e.onset), "pitch": e.pitch, "string": e.string, "fret": e.fret, "bar": 1}
        for e in score_events(Score.model_validate(_score(frets)))
    ]


def _song(
    engine: Engine,
    revisions: list[tuple[str, list[tuple[int, int]]]],
    *,
    kind: str = "mix",
    email: str = ME,
    reference: bool = True,
) -> str:
    """A tab from one recording, with revisions (source, frets) in time order."""
    with engine.begin() as conn:
        user = conn.execute(
            text(
                "INSERT INTO users (email) VALUES (:e) ON CONFLICT ((lower(email))) "
                "DO UPDATE SET email = EXCLUDED.email RETURNING id"
            ),
            {"e": email},
        ).scalar_one()
        tab = conn.execute(
            text("INSERT INTO tabs (owner_id, title) VALUES (:u, 'Riff') RETURNING id"),
            {"u": user},
        ).scalar_one()
        audio = conn.execute(
            text(
                "INSERT INTO audio_assets (user_id, status, source_kind, content_type, size_bytes,"
                " storage_key) VALUES (:u, 'uploaded', :k, 'audio/wav', 10,"
                " gen_random_uuid()::text) RETURNING id"
            ),
            {"u": user, "k": kind},
        ).scalar_one()
        conn.execute(
            text("INSERT INTO jobs (audio_id, status, tab_id) VALUES (:a, 'done', :t)"),
            {"a": audio, "t": tab},
        )
        rev = None
        for minutes, (source, frets) in enumerate(revisions):
            rev = conn.execute(
                text(
                    "INSERT INTO tab_revisions (tab_id, score, source, created_at) VALUES "
                    "(:t, CAST(:s AS jsonb), :src, now() - make_interval(mins => :m)) RETURNING id"
                ),
                {
                    "t": tab,
                    "s": json.dumps(_score(frets)),
                    "src": source,
                    "m": len(revisions) - minutes,
                },
            ).scalar_one()
        conn.execute(
            text("UPDATE tabs SET current_revision_id = :r WHERE id = :t"), {"r": rev, "t": tab}
        )
        if reference:
            conn.execute(
                text(
                    "INSERT INTO tab_references (tab_id, filename, track, notes) "
                    "VALUES (:t, 'song.gp5', 'Lead', CAST(:n AS jsonb))"
                ),
                {"t": tab, "n": json.dumps(_notes(RIGHT))},
            )
    return str(tab)


def test_latest_ai_revision_against_the_previous_one(client: TestClient, engine: Engine) -> None:
    worse = [(6, 1), (5, 0), (4, 0), (4, 2)]  # E... wrong notes: only 1 of 4 right
    better = [(6, 1), (6, 3), (6, 5), (5, 2)]  # all 4 pitches right, one on another string
    tab = _song(engine, [("ai", worse), ("ai", better), ("user", RIGHT)])
    body = client.get("/v1/results").json()
    [item] = body["items"]
    assert (item["tab_id"], item["title"], item["track_index"]) == (tab, "Riff", 0)
    assert (item["source_kind"], item["reference_filename"]) == ("mix", "song.gp5")
    latest, previous = item["latest"], item["previous"]
    assert (latest["matched"], latest["reference_notes"], latest["ai_notes"]) == (4, 4, 4)
    assert latest["recall"] == 1.0 and latest["positions_ok"] == 3
    assert previous["matched"] < latest["matched"]
    assert latest["revision_id"] != previous["revision_id"]
    [totals] = body["totals"]
    assert (totals["source_kind"], totals["songs"], totals["matched"]) == ("mix", 1, 4)
    assert totals["position_accuracy"] == 0.75
    # ADR-0020: rhythm. Every matched attack is on time; same tempo as the correct tab.
    assert (latest["timing_ok"], latest["timing_accuracy"], latest["tempo_ratio"]) == (4, 1.0, 1.0)
    assert (totals["timing_ok"], totals["timing_accuracy"], totals["off_tempo"]) == (4, 1.0, 0)


def test_a_transcription_at_double_tempo_is_flagged(client: TestClient, engine: Engine) -> None:
    tab = _song(engine, [("ai", RIGHT)])
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE tab_revisions SET score = CAST(:s AS jsonb) WHERE tab_id = :t"),
            {"s": json.dumps(_double(RIGHT)), "t": tab},
        )
    [item] = client.get("/v1/results").json()["items"]
    assert item["latest"]["tempo_ratio"] == 2.0  # the transcription counted twice the beats
    assert client.get("/v1/results").json()["totals"][0]["off_tempo"] == 1


def test_each_result_says_which_separation_it_used(client: TestClient, engine: Engine) -> None:
    tab = _song(engine, [("ai", RIGHT), ("ai", RIGHT)])
    with engine.begin() as conn:  # the newest from three stems, the older from the default
        conn.execute(
            text(
                "UPDATE tab_revisions SET separation = CASE WHEN created_at = "
                "(SELECT max(created_at) FROM tab_revisions WHERE tab_id = :t) "
                "THEN 'guitar_other_piano' ELSE 'guitar' END WHERE tab_id = :t"
            ),
            {"t": tab},
        )
    [item] = client.get("/v1/results").json()["items"]
    assert item["latest"]["separation"] == "guitar_other_piano"
    assert item["previous"]["separation"] == "guitar"


def test_edited_and_learned_revisions_do_not_count(client: TestClient, engine: Engine) -> None:
    _song(engine, [("ai", RIGHT), ("learned", RIGHT), ("user", RIGHT)])
    [item] = client.get("/v1/results").json()["items"]
    assert item["latest"]["recall"] == 1.0
    assert item["previous"] is None  # only one AI revision


def test_totals_per_kind_and_only_tabs_with_a_correct_tab(
    client: TestClient, engine: Engine
) -> None:
    _song(engine, [("ai", RIGHT)], kind="guitar_stem")
    _song(engine, [("ai", RIGHT)], kind="mix")
    _song(engine, [("ai", RIGHT)], kind="mix")
    _song(engine, [("ai", RIGHT)], kind="mix", reference=False)
    _song(engine, [("ai", RIGHT)], kind="mix", email="other@example.com")
    body = client.get("/v1/results").json()
    assert len(body["items"]) == 3
    assert {t["source_kind"]: t["songs"] for t in body["totals"]} == {"guitar_stem": 1, "mix": 2}


def test_nothing_yet(client: TestClient, engine: Engine) -> None:
    assert client.get("/v1/results").json() == {"items": [], "totals": []}
