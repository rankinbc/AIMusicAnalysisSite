"""run_arranger: one Arranger turn — retries, rules, persistence, cancel wins."""
from __future__ import annotations

import json
import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from aimusic_shared.models_arrange import ArrangeMessage, ArrangeProposal
from app import arrange_actor, arranger_actor
from app.llm.errors import LlmBudgetExceeded

from .conftest import make_fake_aa, seed_arrangement

GOOD = {"reply": "Got it: longer DJ intro.", "question": None, "proposal": {
    "summary": "Intro is now 32 bars.", "target_seconds": None,
    "order": [{"section": "A", "bars": 16, "reason": "DJ room"}, {"section": "A"},
              {"section": "B"}, {"section": "C"}, {"section": "D"}, {"section": "E"}],
    "changes": [{"label": "intro +16", "reason": "DJs need 32 bars of drums"}]}}

WEAK_LAST = {"reply": "Moved drop 1 last.", "question": None, "proposal": {
    "summary": "x", "order": [{"section": "A"}, {"section": "D"}, {"section": "C"},
                              {"section": "B"}], "changes": []}}


def _weak_drop_last(order):
    if order and order[-1]["section"] == "B":
        return [{"rule": "final_drop_fullest", "kind": "hard", "section": "B",
                 "message": "the last drop is not the fullest", "numbers": {}}]
    return []


@pytest.fixture
def run(db, monkeypatch):
    """Scripted gateway + fake package; returns (seed, calls, sent renders)."""
    state = {"calls": [], "script": [], "sent": []}

    def complete_sync(**kw):
        state["calls"].append(kw)
        step = state["script"].pop(0)
        if isinstance(step, BaseException):
            raise step
        if callable(step):
            step = step()
        text = step if isinstance(step, str) else json.dumps(step)
        return SimpleNamespace(text=text, llm_call_id=f"01CALL{len(state['calls'])}",
                               model="claude-test")

    monkeypatch.setattr(arranger_actor.llm_gateway, "complete_sync", complete_sync)
    monkeypatch.setattr(arranger_actor, "aa", make_fake_aa(breaks=_weak_drop_last))
    monkeypatch.setattr(arrange_actor.render_arrangement, "send",
                        lambda *a, **k: state["sent"].append(a))

    def go(script, **seed_kw):
        seed = seed_arrangement(db, **seed_kw)
        state["script"] = list(script)
        arranger_actor.run_arranger(str(seed.assistant_message_id))
        with db() as s:
            msg = s.get(ArrangeMessage, seed.assistant_message_id)
            props = s.execute(select(ArrangeProposal)).scalars().all()
        return msg, props, state

    return go


def test_valid_proposal_is_persisted_and_render_enqueued(run):
    msg, props, state = run([GOOD])
    assert msg.status == "complete" and msg.content == GOOD["reply"]
    assert msg.llm_call_id == "01CALL1" and msg.completed_at is not None
    assert len(props) == 1
    p = props[0]
    assert msg.proposal_id == p.id
    assert (p.ordinal, p.source, p.status, p.parent_id) == (1, "arranger", "pending", None)
    assert p.request == "give me a DJ intro" and p.prompt_version == "1.1.0"
    assert p.model == "claude-test" and p.llm_call_id == "01CALL1"
    assert p.order[0] == {"section": "A", "offset": 0, "bars": 16, "reason": "DJ room"}
    assert p.order[1] == {"section": "A", "offset": 0, "bars": 16}
    assert p.cut_list["total_bars"] == 112 and len(p.cut_list["joins"]) == 5
    assert p.stats["new_bars"] == 112
    assert p.reasons == [{"label": "intro +16", "reason": "DJs need 32 bars of drums"}]
    assert [f["kind"] for f in p.findings] == ["soft"]
    assert state["sent"] == [(str(p.id),)]
    call = state["calls"][0]
    assert (call["purpose"], call["prompt_slug"], call["tier"]) == ("arrange", "arranger", None)
    assert call["cache_system"] is True and "SONG MAP" in call["cached_context"]
    assert "REQUEST: give me a DJ intro" in call["user"]
    assert call["max_tokens"] == 4000 and call["correlation_id"] == str(msg.id)


def test_hard_break_retries_once_then_answers_without_a_proposal(run):
    msg, props, state = run([WEAK_LAST, WEAK_LAST])
    assert len(state["calls"]) == 2
    assert "rule final_drop_fullest at section B" in state["calls"][1]["user"]
    assert msg.status == "complete" and props == [] and msg.proposal_id is None
    assert "I couldn't satisfy: the last drop is not the fullest" in msg.content
    assert "which drop comes last" in msg.content
    assert state["sent"] == []


def test_hard_break_then_fixed_proposal_is_kept(run):
    msg, props, state = run([WEAK_LAST, GOOD])
    assert len(state["calls"]) == 2 and len(props) == 1 and msg.proposal_id == props[0].id


def test_unit_error_counts_as_a_hard_break_with_the_package_message(run):
    bad = json.loads(json.dumps(GOOD))
    bad["proposal"]["order"][0]["bars"] = 12
    msg, props, state = run([bad, GOOD])
    assert "rule unit: Offsets and lengths must be multiples of 8 bars" in state["calls"][1]["user"]
    assert len(props) == 1


def test_invalid_json_retries_once_then_fails(run):
    msg, props, state = run(["not json at all", "still not json"])
    assert len(state["calls"]) == 2
    assert "not valid against the JSON contract" in state["calls"][1]["user"]
    assert msg.status == "failed" and msg.content == arranger_actor.GARBLED
    assert msg.llm_call_id == "01CALL2" and props == []


def test_budget_exceeded_fails_with_the_unavailable_line(run):
    msg, props, state = run([LlmBudgetExceeded("tier_budget", "free tier spent")])
    assert msg.status == "failed" and msg.content == "Arranging is unavailable right now."
    assert "LlmBudgetExceeded" in msg.error and props == []


def test_question_reply_is_stored(run):
    q = {"reply": "One thing first.", "question": {"text": "Keep the vocal breakdown?",
                                                   "answers": ["Keep it", "Cut it"]},
         "proposal": None}
    msg, props, _ = run([q])
    assert msg.status == "complete" and msg.question == q["question"] and props == []


def test_cancelled_before_start_is_skipped_without_an_llm_call(run):
    msg, props, state = run([GOOD], assistant_status="cancelled")
    assert state["calls"] == [] and msg.status == "cancelled" and props == []


def test_cancel_during_the_llm_call_discards_the_result(run, db):
    def cancel_then_answer():
        with db.begin() as s:
            m = s.execute(select(ArrangeMessage).where(ArrangeMessage.role == "assistant")).scalar_one()
            m.status = "cancelled"
        return GOOD

    msg, props, state = run([cancel_then_answer])
    assert msg.status == "cancelled" and props == [] and state["sent"] == []


def test_prep_not_ready_fails_without_an_llm_call(run):
    msg, props, state = run([GOOD], prep_status="processing")
    assert state["calls"] == [] and msg.status == "failed"
    assert msg.content == arranger_actor.NOT_READY


def test_missing_message_is_a_noop(db, monkeypatch):
    monkeypatch.setattr(arranger_actor.llm_gateway, "complete_sync",
                        lambda **k: pytest.fail("no LLM call expected"))
    arranger_actor.run_arranger(str(uuid.uuid4()))



def test_second_turn_sees_history_kept_latest_and_the_answered_question(db):
    from datetime import timedelta

    from app.arrange_lib import persist

    from .conftest import T0

    seed = seed_arrangement(db, mode="teach", request="Keep it")
    first, second, asked = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    with db.begin() as s:
        from aimusic_shared.models_arrange import Arrangement
        arr = s.get(Arrangement, seed.arrangement_id)
        s.add(ArrangeProposal(id=first, arrangement_id=arr.id, ordinal=1, source="arranger",
                              order=[{"section": "A", "offset": 0, "bars": 16}],
                              status="ready", daw_ticks=[]))
        s.add(ArrangeProposal(id=second, arrangement_id=arr.id, ordinal=2, source="user_edit",
                              order=[{"section": "B", "offset": 0, "bars": 16}],
                              status="ready", daw_ticks=[]))
        arr.kept_proposal_id = first
        s.add(ArrangeMessage(arrangement_id=arr.id, role="user", status="complete", mode="qa",
                             content="earlier ask", created_at=T0))
        s.add(ArrangeMessage(arrangement_id=arr.id, role="assistant", status="complete",
                             mode="qa", content="earlier answer", proposal_id=first,
                             created_at=T0 + timedelta(seconds=30)))
        s.add(ArrangeMessage(arrangement_id=arr.id, role="assistant", status="failed",
                             mode="qa", content="Arranging is unavailable right now.",
                             created_at=T0 + timedelta(seconds=40)))
        s.add(ArrangeMessage(id=asked, arrangement_id=arr.id, role="assistant",
                             status="complete", mode="qa", content="One thing first.",
                             question={"text": "Keep the vocal breakdown?",
                                       "answers": ["Keep it", "Cut it"]},
                             created_at=T0 + timedelta(minutes=1)))
        s.get(ArrangeMessage, seed.user_message_id).answer_to = asked

    inputs = persist.load_arranger_inputs(seed.assistant_message_id)
    t = inputs.turn
    assert t.request == "Keep it" and t.mode == "teach"
    assert t.answering == "Keep the vocal breakdown?"
    # Failed turns are left out; the pending turn's own request is not history.
    assert [h.content for h in t.history] == ["earlier ask", "earlier answer", "One thing first."]
    assert t.history[1].proposal_ordinal == 1
    assert t.kept == (1, [{"section": "A", "offset": 0, "bars": 16}])
    assert t.latest[0] == 2 and inputs.latest_proposal_id == second
