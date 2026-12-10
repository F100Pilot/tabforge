"""Transcribe a tab's recording again with the current TabForge (ADR-0018).

The new job is tied to the tab from the start; the worker stores its result as a new `ai`
revision of that tab, so the title, correct tabs and history stay.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select

from tabforge_api.deps import CurrentUser, SessionDep, SettingsDep, limit_writes
from tabforge_api.models import AudioAsset, Job
from tabforge_api.problems import ProblemError
from tabforge_api.routes.jobs import JobOut
from tabforge_api.routes.tabs import owned_tab

router = APIRouter(prefix="/v1/tabs", tags=["tabs"])


class RetranscribeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # ADR-0019: Demucs stems for a band recording; None = the default ("guitar").
    separation: Literal["guitar", "guitar_other_piano"] | None = None


@router.post("/{tab_id}/retranscribe", status_code=201, dependencies=[Depends(limit_writes)])
def retranscribe(
    tab_id: uuid.UUID,
    user: CurrentUser,
    session: SessionDep,
    settings: SettingsDep,
    body: RetranscribeIn | None = None,
) -> JobOut:
    tab = owned_tab(session, user, tab_id, lock=True)  # serialises two clicks on the same tab
    rows = session.execute(
        select(Job, AudioAsset)
        .join(AudioAsset, AudioAsset.id == Job.audio_id)
        .where(Job.tab_id == tab.id, AudioAsset.user_id == user.id)
        .order_by(Job.created_at.desc())
    ).all()
    if any(job.status in ("queued", "running") for job, _ in rows):
        raise ProblemError(409, "already_transcribing", "this tab is being transcribed")
    asset = next((a for _, a in rows if a.status == "uploaded"), None)
    if asset is None:
        raise ProblemError(
            409, "audio_unavailable", "the recording of this tab is no longer stored"
        )
    separation = body.separation if body is not None else None
    if separation is not None and asset.source_kind != "mix":
        raise ProblemError(422, "separation_needs_band", "only band recordings are separated")
    quota = settings.daily_upload_quota
    if quota is not None:
        recent = session.execute(
            select(func.count())
            .select_from(Job)
            .join(AudioAsset, AudioAsset.id == Job.audio_id)
            .where(
                AudioAsset.user_id == user.id,
                Job.created_at > datetime.now(UTC) - timedelta(days=1),
            )
        ).scalar_one()
        if recent >= quota:
            raise ProblemError(
                429,
                "quota_exceeded",
                f"daily limit of {quota} transcriptions reached",
                headers={"Retry-After": "3600"},
            )
    job = Job(audio_id=asset.id, status="queued", attempts=0, tab_id=tab.id, separation=separation)
    session.add(job)
    session.flush()
    session.refresh(job)
    return JobOut.from_model(job)
