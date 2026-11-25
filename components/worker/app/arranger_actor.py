"""Dramatiq actor: one Arranger chat turn (PRP task C2).

    run_arranger(assistant_message_id)       queue "ai" (interactive LLM lane)

The BFF wrote the user row + a PENDING assistant row (and charged the turn);
this actor fills the assistant row in. Three phases, no tx across the LLM call:

1. load (short tx) — the message must still be pending (cancel wins), the
   version's song map must be ready;
2. converse (no tx) — at most TWO gateway calls: an invalid reply, or a
   proposal that INTRODUCES a hard-rule break, earns exactly one retry with
   the reason named; a second break becomes a reply-only answer that says what
   could not be satisfied;
3. persist (new tx) — re-check pending, complete the message + create the
   proposal (status pending), then enqueue ``render_arrangement`` on "arrange".

No DSP here: ``audio_analysis.arrange`` is used only for its pure order /
cut-list / rule functions. The render runs on the arrange pool.
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass

import dramatiq
from pydantic import ValidationError

from . import obs
from .arrange_lib import context, persist
from .arrange_lib.prompt import SLUG, load_arranger_prompt
from .arrange_lib.schema import ArrangerProposal, ArrangerReply, order_dicts, parse_reply
from .llm import gateway as llm_gateway
from .llm.errors import LlmError

logger = logging.getLogger(__name__)

try:
    from audio_analysis import arrange as aa
except ImportError:  # pragma: no cover — the worker image always has it
    logger.warning("audio_analysis.arrange not installed — run_arranger will fail turns")
    aa = None  # type: ignore[assignment]

UNAVAILABLE = "Arranging is unavailable right now."
NOT_READY = "This song isn't ready to arrange yet. Try again once it has been prepared."
GARBLED = "I couldn't put a proposal together this time. Try rephrasing the request."
BROKEN = "Something went wrong while arranging. Try again."

# Rule -> what the user could relax (the "couldn't satisfy" sentence).
_RELAX = {
    "length": "the target length",
    "best_and_locked": "the best or locked sections",
    "lean_before_drop": "how many drops you want",
    "final_drop_fullest": "which drop comes last",
    "unit": "the section lengths",
}

MAX_TOKENS = 4000
TIMEOUT_S = 120


@dataclass
class _Checked:
    hard: list[dict]
    order: list[dict] | None = None
    cut_list: dict | None = None
    findings: list[dict] | None = None
    stats: dict | None = None


@dataclass
class _Outcome:
    reply: ArrangerReply | None
    checked: _Checked | None = None
    unsatisfied: list[dict] | None = None
    failed: str | None = None          # user-facing content when the turn failed
    error: str | None = None
    llm_call_id: str | None = None
    model: str | None = None


def _rule_line(f: dict) -> str:
    where = f" at section {f['section']}" if f.get("section") else ""
    return f"rule {f.get('rule')}{where}: {f.get('message')}"


def _check(song_map: dict, proposal: ArrangerProposal) -> _Checked:
    """Validate the order with the analysis package (never trust LLM bars)."""
    raw = order_dicts(proposal)
    target = proposal.target_seconds
    try:
        order = aa.normalize_order(song_map, raw)
        cut_list = aa.build_cut_list(song_map, order)
    except aa.OrderError as exc:
        return _Checked(hard=[{"rule": "unit", "kind": "hard", "section": None,
                               "message": str(exc), "numbers": {}}])
    hard = list(aa.new_breaks(song_map, order, target_seconds=target))
    if hard:
        return _Checked(hard=hard)
    if len(order) == len(raw):  # keep the Arranger's per-piece reasons
        order = [{**o, **({"reason": r["reason"]} if r.get("reason") and "reason" not in o else {})}
                 for o, r in zip(order, raw)]
    soft = [f for f in aa.check_rules(song_map, order, target_seconds=target)
            if f.get("kind") == "soft"]
    return _Checked(hard=[], order=order, cut_list=cut_list, findings=soft,
                    stats=aa.proposal_stats(song_map, cut_list))


def _converse(inputs: persist.ArrangerInputs, *, system: str, version: str,
              model: str | None) -> _Outcome:
    cached = context.song_map_context(inputs.song_map or {})
    feedback: str | None = None
    call_id: str | None = None
    used_model: str | None = None
    for attempt in (1, 2):
        result = llm_gateway.complete_sync(
            system=system, user=context.user_message(inputs.turn, retry_feedback=feedback),
            cached_context=cached, cache_system=True, purpose="arrange", prompt_slug=SLUG,
            prompt_version=version, model=model, user_id=inputs.user_id, tier=None,
            correlation_id=str(inputs.message_id), max_tokens=MAX_TOKENS, timeout_s=TIMEOUT_S,
        )
        call_id, used_model = result.llm_call_id, result.model
        try:
            reply = parse_reply(result.text)
        except (ValueError, ValidationError) as exc:
            detail = str(exc).splitlines()[0][:300] if str(exc) else type(exc).__name__
            if attempt == 1:
                feedback = f"The reply was not valid against the JSON contract: {detail}"
                logger.info("run_arranger %s: retrying — invalid reply: %s", inputs.message_id, detail)
                continue
            return _Outcome(reply=None, failed=GARBLED, error=f"invalid reply twice: {detail}",
                            llm_call_id=call_id, model=used_model)
        if reply.proposal is None:
            return _Outcome(reply=reply, llm_call_id=call_id, model=used_model)
        checked = _check(inputs.song_map or {}, reply.proposal)
        if not checked.hard:
            return _Outcome(reply=reply, checked=checked, llm_call_id=call_id, model=used_model)
        if attempt == 1:
            feedback = ("The proposal broke these rules:\n"
                        + "\n".join(f"- {_rule_line(f)}" for f in checked.hard))
            # The run log is the only record of WHY a turn took two calls.
            logger.info("run_arranger %s: retrying — %s", inputs.message_id,
                        "; ".join(_rule_line(f) for f in checked.hard)[:500])
            continue
        return _Outcome(reply=reply, unsatisfied=checked.hard, llm_call_id=call_id,
                        model=used_model)
    raise AssertionError("unreachable")  # pragma: no cover


def _unsatisfied_text(reply: str, breaks: list[dict]) -> str:
    msgs = "; ".join(str(f.get("message") or f.get("rule")) for f in breaks)
    relax = next((_RELAX[f["rule"]] for f in breaks if f.get("rule") in _RELAX),
                 "the constraint")
    return f"{reply.rstrip()} I couldn't satisfy: {msgs}. Try rephrasing or relaxing {relax}."


def _persist(inputs: persist.ArrangerInputs, out: _Outcome, version: str) -> None:
    mid = inputs.message_id
    if out.failed is not None:
        persist.mark_message_failed(mid, out.failed, error=out.error, llm_call_id=out.llm_call_id)
        return
    reply = out.reply
    assert reply is not None
    new: persist.NewProposal | None = None
    content = reply.reply
    if out.unsatisfied:
        content = _unsatisfied_text(reply.reply, out.unsatisfied)
    elif out.checked is not None and reply.proposal is not None:
        p, c = reply.proposal, out.checked
        new = persist.NewProposal(
            request=inputs.turn.request, summary=p.summary, order=c.order or [],
            cut_list=c.cut_list or {}, reasons=[ch.model_dump() for ch in p.changes],
            findings=c.findings or [], stats=c.stats or {},
            target_seconds=round(p.target_seconds) if p.target_seconds else None,
            prompt_version=version, model=out.model, parent_id=inputs.latest_proposal_id,
        )
    question = reply.question.model_dump() if reply.question is not None else None
    written, proposal_id = persist.complete_message(
        mid, content=content, question=question, llm_call_id=out.llm_call_id, proposal=new)
    if not written:
        logger.info("run_arranger: message %s no longer pending — result discarded", mid)
        return
    if proposal_id is not None:
        _enqueue_render(proposal_id)


def _enqueue_render(proposal_id: uuid.UUID) -> None:
    from .arrange_actor import render_arrangement  # noqa: PLC0415 — keeps DSP imports lazy
    try:
        render_arrangement.send(str(proposal_id))
    except Exception:
        logger.warning("run_arranger: render enqueue failed for %s", proposal_id, exc_info=True)
        persist.mark_proposal_failed(proposal_id, "Couldn't start the render. Try again.")


@dramatiq.actor(
    actor_name="run_arranger",
    queue_name="ai",  # interactive LLM lane; the DSP render is a separate actor on "arrange"
    max_retries=0,    # the BFF charged this turn; a blind retry would double-call the LLM
    # A turn can make TWO gateway calls (schema/rule retry), each up to
    # TIMEOUT_S, plus DB work — 180 s cut the retry path short. In dev the
    # Claude-CLI transport also serializes every call behind one process lock,
    # so a turn sent while report specialists run waits for them first
    # (seen live 2026-11-24: timed out queued behind four specialists).
    time_limit=(2 * TIMEOUT_S + 180) * 1000,
)
def run_arranger(assistant_message_id: str) -> None:
    mid = uuid.UUID(assistant_message_id)
    obs.set_correlation(assistant_message_id)

    inputs = persist.load_arranger_inputs(mid)
    if inputs is None:
        logger.info("run_arranger: %s not pending (cancelled/duplicate) — skipping", mid)
        return
    if not inputs.prep_ready:
        persist.mark_message_failed(mid, NOT_READY, error="prep not ready")
        return
    if aa is None:
        persist.mark_message_failed(mid, UNAVAILABLE, error="audio_analysis.arrange missing")
        return
    try:
        version, system, model = load_arranger_prompt()
        out = _converse(inputs, system=system, version=version, model=model)
    except LlmError as exc:  # budget / circuit breaker / provider failure
        logger.warning("run_arranger: LLM unavailable for %s: %s", mid, exc)
        persist.mark_message_failed(mid, UNAVAILABLE, error=f"{type(exc).__name__}: {exc}"[:2000],
                                    llm_call_id=getattr(exc, "llm_call_id", None))
        return
    except Exception as exc:
        logger.exception("run_arranger: failed for %s", mid)
        persist.mark_message_failed(mid, BROKEN, error=f"{type(exc).__name__}: {exc}"[:2000])
        return
    _persist(inputs, out, version)
