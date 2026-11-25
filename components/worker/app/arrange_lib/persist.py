"""Idempotent Arrange row writes + the Arranger's input load.

Every terminalizing helper only moves a row that is still non-terminal, so the
actor's own failure arm, the run-log give-up hook and a BFF cancel can race
without clobbering each other (cancel wins: a cancelled message is never
completed, and its proposal is never created).
"""
from __future__ import annotations

import json
import logging
import math
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from aimusic_shared.models_arrange import (
    MESSAGE_COMPLETE,
    MESSAGE_FAILED,
    MESSAGE_PENDING,
    PREP_FAILED,
    PREP_PENDING,
    PREP_PROCESSING,
    PREP_READY,
    PROPOSAL_FAILED,
    PROPOSAL_PENDING,
    PROPOSAL_RENDERING,
    ArrangeMessage,
    ArrangePrep,
    ArrangeProposal,
    Arrangement,
)

from ..db_sync import SessionFactory
from .context import Turn, TurnInput, apply_overlay

logger = logging.getLogger(__name__)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _default(o: Any) -> Any:
    item = getattr(o, "item", None)  # numpy scalars
    if callable(item):
        return item()
    tolist = getattr(o, "tolist", None)  # numpy arrays
    if callable(tolist):
        return tolist()
    return str(o)


def json_safe(obj: Any) -> Any:
    """Strict-JSON copy for a jsonb column: numpy -> python, NaN/inf -> null
    (Postgres jsonb rejects the NaN tokens Python's json emits)."""
    def _clean(x: Any) -> Any:
        if isinstance(x, float) and not math.isfinite(x):
            return None
        if isinstance(x, dict):
            return {k: _clean(v) for k, v in x.items()}
        if isinstance(x, list):
            return [_clean(v) for v in x]
        return x
    return _clean(json.loads(json.dumps(obj, default=_default),
                             parse_constant=lambda _c: float("nan")))


# ── prep ───────────────────────────────────────────────────────────────────

def ensure_prep_row(version_id: uuid.UUID) -> None:
    """Create the version's prep row as ``pending`` if it has none, so the
    Structure card shows "Detecting…" instead of POSTing a second prepare."""
    try:
        with SessionFactory.begin() as s:
            exists = s.execute(select(ArrangePrep.id).where(
                ArrangePrep.song_version_id == version_id)).first()
            if exists is None:
                s.add(ArrangePrep(song_version_id=version_id, status=PREP_PENDING,
                                  user_edits={}, prep_version=0))
    except IntegrityError:
        pass  # the BFF created it concurrently — exactly what we wanted


def mark_prep_failed(version_id: uuid.UUID, error: str) -> None:
    with SessionFactory.begin() as s:
        prep = s.execute(select(ArrangePrep).where(
            ArrangePrep.song_version_id == version_id)).scalars().first()
        if prep is None or prep.status not in (PREP_PENDING, PREP_PROCESSING):
            return
        prep.status = PREP_FAILED
        prep.error = error[:2000]
        prep.updated_at = utc_now()


# ── proposals ──────────────────────────────────────────────────────────────

def mark_proposal_failed(proposal_id: uuid.UUID, error: str) -> None:
    with SessionFactory.begin() as s:
        p = s.get(ArrangeProposal, proposal_id)
        if p is None or p.status not in (PROPOSAL_PENDING, PROPOSAL_RENDERING):
            return
        p.status = PROPOSAL_FAILED
        p.error = error[:2000]


# ── messages ───────────────────────────────────────────────────────────────

def mark_message_failed(message_id: uuid.UUID, content: str, *, error: str | None = None,
                        llm_call_id: str | None = None) -> bool:
    """Pending assistant row -> failed. Returns False when it was no longer
    pending (cancelled / already terminal)."""
    with SessionFactory.begin() as s:
        m = s.get(ArrangeMessage, message_id)
        if m is None or m.status != MESSAGE_PENDING:
            return False
        m.status = MESSAGE_FAILED
        m.content = content
        m.error = (error or "")[:2000] or None
        m.llm_call_id = llm_call_id
        m.completed_at = utc_now()
        return True


@dataclass
class ArrangerInputs:
    message_id: uuid.UUID
    arrangement_id: uuid.UUID
    user_id: uuid.UUID | None
    prep_ready: bool
    song_map: dict | None          # overlay applied (renames / best / locked)
    turn: TurnInput
    latest_proposal_id: uuid.UUID | None


def load_arranger_inputs(message_id: uuid.UUID) -> ArrangerInputs | None:
    """Short read tx. ``None`` = nothing to do (missing / not pending / not an
    assistant row — a cancelled or duplicate delivery)."""
    with SessionFactory.begin() as s:
        msg = s.get(ArrangeMessage, message_id)
        if msg is None or msg.status != MESSAGE_PENDING or msg.role != "assistant":
            return None
        arr = s.get(Arrangement, msg.arrangement_id)
        if arr is None:
            return None
        prep = s.execute(select(ArrangePrep).where(
            ArrangePrep.song_version_id == arr.song_version_id)).scalars().first()
        rows = s.execute(select(ArrangeMessage).where(
            ArrangeMessage.arrangement_id == arr.id)).scalars().all()
        proposals = s.execute(select(ArrangeProposal).where(
            ArrangeProposal.arrangement_id == arr.id)).scalars().all()

        ordinal_of = {p.id: p.ordinal for p in proposals}
        # Ties on created_at happen (user + pending assistant share one
        # SaveChanges): the user turn sorts first.
        rows = sorted(rows, key=lambda m: (m.created_at, 0 if m.role == "user" else 1, str(m.id)))
        idx = next(i for i, m in enumerate(rows) if m.id == msg.id)
        user_idx = next((i for i in range(idx - 1, -1, -1) if rows[i].role == "user"), None)
        request_row = rows[user_idx] if user_idx is not None else None
        prior = rows[:user_idx] if user_idx is not None else rows[:idx]
        history = [
            Turn(role=m.role, content=m.content or "",
                 proposal_ordinal=ordinal_of.get(m.proposal_id) if m.proposal_id else None)
            for m in prior
            if (m.role == "user" and m.status != "cancelled")
            or (m.role == "assistant" and m.status == MESSAGE_COMPLETE)
        ]
        answering = None
        if request_row is not None and request_row.answer_to is not None:
            asked = s.get(ArrangeMessage, request_row.answer_to)
            if asked is not None and isinstance(asked.question, dict):
                answering = str(asked.question.get("text") or "") or None

        by_ordinal = sorted(proposals, key=lambda p: p.ordinal)
        latest = by_ordinal[-1] if by_ordinal else None
        kept = next((p for p in proposals if p.id == arr.kept_proposal_id), None)
        prep_ready = bool(prep is not None and prep.status == PREP_READY
                          and isinstance(prep.song_map, dict))
        return ArrangerInputs(
            message_id=msg.id,
            arrangement_id=arr.id,
            user_id=arr.user_id,
            prep_ready=prep_ready,
            song_map=(apply_overlay(prep.song_map, prep.user_edits)
                      if prep_ready and prep is not None else None),
            turn=TurnInput(
                request=(request_row.content if request_row is not None else "") or "",
                mode=msg.mode or (request_row.mode if request_row is not None else "qa") or "qa",
                history=history,
                kept=(kept.ordinal, kept.order or []) if kept is not None else None,
                latest=(latest.ordinal, latest.order or []) if latest is not None else None,
                answering=answering,
            ),
            latest_proposal_id=latest.id if latest is not None else None,
        )


@dataclass
class NewProposal:
    request: str
    summary: str
    order: list
    cut_list: dict
    reasons: list
    findings: list
    stats: dict
    target_seconds: int | None
    prompt_version: str | None
    model: str | None
    parent_id: uuid.UUID | None


def complete_message(message_id: uuid.UUID, *, content: str, question: dict | None,
                     llm_call_id: str | None,
                     proposal: NewProposal | None) -> tuple[bool, uuid.UUID | None]:
    """Complete the pending assistant row (+ create its proposal) in ONE tx.
    Returns ``(written, proposal_id)``; ``written=False`` means the message was
    cancelled meanwhile and the result is discarded. Retries once on an
    ordinal collision with a concurrent manual edit."""
    for attempt in (1, 2):
        try:
            with SessionFactory.begin() as s:
                m = s.get(ArrangeMessage, message_id)
                if m is None or m.status != MESSAGE_PENDING:
                    return False, None
                proposal_id = None
                if proposal is not None:
                    top = s.execute(select(func.max(ArrangeProposal.ordinal)).where(
                        ArrangeProposal.arrangement_id == m.arrangement_id)).scalar()
                    proposal_id = uuid.uuid4()
                    s.add(ArrangeProposal(
                        id=proposal_id, arrangement_id=m.arrangement_id,
                        ordinal=int(top or 0) + 1, parent_id=proposal.parent_id,
                        source="arranger", request=proposal.request[:1000],
                        summary=proposal.summary, order=json_safe(proposal.order),
                        cut_list=json_safe(proposal.cut_list),
                        reasons=json_safe(proposal.reasons),
                        findings=json_safe(proposal.findings), stats=json_safe(proposal.stats),
                        daw_ticks=[], target_seconds=proposal.target_seconds,
                        prompt_version=proposal.prompt_version, model=proposal.model,
                        llm_call_id=llm_call_id, status=PROPOSAL_PENDING,
                        created_at=utc_now(),
                    ))
                    s.flush()  # the proposal must exist before the message points at it
                m.status = MESSAGE_COMPLETE
                m.content = content
                m.question = json_safe(question) if question is not None else None
                m.proposal_id = proposal_id
                m.llm_call_id = llm_call_id
                m.error = None
                m.completed_at = utc_now()
                return True, proposal_id
        except IntegrityError:
            if attempt == 2:
                raise
            logger.info("run_arranger: ordinal collision for message %s — retrying", message_id)
    return False, None  # pragma: no cover — loop always returns or raises
