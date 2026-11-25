"""ArrangerReply — the Arranger prompt's output contract (shape only)."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.arrange_lib.schema import ArrangerReply, order_dicts, parse_reply

PROPOSAL = {"summary": "Longer intro.", "target_seconds": None,
            "order": [{"section": "A", "offset": 0, "bars": 16, "reason": "DJ room"},
                      {"section": "B"}],
            "changes": [{"label": "intro +16", "reason": "DJs need drums up front"}]}


def test_reply_only_and_proposal_parse():
    r = parse_reply('{"reply": "Sure.", "question": null, "proposal": null}')
    assert r.reply == "Sure." and r.proposal is None and r.question is None
    r = parse_reply('```json\n' + ArrangerReply.model_validate(
        {"reply": "Done.", "proposal": PROPOSAL}).model_dump_json() + '\n```')
    assert r.proposal is not None and r.proposal.order[1].bars is None


def test_question_and_proposal_together_are_rejected():
    with pytest.raises(ValidationError, match="mutually exclusive"):
        ArrangerReply.model_validate({"reply": "Hm.", "proposal": PROPOSAL,
                                      "question": {"text": "Keep it?", "answers": ["Yes", "No"]}})


def test_question_needs_two_or_three_answers():
    with pytest.raises(ValidationError):
        ArrangerReply.model_validate({"reply": "Q", "question": {"text": "Keep?", "answers": ["Yes"]}})
    ok = ArrangerReply.model_validate(
        {"reply": "Q", "question": {"text": "Keep?", "answers": [" Keep it ", "Cut it"]}})
    assert ok.question.answers == ["Keep it", "Cut it"]


def test_garbage_and_empty_order_fail():
    with pytest.raises(ValueError):
        parse_reply("I would move the drop later.")
    with pytest.raises(ValidationError):
        ArrangerReply.model_validate({"reply": "x", "proposal": {**PROPOSAL, "order": []}})
    with pytest.raises(ValidationError):  # negative offsets are never valid
        ArrangerReply.model_validate({"reply": "x", "proposal": {
            **PROPOSAL, "order": [{"section": "A", "offset": -8}]}})


def test_order_dicts_leave_bars_to_the_package_when_omitted():
    r = ArrangerReply.model_validate({"reply": "x", "proposal": PROPOSAL})
    assert order_dicts(r.proposal) == [
        {"section": "A", "offset": 0, "bars": 16, "reason": "DJ room"},
        {"section": "B", "offset": 0}]
