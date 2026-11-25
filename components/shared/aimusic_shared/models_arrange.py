# SQLAlchemy 2.0 mirror of the EF Core Arrange entities
# (components/bff/src/Spectr.Data/Entities/Arrange*.cs + Arrangement.cs,
# migration AddArrange — PRPs/archive/2026-11-25_arrange-m1-m3.md "Database"). EF Core owns the
# schema; this file only mirrors it for the worker (prepare_arrangement,
# run_arranger, render_arrangement). Kept out of models.py (already ~970 lines);
# the worker imports from here directly. Same rule as models.py: never add a
# column here that EF does not have.
#
# Every table cascades from song_versions (directly or through its parent), so
# deleting a version / an account's versions removes all Arrange rows; only the
# render OBJECTS need explicit deletion (account_deletion_actor, BFF DeleteVersion).
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import (
    JSON,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from .models import Base

# Status vocabularies (PRP "Wire contract" — the BFF and frontend use the same strings).
PREP_PENDING = "pending"
PREP_PROCESSING = "processing"
PREP_READY = "ready"
PREP_FAILED = "failed"

PROPOSAL_PENDING = "pending"
PROPOSAL_RENDERING = "rendering"
PROPOSAL_READY = "ready"
PROPOSAL_FAILED = "failed"

MESSAGE_PENDING = "pending"
MESSAGE_COMPLETE = "complete"
MESSAGE_FAILED = "failed"
MESSAGE_CANCELLED = "cancelled"

RENDER_READY = "ready"
RENDER_FAILED = "failed"

# int[] in Postgres; JSON on sqlite so the worker's in-memory test databases
# (Base.metadata.create_all) can still build the table. Postgres type unchanged.
_INT_ARRAY = ARRAY(Integer).with_variant(JSON(), "sqlite")


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column("id", UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def _created_at() -> Mapped[datetime]:
    return mapped_column(
        "created_at", DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ArrangePrep(Base):
    """One song map per version (status pending/processing/ready/failed)."""

    __tablename__ = "arrange_preps"
    __table_args__ = (
        UniqueConstraint("song_version_id", name="ix_arrange_preps_song_version_id"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    song_version_id: Mapped[uuid.UUID] = mapped_column(
        "song_version_id",
        UUID(as_uuid=True),
        ForeignKey("song_versions.id", ondelete="CASCADE"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column("status", Text, nullable=False, default=PREP_PENDING)
    error: Mapped[Optional[str]] = mapped_column("error", Text, nullable=True)
    prep_version: Mapped[int] = mapped_column("prep_version", Integer, nullable=False, default=0)
    song_map: Mapped[Optional[Any]] = mapped_column("song_map", JSONB, nullable=True)
    # {renames:{id:label}, boundaries:[bar…]|null, grid:{tempo,downbeat_s}|null,
    #  best:id|null, locked:[id…]} — an overlay; never written into song_map.
    user_edits: Mapped[Any] = mapped_column(
        "user_edits", JSONB, nullable=False, default=dict, server_default=text("'{}'")
    )
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = mapped_column(
        "updated_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class Arrangement(Base):
    """One arrangement per song version (PRP D3)."""

    __tablename__ = "arrangements"
    __table_args__ = (
        UniqueConstraint("song_version_id", name="ix_arrangements_song_version_id"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    song_version_id: Mapped[uuid.UUID] = mapped_column(
        "song_version_id",
        UUID(as_uuid=True),
        ForeignKey("song_versions.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column("user_id", UUID(as_uuid=True), nullable=False)
    kept_proposal_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        "kept_proposal_id", UUID(as_uuid=True), nullable=True
    )
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = mapped_column(
        "updated_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class ArrangeProposal(Base):
    """A proposed order of the song's own pieces (Arranger or a manual edit)."""

    __tablename__ = "arrange_proposals"
    __table_args__ = (
        UniqueConstraint(
            "arrangement_id", "ordinal", name="ix_arrange_proposals_arrangement_id_ordinal"
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    arrangement_id: Mapped[uuid.UUID] = mapped_column(
        "arrangement_id",
        UUID(as_uuid=True),
        ForeignKey("arrangements.id", ondelete="CASCADE"),
        nullable=False,
    )
    ordinal: Mapped[int] = mapped_column("ordinal", Integer, nullable=False)
    parent_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        "parent_id", UUID(as_uuid=True), nullable=True
    )
    source: Mapped[str] = mapped_column("source", Text, nullable=False)  # arranger | user_edit
    request: Mapped[Optional[str]] = mapped_column("request", Text, nullable=True)
    summary: Mapped[str] = mapped_column("summary", Text, nullable=False, default="")
    order: Mapped[Any] = mapped_column("order", JSONB, nullable=False, default=list)
    cut_list: Mapped[Optional[Any]] = mapped_column("cut_list", JSONB, nullable=True)
    # DTO field `changes` — [{label, reason}].
    reasons: Mapped[Any] = mapped_column("reasons", JSONB, nullable=False, default=list)
    findings: Mapped[Any] = mapped_column("findings", JSONB, nullable=False, default=list)
    stats: Mapped[Optional[Any]] = mapped_column("stats", JSONB, nullable=True)
    daw_plan: Mapped[Optional[Any]] = mapped_column("daw_plan", JSONB, nullable=True)
    daw_ticks: Mapped[list[int]] = mapped_column(
        "daw_ticks", _INT_ARRAY, nullable=False, default=list, server_default=text("'{}'")
    )
    target_seconds: Mapped[Optional[int]] = mapped_column("target_seconds", Integer, nullable=True)
    prompt_version: Mapped[Optional[str]] = mapped_column("prompt_version", Text, nullable=True)
    model: Mapped[Optional[str]] = mapped_column("model", Text, nullable=True)
    # llm_calls.id is a ULID string (String(40)), exactly like coach_messages.llm_call_id.
    llm_call_id: Mapped[Optional[str]] = mapped_column("llm_call_id", String(40), nullable=True)
    status: Mapped[str] = mapped_column("status", Text, nullable=False, default=PROPOSAL_PENDING)
    error: Mapped[Optional[str]] = mapped_column("error", Text, nullable=True)
    created_at: Mapped[datetime] = _created_at()


class ArrangeRender(Base):
    """One server render of a proposal; the latest ready one is served."""

    __tablename__ = "arrange_renders"
    __table_args__ = (Index("ix_arrange_renders_proposal_id", "proposal_id"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    proposal_id: Mapped[uuid.UUID] = mapped_column(
        "proposal_id",
        UUID(as_uuid=True),
        ForeignKey("arrange_proposals.id", ondelete="CASCADE"),
        nullable=False,
    )
    storage_key: Mapped[Optional[str]] = mapped_column("storage_key", Text, nullable=True)
    render_version: Mapped[int] = mapped_column("render_version", Integer, nullable=False)
    join_scores: Mapped[Any] = mapped_column("join_scores", JSONB, nullable=False, default=list)
    seconds: Mapped[Optional[float]] = mapped_column("seconds", Float, nullable=True)
    status: Mapped[str] = mapped_column("status", Text, nullable=False, default=RENDER_READY)
    error: Mapped[Optional[str]] = mapped_column("error", Text, nullable=True)
    created_at: Mapped[datetime] = _created_at()


class ArrangeMessage(Base):
    """Arranger chat turn. The BFF writes the user row + a pending assistant row;
    run_arranger completes / fails the assistant row (cancel wins)."""

    __tablename__ = "arrange_messages"
    __table_args__ = (
        Index("ix_arrange_messages_arrangement_id_created_at", "arrangement_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    arrangement_id: Mapped[uuid.UUID] = mapped_column(
        "arrangement_id",
        UUID(as_uuid=True),
        ForeignKey("arrangements.id", ondelete="CASCADE"),
        nullable=False,
    )
    role: Mapped[str] = mapped_column("role", Text, nullable=False)  # user | assistant
    status: Mapped[str] = mapped_column("status", Text, nullable=False, default=MESSAGE_COMPLETE)
    mode: Mapped[str] = mapped_column("mode", Text, nullable=False, default="qa")
    content: Mapped[str] = mapped_column("content", Text, nullable=False, default="")
    question: Mapped[Optional[Any]] = mapped_column("question", JSONB, nullable=True)
    answer_to: Mapped[Optional[uuid.UUID]] = mapped_column(
        "answer_to", UUID(as_uuid=True), nullable=True
    )
    proposal_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        "proposal_id", UUID(as_uuid=True), nullable=True
    )
    llm_call_id: Mapped[Optional[str]] = mapped_column("llm_call_id", String(40), nullable=True)
    error: Mapped[Optional[str]] = mapped_column("error", Text, nullable=True)
    created_at: Mapped[datetime] = _created_at()
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        "completed_at", DateTime(timezone=True), nullable=True
    )
