"""Dramatiq actor: run Triage on one analysis and persist the routing plan.

Wire format (1 string arg, matches the BFF's DramatiqJobQueue envelope):

    run_triage(analysis_id: str)

Lifecycle:

  A. Load Analysis. Bail if ``routing_plan`` is already set (idempotent).
  B. Flatten ``final_json`` for prompt compatibility.
  C. Load the Triage prompt.
  D. Call claude CLI synchronously.
  E. Parse + validate against ``SpecialistRoutingPlan`` schema.
  F. UPDATE ``analyses.routing_plan = <plan>`` WHERE column IS NULL.

The Triage prompt produces:
    {
      "specialists_to_run": [{"name": "<slug>", "priority": <int>, "focus": "..."}],
      "skip": ["<slug>", ...],
      "rationale": "...",
      "estimated_total_tokens": <int>
    }

Terminal failures (budget, LLM error, invalid plan) write the degradation
notice + rule-engine findings; ``routing_plan`` stays NULL but the BFF's
DegradationNotice guard stops re-enqueuing (E5.3 — previously every
ListVerdicts call dispatched another LLM attempt, unbounded spend). Only the
transient Phase A/C failures (DB blip, prompt missing) still bare-return so
the next ListVerdicts can retry.
"""
from __future__ import annotations

import logging
import uuid

import dramatiq
from sqlalchemy import select

from aimusic_shared.models import Analysis
from aimusic_shared.models import Verdict as VerdictRow
from aimusic_shared.verdicts.models import SpecialistRoutingPlan

from . import auto_notes, obs
from .db_sync import SessionFactory
from .llm import gateway
from .llm.gateway import LlmBudgetExceeded, LlmError
from .llm.job_tier import tier_for_analysis
from .llm.settings import llm_actor_time_limit_ms
from .verdict_lib.degraded import (
    run_rule_engine_for_analysis,
    write_degradation_notice,
)
from .verdict_lib.flatten_analysis import flatten
from .verdict_lib.input_grounding import build_analysis_context, build_triage_task
from .verdict_lib.json_extraction import extract_json_object
from .verdict_lib.prompt_loader import load_triage, load_triage_model

logger = logging.getLogger(__name__)


@dramatiq.actor(
    actor_name="run_triage",
    queue_name="ai",  # interactive LLM lane — never behind batch DSP (see dramatiq_app)
    max_retries=1,
    # Covers the gateway's own retry budget — see llm_actor_time_limit_ms.
    time_limit=llm_actor_time_limit_ms(),
)
def run_triage(analysis_id: str) -> None:
    """See module docstring."""
    aid = uuid.UUID(analysis_id)
    obs.set_correlation(analysis_id)
    logger.info("run_triage start analysis=%s", analysis_id)

    # ── A: load + idempotency check ────────────────────────────────────────
    try:
        with SessionFactory.begin() as s:
            analysis = s.get(Analysis, aid)
            if analysis is None:
                logger.warning("run_triage: analysis %s not found", analysis_id)
                return
            if analysis.routing_plan is not None:
                logger.info("run_triage: %s already has routing_plan, skipping",
                            analysis_id)
                return
            if analysis.degradation_notice is not None:
                # Story 1.4: a prior call already stamped the degradation
                # notice (and rule-engine verdicts). A dramatiq retry or BFF
                # race could re-dispatch this actor; skipping here avoids
                # burning another LLM call only to re-trip the same exception
                # OR worse, succeeding (after recovery) and leaving the
                # analysis with both a routing_plan AND a degradation banner.
                logger.info(
                    "run_triage: %s already has degradation_notice, skipping",
                    analysis_id,
                )
                return
            raw_final = analysis.final_json
            caller_id = analysis.user_id  # for the metering row
            tier = tier_for_analysis(s, analysis)  # real billing lane (None → default)
            # cross-lane trace stitch (getattr: test stubs omit the column)
            obs.set_tag("job_id", getattr(analysis, "job_id", None))
            # Phase C2 (tasks_dramatiq.py) runs the rule engine unconditionally
            # before Triage fires — surface its findings so Triage stops
            # reasoning half-blind. The `specialist` condition mirrors
            # validator._is_deterministic() (a bare `source == "rule_engine"`
            # filter alone would wrongly sweep in a mis-tagged specialist row —
            # see _hydrate()'s source-mislabeling gotcha).
            rule_rows = list(
                s.execute(
                    select(VerdictRow)
                    .where(VerdictRow.analysis_id == aid)
                    .where(VerdictRow.source == "rule_engine")
                    .where(
                        (VerdictRow.specialist == "rule_engine")
                        | (VerdictRow.specialist.startswith("rule_engine."))
                    )
                    .order_by(VerdictRow.priority_score.desc())
                ).scalars().all()
            )
    except Exception:
        logger.exception("run_triage Phase A failed for %s", analysis_id)
        return

    flattened = flatten(raw_final if isinstance(raw_final, dict) else {})
    # Same stamp as verdict_actor so the cached analysis context is
    # byte-identical between triage and every specialist (prompt caching).
    flattened["track_id"] = str(aid)  # == str(analysis.id), as verdict_actor stamps

    # ── C: load prompt ─────────────────────────────────────────────────────
    try:
        triage_version, prompt_body = load_triage()
    except (KeyError, FileNotFoundError):
        logger.exception("run_triage: triage prompt missing")
        return

    # ── D: LLM call (via the metered gateway) ──────────────────────────────
    try:
        result = gateway.complete_sync(
            system=prompt_body,
            user=build_triage_task(rule_rows),
            # Shared across triage + every specialist on this analysis: the
            # first call writes the cache, the rest read it at 0.1x.
            cached_context=build_analysis_context(flattened),
            purpose="triage",
            prompt_slug="triage",
            prompt_version=triage_version,
            model=load_triage_model(),  # None → gateway default
            user_id=caller_id,
            tier=tier,
            correlation_id=analysis_id,
            timeout_s=120,
        )
    except LlmBudgetExceeded as exc:
        # Story 1.4 / FR16: budget exhausted OR provider outage tripped the
        # circuit breaker. Persist the machine-readable notice + rule-engine
        # verdicts so the user gets actionable findings + a clear banner
        # instead of a silent empty report.
        logger.info(
            "run_triage: degradation triggered for %s (reason=%s)",
            analysis_id, exc.reason,
        )
        write_degradation_notice(aid, reason=exc.reason, detail=exc.detail)
        _note_degraded(aid, len(rule_rows))
        return
    except LlmError as exc:
        # E5.3: a bare return here left routing_plan AND degradation_notice
        # NULL, so every ListVerdicts re-enqueued another LLM call — unbounded
        # spend. Terminal LLM failure now degrades exactly like budget
        # exhaustion: notice + rule-engine findings, and the BFF's
        # DegradationNotice guard stops all future enqueues.
        logger.info("run_triage: LLM call failed for %s: %s", analysis_id, exc)
        write_degradation_notice(aid, reason="triage_failed", detail=str(exc)[:500])
        _note_degraded(aid, len(rule_rows))
        return

    # ── E: parse + validate ────────────────────────────────────────────────
    try:
        obj = extract_json_object(result.text)
        plan = SpecialistRoutingPlan(**obj)
    except Exception as exc:  # noqa: BLE001 — any parse/validation failure → skip
        # E5.3: same terminal-degradation treatment as the LlmError branch.
        logger.info("run_triage: invalid plan for %s: %s", analysis_id, exc)
        write_degradation_notice(aid, reason="triage_failed", detail=str(exc)[:500])
        _note_degraded(aid, len(rule_rows))
        return

    # ── F: persist (idempotent — only write if still NULL) ─────────────────
    plan_json = plan.model_dump(mode="json")
    try:
        with SessionFactory.begin() as s:
            row = s.get(Analysis, aid)
            if row is None or row.routing_plan is not None:
                return
            row.routing_plan = plan_json
    except Exception:
        logger.exception("run_triage: persist failed for %s", analysis_id)
        return

    # Only the call that persisted the plan reaches here (idempotent above),
    # so the "analysis complete" note is written once.
    auto_notes.write_note(aid, auto_notes.analysis_note_text(
        len(rule_rows),
        auto_notes.recommended_slugs(plan.specialists_to_run),
    ))

    logger.info(
        "run_triage done analysis=%s specialists=%d skip=%d",
        analysis_id, len(plan.specialists_to_run), len(plan.skip),
    )


def _note_degraded(aid: uuid.UUID, prior_rule_rows: int) -> None:
    """Degraded Triage: rule-engine findings (idempotent — usually already
    written by Phase C2) + the "analysis complete" note without a plan."""
    written = run_rule_engine_for_analysis(aid)
    auto_notes.write_note(aid, auto_notes.analysis_note_text(prior_rule_rows or written, None))
