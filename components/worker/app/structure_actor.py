"""Dramatiq actor for background (deferred) structure detection.

The main ``analyze_audio_job`` runs the pipeline with ``defer_structure=True`` so
the ~60-90 s allin1 step never blocks the analysis. After it persists the
Analysis row it enqueues this actor, which runs allin1, folds the structure into
Phase 1, re-scores Phase 7, and writes the merged ``final_json`` back into the
SAME analysis row — no new Analysis row.

    detect_structure_job(structure_job_id, analysis_id)

The detection + merge + rollup re-derivation all live in
``audio_analysis.detect_structure_and_rescore`` — this actor only loads paths,
calls it, and writes the result back. Mirrors the 3-phase transaction pattern of
``rerun_phase`` (mark processing → run outside a tx → persist + complete). An
unavailable detector is NOT a failure: the helper resolves the deferred state to
"not assessed" and the job still completes. A detector that ran and could not
finish (out of memory, timeout, too long) is resolved by the helper too — the
job completes and Phase 7 carries ``failed`` + a typed ``arrangement_error_code``.

Nothing user-visible ever carries exception text: ``arrangement_error`` holds a
fixed sentence; the raw exception goes to the run log and
``analysis_jobs.error_message`` only.

Only enqueued when ``STRUCTURE_DETECTION_ENABLED`` is on (default off — see
``tasks_dramatiq.structure_detection_enabled``).
"""
from __future__ import annotations

import json
import logging
import os
import uuid
from pathlib import Path

import dramatiq

from aimusic_shared.models import (
    JOB_STATUS_COMPLETE,
    JOB_STATUS_FAILED,
    JOB_STATUS_PROCESSING,
    Analysis,
    AnalysisJob,
    SongVersion,
)

from . import object_store
from .db_sync import SessionFactory
from .tasks_dramatiq import LOCAL_ROOT, _utc_now

logger = logging.getLogger(__name__)


def _structure_time_limit_ms() -> int:
    """Dramatiq hard time limit for the actor — must exceed the allin1 subprocess
    timeout (ALLIN1_TIMEOUT, default 1800 s) plus merge/write overhead, else
    dramatiq kills a legitimately-running CPU analysis mid-flight."""
    try:
        timeout_s = int(os.getenv("ALLIN1_TIMEOUT", "") or 1800)
    except ValueError:
        timeout_s = 1800
    return (timeout_s + 300) * 1000

try:
    from audio_analysis import detect_structure_and_rescore
except ImportError:  # pragma: no cover
    logger.warning("audio_analysis not installed — detect_structure_job will raise on dispatch")
    detect_structure_and_rescore = None  # type: ignore[assignment]


@dramatiq.actor(
    actor_name="detect_structure_job",
    queue_name="analysis-paid",  # story 2.5: secondary op → W1, like rerun_phase
    max_retries=1,
    # Must exceed the allin1 subprocess timeout — demucs on a full-length CPU
    # track runs ~10-20 min (see ALLIN1_TIMEOUT). 600 s killed real songs.
    time_limit=_structure_time_limit_ms(),
)
def detect_structure_job(structure_job_id: str, analysis_id: str) -> None:
    if detect_structure_and_rescore is None:
        raise RuntimeError("audio_analysis package not installed in worker environment")

    sjid = uuid.UUID(structure_job_id)
    aid = uuid.UUID(analysis_id)
    logger.info(
        "detect_structure_job: start job=%s analysis=%s", structure_job_id, analysis_id
    )

    # ── Phase A — mark processing + capture inputs ───────────────────────────
    # A missing job/analysis means a stale or orphaned message (e.g. enqueued
    # against a DB that's since been reset). It is NOT retryable — no-op so it
    # doesn't retry-spam. This actor is auto-enqueued, so unlike the
    # user-initiated rerun_phase actor we never want it to raise on a missing row.
    with SessionFactory.begin() as s:
        job = s.get(AnalysisJob, sjid)
        if job is None:
            logger.warning(
                "detect_structure_job: structure job %s not found (stale/orphaned "
                "message) — skipping", structure_job_id,
            )
            return
        # Story 3.5 — redelivery guard (mirrors analyze_audio_job).
        if job.status == JOB_STATUS_COMPLETE:
            logger.info(
                "detect_structure_job: job=%s already complete — redelivery no-op",
                structure_job_id,
            )
            return
        analysis = s.get(Analysis, aid)
        if analysis is None:
            logger.warning(
                "detect_structure_job: analysis %s not found — marking structure "
                "job failed", analysis_id,
            )
            job.status = JOB_STATUS_FAILED
            job.error_message = "Analysis not found for structure detection."
            job.failed_at = _utc_now()
            job.current_phase = "failed"
            return
        version = s.get(SongVersion, analysis.version_id) if analysis.version_id else None

        job.status = JOB_STATUS_PROCESSING
        job.started_at = _utc_now()
        job.current_phase = "Arrangement"
        job.phase_pct = 0.0

        prior_final = analysis.final_json
        file_rel = version.file_path if version and version.file_path else None

    def _fail_terminal(message: str) -> None:
        """Not retryable (the audio is not there): fail the vehicle job AND
        settle the report's arrangement, then return without raising."""
        with SessionFactory.begin() as s:
            j = s.get(AnalysisJob, sjid)
            if j is not None:
                j.status = JOB_STATUS_FAILED
                j.error_message = message[:2000]
                j.failed_at = _utc_now()
                j.current_phase = "failed"
        mark_arrangement_failed(aid)

    if file_rel is None:
        logger.warning("detect_structure_job: no source audio for analysis=%s", analysis_id)
        _fail_terminal("Source audio missing for structure detection.")
        return

    # Same resolution as analyze_audio_job: local-first, else fetch from object
    # storage (prod audio lives in R2 — a bare LOCAL_ROOT join failed every
    # production run with ENOENT).
    fetched: list[Path] = []
    try:
        file_abs, f = object_store.resolve_local(file_rel, LOCAL_ROOT)
        if f is not None:
            fetched.append(f)
        if not Path(file_abs).exists():
            raise FileNotFoundError(file_abs)
    except Exception as exc:
        object_store.cleanup_all(fetched)
        if object_store.is_missing_object(exc):
            logger.warning(
                "detect_structure_job: source audio gone for analysis=%s (%s)",
                analysis_id, exc,
            )
            _fail_terminal("Source audio missing for structure detection.")
            return
        logger.exception("detect_structure_job: could not fetch audio job=%s", structure_job_id)
        with SessionFactory.begin() as s:
            j = s.get(AnalysisJob, sjid)
            if j is not None:
                j.status = JOB_STATUS_FAILED
                j.error_message = str(exc)[:2000]
                j.failed_at = _utc_now()
                j.current_phase = "failed"
        mark_arrangement_failed(aid)
        raise

    def _report_progress(_p: int, name: str, pct: float) -> None:
        frac = max(0.0, min(1.0, pct))
        try:
            with SessionFactory.begin() as ps:
                pj = ps.get(AnalysisJob, sjid)
                if pj is not None:
                    pj.current_phase = name
                    pj.phase_pct = frac
        except Exception:  # best-effort progress
            logger.warning("structure progress update failed", exc_info=True)

    # ── Phase B — run allin1 + merge (no DB tx held) ─────────────────────────
    try:
        merged = detect_structure_and_rescore(
            file_abs, prior_final, progress_cb=_report_progress
        )
        merged_safe = json.loads(json.dumps(merged, default=str))
    except Exception as exc:
        logger.exception("detect_structure_job: FAILED job=%s", structure_job_id)
        with SessionFactory.begin() as s:
            j = s.get(AnalysisJob, sjid)
            if j is not None:
                j.status = JOB_STATUS_FAILED
                j.error_message = str(exc)[:2000]
                j.failed_at = _utc_now()
                j.current_phase = "failed"
        mark_arrangement_failed(aid)
        raise
    finally:
        object_store.cleanup_all(fetched)

    # ── Phase C — write merged result back + flip the structure job complete ─
    report_job_id: uuid.UUID | None = None
    with SessionFactory.begin() as s:
        row = s.get(Analysis, aid)
        if row is None:
            raise RuntimeError(f"analysis {analysis_id} disappeared mid-structure-detect")
        row.final_json = merged_safe
        report_job_id = getattr(row, "job_id", None)

        j = s.get(AnalysisJob, sjid)
        if j is not None:
            j.status = JOB_STATUS_COMPLETE
            j.phase_pct = 1.0
            j.current_phase = "complete"
            j.completed_at = _utc_now()
            j.error_message = None
            j.failed_at = None

    # Story 3.3 (AC2) — refresh the durable R2 report; without this the
    # deferred structure merge leaves reports/{jobId}.json stale on every job.
    if report_job_id is not None and object_store.s3_enabled():
        try:
            object_store.put_json(f"reports/{report_job_id}.json", merged_safe)
        except Exception:  # best-effort — never fail a completed merge over it
            logger.warning("durable report refresh failed job=%s", report_job_id, exc_info=True)

    logger.info(
        "detect_structure_job: complete job=%s analysis=%s", structure_job_id, analysis_id
    )


# Fixed, user-safe sentences per code — mirrors
# audio_analysis.pipeline.STRUCTURE_FAILURE_REASONS (kept local so this module
# has no hard import on the analysis package).
_SAFE_REASONS = {
    "error": "structure detection did not finish",
    "timeout": "structure detection timed out",
}


def mark_arrangement_failed(aid: uuid.UUID, error_code: str = "error") -> None:
    """E5.1 — best-effort: mark the report's Phase 7 as failed so the
    frontend's arrangement poll terminates on an honest state instead of
    "analyzing…" forever. Only flips a still-'pending' status (idempotent,
    never clobbers a completed rerun); a successful dramatiq retry's Phase C
    overwrites final_json wholesale anyway. Never raises — it runs inside a
    failure arm and from the run-log give-up hook, and must not mask either.

    Takes a CODE, not a message: ``arrangement_error`` is stored in the report
    the browser receives, so it only ever holds a fixed sentence — never
    exception text or a filesystem path (prod once showed users
    "[Errno 2] No such file or directory: '/data/audio/…'").
    """
    if error_code not in _SAFE_REASONS:
        error_code = "error"
    try:
        with SessionFactory.begin() as s:
            row = s.get(Analysis, aid)
            fj = row.final_json if row is not None else None
            if isinstance(fj, dict):
                fj = json.loads(json.dumps(fj, default=str))
                for ph in fj.get("phases") or []:
                    if isinstance(ph, dict) and ph.get("phase") == 7:
                        data = ph.get("data")
                        if (
                            isinstance(data, dict)
                            and data.get("arrangement_status") == "pending"
                        ):
                            data["arrangement_status"] = "failed"
                            data["arrangement_error"] = _SAFE_REASONS[error_code]
                            data["arrangement_error_code"] = error_code
                            row.final_json = fj  # REASSIGN — JSONB dirty-flag rule
                        break
    except Exception:
        logger.warning("arrangement failure write-back failed", exc_info=True)
