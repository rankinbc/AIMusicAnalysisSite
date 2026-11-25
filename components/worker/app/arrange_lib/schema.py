"""The Arranger's output contract (PRP "Arranger reply").

The LLM never supplies bar numbers we trust: ``order`` items are validated
again by ``audio_analysis.arrange.normalize_order`` / ``build_cut_list`` and all
stats are computed, never echoed. This schema only checks SHAPE.
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ..verdict_lib.json_extraction import extract_json_object


class _Loose(BaseModel):
    # Extra keys from the model are dropped, not fatal: a stray "notes" field
    # must not cost the user a retry.
    model_config = ConfigDict(extra="ignore")


class ArrangerQuestion(_Loose):
    text: str = Field(min_length=1, max_length=300)
    answers: list[str] = Field(min_length=2, max_length=3)

    @field_validator("answers")
    @classmethod
    def _answers_non_empty(cls, v: list[str]) -> list[str]:
        out = [a.strip() for a in v]
        if any(not a or len(a) > 80 for a in out):
            raise ValueError("each answer must be 1-80 characters")
        return out


class ArrangerOrderItem(_Loose):
    section: str = Field(min_length=1, max_length=8)
    offset: int = Field(default=0, ge=0)
    bars: int | None = Field(default=None, ge=1)
    reason: str | None = Field(default=None, max_length=300)


class ArrangerChange(_Loose):
    label: str = Field(min_length=1, max_length=60)
    reason: str = Field(min_length=1, max_length=400)


class ArrangerProposal(_Loose):
    summary: str = Field(min_length=1, max_length=600)
    target_seconds: float | None = Field(default=None, gt=0, le=3600)
    order: list[ArrangerOrderItem] = Field(min_length=1, max_length=200)
    changes: list[ArrangerChange] = Field(default_factory=list, max_length=30)


class ArrangerReply(_Loose):
    reply: str = Field(min_length=1, max_length=1200)
    question: ArrangerQuestion | None = None
    proposal: ArrangerProposal | None = None

    @model_validator(mode="after")
    def _question_xor_proposal(self) -> "ArrangerReply":
        if self.question is not None and self.proposal is not None:
            raise ValueError("question and proposal are mutually exclusive — send one")
        return self


def parse_reply(text: str) -> ArrangerReply:
    """Fenced or bare JSON -> validated reply. Raises ``ValueError`` (no JSON
    object) or ``pydantic.ValidationError`` (wrong shape)."""
    return ArrangerReply.model_validate(extract_json_object(text))


def order_dicts(proposal: ArrangerProposal) -> list[dict]:
    """Order items as the plain dicts ``audio_analysis.arrange`` expects
    (``bars`` omitted when the model left it to default to the full section)."""
    out: list[dict] = []
    for item in proposal.order:
        d: dict = {"section": item.section, "offset": item.offset}
        if item.bars is not None:
            d["bars"] = item.bars
        if item.reason:
            d["reason"] = item.reason
        out.append(d)
    return out
