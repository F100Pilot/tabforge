"""The user's own songs as the measure of TabForge (ADR-0018).

For every track with a correct tab: the comparison of the latest `ai` revision and of the one
before (after "Transcrever outra vez"), and totals per kind of recording. Edited, corrected and
`learned` revisions do not count: this measures what the transcription produced.
"""

import uuid
from collections import defaultdict
from datetime import datetime
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select
from tabforge_score import Score
from tabforge_score.compare import Comparison, NoteEvent, compare, score_events

from tabforge_api.deps import CurrentUser, SessionDep
from tabforge_api.models import AudioAsset, Job, Tab, TabReference, TabRevision

router = APIRouter(prefix="/v1/results", tags=["results"])

MAX_TABS = 100  # newest tabs with a correct tab


class Counts(BaseModel):
    reference_notes: int
    ai_notes: int
    matched: int
    positions_ok: int  # matched notes on the correct string and fret
    recall: float  # "notas encontradas"
    precision: float  # 1 - "notas a mais"
    f1: float
    position_accuracy: float | None
    timing_ok: int  # matched notes on time: within 1/8 of a quarter (ADR-0020)
    timing_accuracy: float | None  # "ritmo certo": timing_ok / matched


class RevisionResult(Counts):
    revision_id: uuid.UUID
    created_at: datetime
    # The transcription's tempo over the correct tab's: 2 = it counted twice the beats.
    tempo_ratio: float
    separation: str | None  # Demucs stems of a band recording (ADR-0019)


class ResultItem(BaseModel):
    tab_id: uuid.UUID
    title: str
    track_index: int
    track_name: str | None  # of the latest AI revision; None if it has no such track
    reference_filename: str
    reference_track: str
    source_kind: str | None  # guitar_stem | mix, from the recording
    latest: RevisionResult | None
    previous: RevisionResult | None


class KindTotals(Counts):
    source_kind: str
    songs: int  # tracks with a latest result
    off_tempo: int  # of them, transcribed at double or half the tempo


class Results(BaseModel):
    items: list[ResultItem]
    totals: list[KindTotals]


def _counts(reference: int, ai: int, matched: int, positions: int, timing: int) -> dict[str, Any]:
    return {
        "reference_notes": reference,
        "ai_notes": ai,
        "matched": matched,
        "positions_ok": positions,
        "recall": round(matched / reference, 4) if reference else 0.0,
        "precision": round(matched / ai, 4) if ai else 0.0,
        "f1": round(2 * matched / (reference + ai), 4) if reference + ai else 0.0,
        "position_accuracy": round(positions / matched, 4) if matched else None,
        "timing_ok": timing,
        "timing_accuracy": round(timing / matched, 4) if matched else None,
    }


def _measure(
    revision: TabRevision, track: int, reference: list[NoteEvent]
) -> RevisionResult | None:
    score = Score.model_validate(revision.score)
    if track >= len(score.track_list()):
        return None
    result: Comparison = compare(score_events(score, track), reference)
    positions = sum(b.positions_ok for b in result.bars)
    return RevisionResult(
        revision_id=revision.id,
        created_at=revision.created_at,
        separation=revision.separation,
        tempo_ratio=round(1 / result.scale, 4),
        **_counts(
            result.reference_notes, result.ai_notes, result.matched, positions, result.timing_ok
        ),
    )


@router.get("")
def get_results(user: CurrentUser, session: SessionDep) -> Results:
    tabs = (
        session.execute(
            select(Tab)
            .where(Tab.owner_id == user.id, Tab.id.in_(select(TabReference.tab_id)))
            .order_by(Tab.created_at.desc())
            .limit(MAX_TABS)
        )
        .scalars()
        .all()
    )
    items: list[ResultItem] = []
    totals: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0, 0, 0, 0, 0])
    for tab in tabs:
        revisions = (
            session.execute(
                select(TabRevision)
                .where(TabRevision.tab_id == tab.id, TabRevision.source == "ai")
                .order_by(TabRevision.created_at.desc(), TabRevision.id.desc())
                .limit(2)
            )
            .scalars()
            .all()
        )
        kind = session.execute(
            select(AudioAsset.source_kind)
            .join(Job, Job.audio_id == AudioAsset.id)
            .where(Job.tab_id == tab.id)
            .order_by(Job.created_at.desc())
            .limit(1)
        ).scalar_one_or_none()
        references = (
            session.execute(
                select(TabReference)
                .where(TabReference.tab_id == tab.id)
                .order_by(TabReference.track_index)
            )
            .scalars()
            .all()
        )
        for ref in references:
            notes = [NoteEvent(**n) for n in ref.notes]
            latest = _measure(revisions[0], ref.track_index, notes) if revisions else None
            previous = (
                _measure(revisions[1], ref.track_index, notes) if len(revisions) > 1 else None
            )
            names = (
                [t.name for t in Score.model_validate(revisions[0].score).track_list()]
                if revisions
                else []
            )
            items.append(
                ResultItem(
                    tab_id=tab.id,
                    title=tab.title,
                    track_index=ref.track_index,
                    track_name=names[ref.track_index] if ref.track_index < len(names) else None,
                    reference_filename=ref.filename,
                    reference_track=ref.track,
                    source_kind=kind,
                    latest=latest,
                    previous=previous,
                )
            )
            if latest is not None and kind is not None:
                t = totals[kind]
                t[0] += 1
                t[1] += latest.reference_notes
                t[2] += latest.ai_notes
                t[3] += latest.matched
                t[4] += latest.positions_ok
                t[5] += latest.timing_ok
                t[6] += int(latest.tempo_ratio != 1.0)
    return Results(
        items=items,
        totals=[
            KindTotals(
                source_kind=kind,
                songs=t[0],
                off_tempo=t[6],
                **_counts(t[1], t[2], t[3], t[4], t[5]),
            )
            for kind, t in sorted(totals.items())
        ],
    )
