"""POST /v1/tabs/{id}/retranscribe (ADR-0018): a new job for the tab's audio, same tab."""

import pytest
from conftest import FakeStore, _settings
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from test_delete_api import _song

from tabforge_api.main import create_app

pytestmark = pytest.mark.db


def test_queues_a_job_for_the_same_audio_and_tab(
    client: TestClient, engine: Engine, store: FakeStore
) -> None:
    song = _song(engine, store)
    resp = client.post(f"/v1/tabs/{song['tab']}/retranscribe")
    assert resp.status_code == 201, resp.text
    job = resp.json()
    assert (job["status"], job["tab_id"]) == ("queued", song["tab"])
    with engine.connect() as conn:
        audio = conn.execute(text("SELECT count(DISTINCT audio_id), count(*) FROM jobs")).one()
    assert tuple(audio) == (1, 2)  # same recording, two jobs
    assert client.get(f"/v1/jobs/{job['id']}").json()["status"] == "queued"


def test_refused_while_the_tab_is_being_transcribed(
    client: TestClient, engine: Engine, store: FakeStore
) -> None:
    song = _song(engine, store)
    assert client.post(f"/v1/tabs/{song['tab']}/retranscribe").status_code == 201
    resp = client.post(f"/v1/tabs/{song['tab']}/retranscribe")
    assert resp.status_code == 409
    assert resp.json()["code"] == "already_transcribing"


@pytest.mark.parametrize("status", ["expired", "rejected"])
def test_refused_when_the_audio_is_gone(
    client: TestClient, engine: Engine, store: FakeStore, status: str
) -> None:
    song = _song(engine, store)
    with engine.begin() as conn:
        conn.execute(text("UPDATE audio_assets SET status = :s"), {"s": status})
    resp = client.post(f"/v1/tabs/{song['tab']}/retranscribe")
    assert resp.status_code == 409
    assert resp.json()["code"] == "audio_unavailable"


def test_a_tab_without_a_recording(client: TestClient, engine: Engine, store: FakeStore) -> None:
    song = _song(engine, store)
    with engine.begin() as conn:
        conn.execute(text("UPDATE jobs SET tab_id = NULL"))
    resp = client.post(f"/v1/tabs/{song['tab']}/retranscribe")
    assert resp.status_code == 409
    assert resp.json()["code"] == "audio_unavailable"


def test_only_the_owner(client: TestClient, engine: Engine, store: FakeStore) -> None:
    song = _song(engine, store, email="other@example.com")
    assert client.post(f"/v1/tabs/{song['tab']}/retranscribe").status_code == 404


def test_counts_for_the_daily_quota_online(engine: Engine, database_url: str) -> None:
    store = FakeStore()
    client = TestClient(create_app(_settings(database_url, daily_upload_limit=2), store=store))
    song = _song(engine, store)  # its own job counts
    first = client.post(f"/v1/tabs/{song['tab']}/retranscribe")
    assert first.status_code == 201
    with engine.begin() as conn:  # the rerun finished; another one would be the third today
        conn.execute(text("UPDATE jobs SET status = 'done'"))
    resp = client.post(f"/v1/tabs/{song['tab']}/retranscribe")
    assert resp.status_code == 429
    assert resp.json()["code"] == "quota_exceeded"


def test_a_band_recording_can_choose_its_separation(
    client: TestClient, engine: Engine, store: FakeStore
) -> None:
    # ADR-0019: _song makes "mix" recordings.
    song = _song(engine, store)
    resp = client.post(
        f"/v1/tabs/{song['tab']}/retranscribe", json={"separation": "guitar_other_piano"}
    )
    assert resp.status_code == 201, resp.text
    with engine.connect() as conn:
        separations = conn.execute(text("SELECT separation FROM jobs ORDER BY created_at")).all()
    assert [s for (s,) in separations] == [None, "guitar_other_piano"]


def test_an_unknown_separation_is_refused(
    client: TestClient, engine: Engine, store: FakeStore
) -> None:
    song = _song(engine, store)
    resp = client.post(f"/v1/tabs/{song['tab']}/retranscribe", json={"separation": "drums"})
    assert resp.status_code == 422


def test_a_guitar_only_recording_has_nothing_to_separate(
    client: TestClient, engine: Engine, store: FakeStore
) -> None:
    song = _song(engine, store)
    with engine.begin() as conn:
        conn.execute(text("UPDATE audio_assets SET source_kind = 'guitar_stem'"))
    resp = client.post(f"/v1/tabs/{song['tab']}/retranscribe", json={"separation": "guitar"})
    assert resp.status_code == 422
    assert resp.json()["code"] == "separation_needs_band"
    assert client.post(f"/v1/tabs/{song['tab']}/retranscribe").status_code == 201
