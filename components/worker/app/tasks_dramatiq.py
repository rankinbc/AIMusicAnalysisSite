"""Dramatiq actors for the analysis pipeline.

Replaces the legacy Celery ``run_analysis_pipeline`` task. The wire-format
contract with the BFF lives in ``components/bff/src/Spectr.Bff/Services/IJobQueue.cs``
(``DramatiqJobQueue``): the message envelope must match dramatiq's RedisBroker
format and the actor name must be ``analyze_audio_job`` (declares queue
``analysis-free``; the BFF tier-routes the actual enqueue — story 2.5).

Job lifecycle:

    pending  →  processing  →  complete|failed

The pipeline call is wrapped between two short DB transactions so the
long-running CPU work doesn't hold a Postgres connection.
"""
from __future__ import annotations

import json
import logging
import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

from . import obs

import dramatiq

from aimusic_shared.models import (
    JOB_STATUS_COMPLETE,
    JOB_STATUS_FAILED,
    JOB_STATUS_PENDING,
    JOB_STATUS_PROCESSING,
    Analysis,
    AnalysisJob,
    ReferenceTrack,
    Song,
    SongVersion,
)

from .db_sync import SessionFactory
from .genre_hint import phase2_genre
from .live_partial import make_phase_recorder, merge_running

logger = logging.getLogger(__name__)

# Local file storage root. The BFF stores upload keys like "audio/upload/{jobId}/source.wav";
# this joins them with LOCAL_ROOT to get the absolute path.
def _default_local_root() -> str:
    """Storage root to use when ``STORAGE_LOCAL_ROOT`` is unset.

    Inside the Linux container the data volume is mounted at ``/data``. For
    local dev — notably Windows, where ``/data`` resolves to ``C:\\data`` and
    misses the file the BFF wrote under the repo's ``data/`` dir — fall back to
    the repo-root ``data/`` dir, mirroring the BFF's ``../../../../data``
    auto-resolution.
    """
    if os.name == "nt":
        # components/worker/app/tasks_dramatiq.py → repo root is 3 levels up from app/.
        return str(Path(__file__).resolve().parents[3] / "data")
    return "/data"


def _resolve_local_root() -> str:
    return os.environ.get("STORAGE_LOCAL_ROOT") or _default_local_root()


LOCAL_ROOT = _resolve_local_root()

# Per-job JSON artifact directory. Optional — primary storage is `analyses.final_json` in Postgres.
# Derived from LOCAL_ROOT so it follows the same repo-vs-container resolution.
RESULTS_DIR = Path(
    os.environ.get("RESULTS_DIR") or str(Path(LOCAL_ROOT) / "output" / "analysis_results")
)


def storage_boot_summary(local_root: str, results_dir: str) -> tuple[str, str | None]:
    """Boot-line fragment + optional warning for the resolved storage root.

    Story 12.3 (AC3): the resolved root was previously invisible, which made a
    compose-only ``STORAGE_LOCAL_ROOT=/data`` leaking into a native run
    undiagnosable. Returns ``(info_fragment, warning_or_None)`` — the warning
    fires when the root directory does not exist. Kept a pure function so
    dramatiq_app's log content is testable without importing the broker, and
    it must never raise (12-2 rule: never crash for a log line).
    """
    fragment = f"storage_root={local_root} results_dir={results_dir}"
    try:
        root_exists = Path(local_root).is_dir()
    except (OSError, ValueError):
        root_exists = False
    warning = None
    if not root_exists:
        warning = (
            f"storage root {local_root} does not exist — uploads will fail file "
            "resolution (compose-only STORAGE_LOCAL_ROOT on a native run?)"
        )
    return fragment, warning

try:
    from audio_analysis import (
        ANALYSIS_SCHEMA_VERSION,
        mark_structure_unavailable,
        run_pipeline,
    )
except ImportError:
    logger.warning("audio_analysis not installed — actor will raise on dispatch")
    run_pipeline = None  # type: ignore[assignment]
    mark_structure_unavailable = None  # type: ignore[assignment]
    ANALYSIS_SCHEMA_VERSION = None  # type: ignore[assignment]


def _arrangement_pending(result: object) -> bool:
    """True when the pipeline result carries a deferred (pending) Phase 7."""
    if not isinstance(result, dict):
        return False
    for ph in result.get("phases") or []:
        if isinstance(ph, dict) and ph.get("phase") == 7:
            data = ph.get("data")
            return isinstance(data, dict) and data.get("arrangement_status") == "pending"
    return False


def structure_detection_enabled() -> bool:
    """``STRUCTURE_DETECTION_ENABLED`` — whether the background allin1
    structure job runs after an analysis. **Default off.**

    Off is the honest default: production cannot launch the detector at all
    (no Docker in the worker image), and on a CPU dev box it takes minutes per
    track. When off, the analysis settles its arrangement as "unavailable" in
    the same write as the report — no background job, no spinner, no failed
    job row. Read per call so a test (or a restart with a new .env) decides.
    See PRPs/archive/*structure-detection-background-ux.md.
    """
    return os.getenv("STRUCTURE_DETECTION_ENABLED", "").strip().lower() in {
        "1", "true", "yes", "on",
    }

# Result-image renderer (spectrogram + waveform). Module-level seam so tests can
# patch it. Optional: a missing import just means no images are produced.
try:
    from audio_analysis.viz import render_analysis_images
except ImportError:
    render_analysis_images = None  # type: ignore[assignment]

# Deterministic Problem engine, run on every completed analysis (healthy path).
# Module-level binding so it's a patchable seam in tests.
from .verdict_lib.degraded import run_rule_engine_for_analysis  # noqa: E402

# v3 closeout — version stamps written onto every persisted `analyses` row so
# tooling can recompute historical rows against the exact code that made them.
from .verdict_lib.prompt_loader import expected_prompt_version_set  # noqa: E402
from .verdict_lib.rule_engine import RULE_ENGINE_VERSION  # noqa: E402
from .verdict_lib.validator import VALIDATOR_VERSION  # noqa: E402
from .trace import trace_runs_enabled  # noqa: E402

# Story 3.1 — S3/MinIO fetch shim for presigned-uploaded sources (module import
# so tests can patch app.tasks_dramatiq.object_store.*).
from . import object_store  # noqa: E402
from . import source_validation  # noqa: E402


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dramatiq.actor(
    actor_name="analyze_audio_job",
    # Story 2.5: MUST be "analysis-free" — this is the SOLE declarer of that queue.
    # A Dramatiq consumer only attaches to a DECLARED queue; if this declared
    # "analysis-paid" instead, W2's {analysis-free, maintenance} whitelist would
    # match nothing and every free job would be orphaned. The BFF tier-routes the
    # actual enqueue queue (analysis-paid for pro/credits); the actor is consumed
    # from BOTH lanes regardless, since dispatch is by actor_name. Do NOT "fix"
    # this to analysis-paid.
    queue_name="analysis-free",
    max_retries=2,
    time_limit=3_600_000,  # 60 minutes
)
def analyze_audio_job(job_id: str) -> None:
    """Run the 7-phase audio analysis pipeline for ``job_id``.

    Phase A: mark job PROCESSING, capture file path + song metadata.
    Phase B: run pipeline (long-running, no DB transaction held).
    Phase C: persist Analysis row + flip job to COMPLETE.

    On exception in Phase B we rollback, mark FAILED with the error message,
    and re-raise so dramatiq can apply its retry policy.
    """
    if run_pipeline is None:
        raise RuntimeError("audio_analysis package not installed in worker environment")

    jid = uuid.UUID(job_id)
    obs.set_correlation(job_id)  # NFR30: the job id IS the correlation id
    _job_started_at = time.monotonic()
    logger.info("analyze_audio_job: start job=%s", job_id)

    # ── Phase A — mark processing + capture paths ────────────────────────────
    with SessionFactory.begin() as s:
        job = s.get(AnalysisJob, jid)
        if job is None:
            raise ValueError(f"job {job_id} not found")
        # Story 3.5 — redelivery guard: a duplicate/redelivered message must
        # be a clean no-op for jobs the user already saw reach a terminal
        # state. COMPLETE: re-running would regress status and hit the unique
        # analyses.job_id index in an IntegrityError retry-loop. FAILED with
        # worker_unavailable: the reaper already told the user to re-run —
        # silently resurrecting it here could double-run against that manual
        # retry. Other failed codes (invalid_file, pipeline errors) stay
        # no-op-free: dramatiq's own max_retries redelivery is the mechanism
        # that legitimately re-enters those. (A mid-run crash redelivery is
        # still `processing` and correctly re-runs.)
        if job.status == JOB_STATUS_COMPLETE or (
            job.status == JOB_STATUS_FAILED and job.error_code == "worker_unavailable"
        ):
            logger.info(
                "analyze_audio_job: job=%s terminal (%s/%s) — redelivery no-op",
                job_id, job.status, job.error_code,
            )
            return
        # Story 6.3 — song-less anonymous jobs: version_id is null and the
        # audio key lives on the job itself (audio/anon/{deviceId}/{jobId}/…).
        # No song/version/reference/als/stems context on that path.
        if job.version_id is None:
            if not job.file_path:
                raise ValueError(f"job {job_id} has neither version_id nor file_path")
            version = None
            song = None
        else:
            version = s.get(SongVersion, job.version_id)
            if version is None:
                raise ValueError(f"version {job.version_id} not found")
            song = s.get(Song, version.song_id)

        job.status = JOB_STATUS_PROCESSING
        job.started_at = _utc_now()
        job.current_phase = "starting"
        job.phase_pct = 0.0
        # A redelivered (crashed mid-run) job starts its live results over.
        job.partial_json = None

        file_rel = version.file_path if version is not None else job.file_path
        user_id = job.user_id
        # Ownership for the analyses insert is re-read from the job in Phase C
        # (not captured here) so a mid-pipeline register-claim is reflected —
        # see the Phase C comment. `user_id` here only feeds the version-gated
        # structure-detection guard, which anon (version-less) jobs skip.
        tier = job.tier  # billing tier stamped by the BFF at dispatch (story 2.4)
        version_id = version.id if version is not None else None
        song_id = version.song_id if version is not None else None
        song_name = song.name if song is not None else None
        # The upload form's genre hint ("Trance") overrides phase 2's BPM guess — a half-time
        # tempo read (69 BPM for a 138 trance track) otherwise lands every trance upload in
        # "other". Hints outside phase 2's vocabulary stay None so auto-detection still runs.
        genre_hint = phase2_genre(song.genre_hint) if song is not None else None

        # Reference resolution: a saved library reference (job.reference_id) takes
        # precedence over the one-off reference uploaded with the version
        # (version.reference_path). A missing/deleted reference falls back to the
        # version's one-off path — never crash the job over it. The used_count
        # bump is deferred to Phase C (on success) so a failed pipeline — or a
        # dramatiq retry — doesn't permanently inflate the counter.
        reference_path = version.reference_path if version is not None else None
        bump_reference_id: uuid.UUID | None = None
        if job.reference_id is not None and version is not None:
            ref = s.get(ReferenceTrack, job.reference_id)
            if ref is not None and ref.file_path:
                reference_path = ref.file_path
                bump_reference_id = ref.id

        als_file_path = version.als_file_path if version is not None else None
        stem_paths = version.stem_paths if version is not None else None
        stem_mode = (version.stem_analysis_mode or "grouped") if version is not None else "grouped"

    # ── Phase B — run pipeline outside any long-held DB transaction ──────────
    # Live per-phase progress: the pipeline calls progress_cb(phase, name, pct)
    # at each phase boundary (and intra-phase for stems). We translate that into
    # an OVERALL 0..1 fraction + the phase name, persisted via short standalone
    # transactions (Phase B holds no transaction — the 3-phase pattern keeps
    # slow work tx-free). The BFF SSE/poll surfaces current_phase + phase_pct.
    total_phases = 8 if als_file_path else 7

    def _report_progress(phase: int, name: str, pct: float) -> None:
        frac = max(0.0, min(1.0, pct))
        overall = max(0.0, min(1.0, (phase - 1 + frac) / total_phases))
        try:
            with SessionFactory.begin() as ps:
                pj = ps.get(AnalysisJob, jid)
                if pj is not None:
                    pj.current_phase = name
                    pj.phase_pct = overall
                    if pct <= 0.0:
                        # Live page: the running step's clock starts here.
                        pj.partial_json = merge_running(pj.partial_json, phase, name, _utc_now())
        except Exception:  # progress is best-effort — never fail the job over it
            logger.warning("progress update failed (phase=%s)", phase, exc_info=True)

    # Decided once, used three times (live slice / settle in Phase B / enqueue in Phase D) so the
    # two can never disagree. Anon (device-owned) jobs never get the follow-up
    # (story 4.5: its progress-vehicle job is user-owned by shape).
    will_detect_structure = (
        structure_detection_enabled()
        and version_id is not None
        and user_id is not None
    )
    # Live page: each phase's result slice + duration (and phase 1's early
    # LUFS / peak / tempo / key) merged into analysis_jobs.partial_json as it
    # lands. Same best-effort short-tx pattern as _report_progress.
    _record_phase = make_phase_recorder(
        SessionFactory.begin, AnalysisJob, jid, logger,
        structure_will_run=will_detect_structure,
    )

    # Story 3.1/3.2: presigned uploads land in object storage, not the local
    # root. resolve_local is local-first (legacy disk deployments untouched)
    # and fetches from S3 only when the path is absent locally. Story 3.2
    # extends the fetch to ATTACHMENTS (reference/.als/stems) and validates
    # the source at this trust boundary before any pipeline work (AR19).
    fetched: list[Path] = []
    try:
        file_abs, f = object_store.resolve_local(file_rel, LOCAL_ROOT)
        if f is not None:
            fetched.append(f)

        # AR19 — magic-byte + duration validation BEFORE fetching attachments
        # or starting the pipeline. InvalidFileError is handled in its own
        # except arm below (typed fail, no retry, AR16 reversal trigger).
        # G4 fix1 — the guest-vs-real-user decision (+ its flag/lane-lookup
        # fail-open behaviour) is now ONE tested function: a flag/lookup
        # hiccup can only ever narrow a guest's ceiling, never touch a real
        # user's. See source_validation.guest_max_seconds_for's docstring.
        guest_max_seconds = source_validation.guest_max_seconds_for(user_id)
        source_validation.validate_source(file_abs, max_seconds=guest_max_seconds)

        reference_abs: str | None = None
        if reference_path:
            # I6 — same length probe as the mix (guest_max_seconds resolved
            # above), before phase 5 decodes the whole reference. Unlike the
            # mix, a refused reference doesn't fail the job: it's dropped —
            # same as if the version never had one — so the analysis simply
            # runs without a reference comparison. bump_reference_id is
            # cleared too so Phase C never bumps used_count for a reference
            # this analysis didn't actually use.
            # A reference whose file/object is GONE is dropped the same way
            # (2026-12-02: a library row outlived its audio and the job burned
            # 3 retries on FileNotFoundError, then failed). Other I/O errors
            # still raise — they may be transient and deserve the retry.
            try:
                reference_abs, f = object_store.resolve_local(reference_path, LOCAL_ROOT)
                if f is not None:
                    fetched.append(f)
                source_validation.validate_source(reference_abs, max_seconds=guest_max_seconds)
            except source_validation.InvalidFileError as exc:
                logger.warning(
                    "analyze_audio_job: dropping reference job=%s (%s) — "
                    "continuing without a reference comparison", job_id, exc,
                )
                reference_abs = None
                bump_reference_id = None
            except Exception as exc:
                if not object_store.is_missing_object(exc):
                    raise
                logger.warning(
                    "analyze_audio_job: dropping reference job=%s — file missing (%s); "
                    "continuing without a reference comparison", job_id, reference_path,
                )
                reference_abs = None
                bump_reference_id = None
        als_abs: str | None = None
        if als_file_path:
            als_abs, f = object_store.resolve_local(als_file_path, LOCAL_ROOT)
            if f is not None:
                fetched.append(f)
        # stem_paths is {role: [key,...]} (or legacy {role: "key"}). Resolve
        # every entry — this also fixes the pre-3.2 inconsistency where stems
        # were passed RAW (CWD-relative) while classify joined LOCAL_ROOT.
        # Resolution runs on a thread pool: the S3 branch of resolve_local is
        # a network download per key (up to 100 — previously strictly serial),
        # while local-disk resolution is a path join and unaffected. IO-bound
        # threads only — no numeric work here, so the OMP=1 pins stay valid.
        # A failed resolve raises out of as_completed and fails the whole job,
        # same as the old serial loop. Temp files are appended to `fetched`
        # inside the pool thread (before the future resolves) so even fetches
        # that finish after a sibling failure are cleaned up by the finally.
        resolved_stems: dict | None = None
        if stem_paths:
            def _resolve_stem(key: str) -> str:
                local, f = object_store.resolve_local(key, LOCAL_ROOT)
                if f is not None:
                    fetched.append(f)  # list.append is atomic under the GIL
                return local

            flat: list[tuple[object, int, str]] = []
            for role, entry in stem_paths.items():
                keys = entry if isinstance(entry, list) else [entry]
                flat.extend((role, i, str(k)) for i, k in enumerate(keys))

            resolved_by_slot: dict[tuple[object, int], str] = {}
            with ThreadPoolExecutor(max_workers=8) as pool:
                futures = {
                    pool.submit(_resolve_stem, key): (role, i)
                    for role, i, key in flat
                }
                for fut in as_completed(futures):
                    resolved_by_slot[futures[fut]] = fut.result()

            # I6 — probe every resolved stem's duration BEFORE phase 4 can
            # decode any of them (grouped mode sums a role's stems into one
            # bus; per_stem mode decodes each individually — either way a
            # full sf.read). Same guest_max_seconds cap the mix uses above.
            # A stem that fails the probe is dropped — never decoded —
            # rather than failing the whole job: phase4_stems already
            # tolerates a partial/absent stem set on its own (grouped mode
            # just sums whatever survives per role; an empty role is
            # skipped below, and no stems at all is the same as the user
            # never having uploaded any), so one bad stem can't crash the
            # rest of the analysis.
            for slot in list(resolved_by_slot):
                local = resolved_by_slot[slot]
                try:
                    source_validation.validate_source(local, max_seconds=guest_max_seconds)
                except source_validation.InvalidFileError as exc:
                    role, i = slot
                    logger.warning(
                        "analyze_audio_job: dropping stem role=%s idx=%d job=%s (%s)",
                        role, i, job_id, exc,
                    )
                    del resolved_by_slot[slot]

            resolved_stems = {}
            for role, entry in stem_paths.items():
                keys = entry if isinstance(entry, list) else [entry]
                out = [
                    resolved_by_slot[(role, i)] for i in range(len(keys))
                    if (role, i) in resolved_by_slot
                ]
                if out:
                    resolved_stems[role] = out if isinstance(entry, list) else out[0]
            if not resolved_stems:
                resolved_stems = None

        logger.info("analyze_audio_job: pipeline begin job=%s file=%s", job_id, file_abs)
        pipeline_result = run_pipeline(
            file_path=file_abs,
            reference_path=reference_abs,
            als_file_path=als_abs,
            stem_paths=resolved_stems,
            stem_mode=stem_mode,
            genre_hint=genre_hint,
            # Structure detection (~60-90 s allin1) is deferred off the critical
            # path; a background `detect_structure_job` fills Phase 7 in after.
            defer_structure=True,
            progress_cb=_report_progress,
            phase_done_cb=_record_phase,
        )
        # No background structure job is coming (switched off, or an anon /
        # version-less job — see Phase D): settle the deferred arrangement as
        # "unavailable" NOW, so the report never carries a `pending` Phase 7
        # that nothing will resolve (the page would poll it for ~44 min).
        if (
            not will_detect_structure
            and mark_structure_unavailable is not None
            and _arrangement_pending(pipeline_result)
        ):
            try:
                pipeline_result = mark_structure_unavailable(pipeline_result)
            except Exception:  # never fail a finished analysis over this
                logger.warning(
                    "could not settle arrangement as unavailable job=%s",
                    job_id, exc_info=True,
                )
        # The pipeline returns a TypedDict that may contain nested TypedDicts —
        # coerce to plain JSON-safe dict so SA's JSONB serializer doesn't
        # re-wrap a string in quotes.
        result_dict = json.loads(json.dumps(pipeline_result, default=str))
        logger.info("analyze_audio_job: pipeline complete job=%s", job_id)
        # Result images (spectrogram + waveform) — rendered outside any DB tx
        # (CPU work). Best-effort: a failure leaves both paths None and the
        # analysis still completes.
        spectrogram_path, waveform_path = _render_and_store_images(job_id, file_abs)
    except source_validation.InvalidFileError as exc:
        # AR19/AR16 — a spoofed/broken upload is PERMANENT: fail fast with the
        # typed code the BFF's reversal hook watches (GET /api/jobs/{id} sees
        # error_code='invalid_file' and refunds the credit spend). No re-raise:
        # dramatiq retries would just re-download and re-fail the same bytes.
        logger.warning("analyze_audio_job: invalid file job=%s (%s)", job_id, exc)
        with SessionFactory.begin() as s:
            failed = s.get(AnalysisJob, jid)
            if failed is not None:
                failed.status = JOB_STATUS_FAILED
                failed.error_code = "invalid_file"
                failed.error_message = str(exc)[:2000]
                failed.failed_at = _utc_now()
                failed.current_phase = "failed"
        obs.JOB_DURATION.labels(tier=tier or "free", status="failed").observe(
            time.monotonic() - _job_started_at)
        return
    except Exception as exc:
        logger.exception("analyze_audio_job: FAILED job=%s", job_id)
        with SessionFactory.begin() as s:
            failed = s.get(AnalysisJob, jid)
            if failed is not None:
                failed.status = JOB_STATUS_FAILED
                failed.error_message = str(exc)[:2000]
                failed.failed_at = _utc_now()
                failed.current_phase = "failed"
        obs.JOB_DURATION.labels(tier=tier or "free", status="failed").observe(
            time.monotonic() - _job_started_at)
        raise
    finally:
        object_store.cleanup_all(fetched)

    # ── Phase C — persist Analysis row + flip job to COMPLETE ───────────────
    analysis_id = uuid.uuid4()
    obs.set_tag("analysis_id", analysis_id)  # cross-lane trace stitch

    # v3 closeout: prompt-set stamp is gathered from DISK (verdicts don't exist
    # yet at insert time) and is strictly best-effort — a prompt-dir hiccup
    # must never fail the persist.
    try:
        prompt_set_version = expected_prompt_version_set()
    except Exception:
        logger.warning("expected_prompt_version_set failed — stamping None", exc_info=True)
        prompt_set_version = None

    with SessionFactory.begin() as s:
        done = s.get(AnalysisJob, jid)
        if done is None:
            # Shouldn't happen — job row was here in Phase A.
            raise RuntimeError(f"job {job_id} disappeared between phases")

        # Story 6.3 review (CRITICAL): re-read ownership from the CURRENT job
        # row, not the Phase-A capture. A user who registers WHILE an anon job
        # is mid-pipeline gets the job re-parented (device_id → user_id) by the
        # 4.5 claim tx; if we insert the Analysis with the stale device_id it
        # lands on a now-claimed device → results 404 forever AND is never
        # purged (purge requires claimed_at IS NULL). Trusting done.* keeps the
        # Analysis owner in lockstep with the (possibly just-claimed) job.
        owner_user_id = done.user_id
        owner_device_id = done.device_id if done.user_id is None else None

        s.add(Analysis(
            id=analysis_id,
            job_id=jid,
            user_id=owner_user_id,
            # AR24 exactly-one: anon jobs propagate device ownership.
            device_id=owner_device_id,
            version_id=version_id,
            song_id=song_id,
            song_name=song_name,
            # JSONB columns take a Python dict — SA serializes it as JSON.
            # Passing a json.dumps()'d string would double-encode.
            final_json=result_dict,
            # v3 closeout: provenance stamps — which code produced this row.
            pipeline_version=ANALYSIS_SCHEMA_VERSION,
            rule_engine_version=RULE_ENGINE_VERSION,
            validator_version=VALIDATOR_VERSION,
            prompt_set_version=prompt_set_version,
            phase_durations=result_dict.get("phase_durations") or {},
            spectrogram_image_path=spectrogram_path,
            waveform_image_path=waveform_path,
            # EF entities set created_at via a C#-side default which doesn't
            # apply when SQLAlchemy inserts. Set it explicitly.
            created_at=_utc_now(),
        ))
        done.status = JOB_STATUS_COMPLETE
        done.phase_pct = 1.0
        done.current_phase = "complete"
        done.completed_at = _utc_now()
        # Clear stale failure state from any prior retry attempts so the
        # frontend's `errorMessage`-driven failed-banner doesn't render on
        # a successfully-rerun job (Results page reads `errorMessage` and
        # shows "Analysis failed." whenever the field is non-null,
        # regardless of `status`). Always Nones these two on success.
        done.error_message = None
        done.failed_at = None

        # Bump the saved reference's used_count now that the analysis succeeded
        # (deferred from Phase A so failures/retries don't inflate it).
        if bump_reference_id is not None:
            bref = s.get(ReferenceTrack, bump_reference_id)
            if bref is not None:
                bref.used_count = (bref.used_count or 0) + 1

    obs.JOB_DURATION.labels(tier=tier or "free", status="complete").observe(
        time.monotonic() - _job_started_at)
    _try_write_artifact(job_id, result_dict)
    _try_upload_durables(job_id, result_dict, spectrogram_path, waveform_path)

    # ── Phase C2 — deterministic Problem engine on the completed analysis ────
    # Runs on EVERY successful analysis (not just degraded), so every track gets
    # a de-suppressed, validated Problem list. Idempotent (source-keyed guard)
    # and best-effort: a failure here never undoes the completed analysis.
    try:
        written = run_rule_engine_for_analysis(analysis_id)
        logger.info("problem engine wrote %d problems for job=%s", written, job_id)
    except Exception:  # pragma: no cover — never fail a done analysis over this
        logger.warning("problem engine failed for job=%s", job_id, exc_info=True)

    # ── Phase C3 — LLM identifiers (judgment-only findings; paid-tier gated) ──
    # Runs only on paid tiers (identifiers_enabled): free/anon analyses skip it.
    # Best-effort: a failure never undoes the completed analysis. When tracing is
    # on, each LLM call's full request/response is captured for the run trace.
    _ident_calls: list[dict] = []
    try:
        from .verdict_lib.identifiers import run_llm_identifiers_for_analysis  # noqa: PLC0415
        n_ident = run_llm_identifiers_for_analysis(
            analysis_id, tier=tier, user_id=user_id,
            trace_sink=(_ident_calls if trace_runs_enabled() else None),
        )
        if n_ident:
            logger.info("llm identifiers wrote %d for job=%s", n_ident, job_id)
    except Exception:  # pragma: no cover — never fail a done analysis over this
        logger.warning("llm identifiers failed for job=%s", job_id, exc_info=True)

    # ── Phase C-trace — optional run-trace artifact (dev/opt-in; TRACE_RUNS) ──
    # Reconstructs the full decision flow (analysis → IDENTIFY → SOLVE) with the
    # full per-stage payloads + the captured LLM routing. Best-effort.
    if trace_runs_enabled():
        try:
            from .trace.generate import generate_run_trace  # noqa: PLC0415
            generate_run_trace(analysis_id, analysis_inputs={
                "file_path": file_rel,
                "reference_path": reference_path,
                "als_file_path": als_file_path,
                "stem_paths": stem_paths,
                "stem_mode": stem_mode,
                "defer_structure": True,
            }, llm_calls=_ident_calls)
        except Exception:  # pragma: no cover — never fail a done analysis over this
            logger.warning("run trace failed for job=%s", job_id, exc_info=True)

    # ── Phase D — kick off background structure detection (fill-in) ──────────
    # The fast phases are now persisted + the job is COMPLETE. Enqueue the heavy
    # allin1 step as its own job so Phase 7 fills in later (best-effort: a
    # failure here never undoes the successful analysis).
    # Story 4.5: anon (device-owned) jobs skip the structure follow-up — the
    # progress-vehicle AnalysisJob it creates is user-owned by shape, and the
    # anon funnel's report doesn't surface Phase 7 (6.3 revisits if needed).
    # Gated by STRUCTURE_DETECTION_ENABLED (default off): when it is off, Phase B
    # already settled the arrangement as "unavailable" and nothing is enqueued.
    if version_id is not None and user_id is not None:
        if will_detect_structure:
            try:
                _enqueue_structure_detection(user_id, version_id, analysis_id)
            except Exception:  # never fail a done analysis over this
                logger.warning("could not enqueue structure detection for job=%s", job_id, exc_info=True)
                # Nothing will resolve the pending arrangement now — settle it.
                try:
                    from .structure_actor import mark_arrangement_failed

                    mark_arrangement_failed(analysis_id)
                except Exception:  # pragma: no cover
                    logger.warning("could not settle arrangement for job=%s", job_id, exc_info=True)
        # SPECTR Arrange — one song map per version for the Structure card and
        # the Arrange page, on its own `arrange` queue. Same guard as above
        # (versioned, user-owned); best-effort, never fails the analysis.
        try:
            _enqueue_arrangement_prep(version_id)
        except Exception:  # pragma: no cover — never fail a done analysis over this
            logger.warning("could not enqueue arrangement prep for job=%s", job_id, exc_info=True)

    logger.info("analyze_audio_job: done job=%s", job_id)


def _enqueue_arrangement_prep(version_id: uuid.UUID) -> None:
    """Lazy import: arrange_actor imports LOCAL_ROOT from this module."""
    from .arrange_actor import enqueue_prepare

    enqueue_prepare(version_id)


def _enqueue_structure_detection(
    user_id: uuid.UUID,
    version_id: uuid.UUID,
    analysis_id: uuid.UUID,
) -> None:
    """Create a lightweight progress-vehicle AnalysisJob + enqueue the
    ``detect_structure_job`` actor. Imported lazily to avoid an import cycle
    (structure_actor imports paths from this module)."""
    from .structure_actor import detect_structure_job

    structure_job_id = uuid.uuid4()
    with SessionFactory.begin() as s:
        s.add(AnalysisJob(
            id=structure_job_id,
            user_id=user_id,
            version_id=version_id,
            status=JOB_STATUS_PENDING,
            current_phase="queued",
        ))
    detect_structure_job.send(str(structure_job_id), str(analysis_id))
    logger.info(
        "analyze_audio_job: enqueued structure detection job=%s analysis=%s",
        structure_job_id, analysis_id,
    )


@dramatiq.actor(
    actor_name="classify_stems",
    queue_name="analysis-paid",  # story 2.5: paid feature (free tier has stems=false) → W1
    max_retries=1,
    time_limit=600_000,  # 10 minutes
)
def classify_stems(version_id: str) -> None:
    """Audio-content classify each staged stem; write detected roles back to the version.

    Reads ``song_versions.stem_paths_raw`` (a list of staged-stem dicts), resolves
    each ``path`` against LOCAL_ROOT, length-probes it (I6 — the guest cap or the
    plain max, same rule the mix follows; never a full decode) and classifies by
    sound (import-light, no demucs), then writes ``detected_role`` / ``confidence``
    / ``evidence`` back so the BFF's GET /stems poll can return proposals.
    Classification is best-effort per file (failures — including a length refusal —
    map to role "other"), so every row always ends with a detected_role.
    """
    from audio_analysis.stems import classify_stems as classify_audio

    vid = uuid.UUID(version_id)
    logger.info("classify_stems: start version=%s", version_id)

    # Phase A — read the staged entries (short tx; the fetch/classify below
    # can take minutes and MUST NOT hold a transaction — 3-phase rule).
    with SessionFactory.begin() as s:
        version = s.get(SongVersion, vid)
        if version is None:
            raise ValueError(f"version {version_id} not found")
        entries = list(version.stem_paths_raw or [])
        if not entries:
            logger.info("classify_stems: no staged stems for version=%s", version_id)
            return
        song = s.get(Song, version.song_id)
        owner_user_id = song.user_id if song is not None else None

    # Phase B — resolve (Story 3.2: presigned-staged stems are R2 keys;
    # local-first with S3 fetch fallback) + classify, outside any tx. The
    # finally covers partial fetches when resolve or classify fails mid-batch.
    fetched: list[Path] = []
    try:
        abs_paths: list[Path] = []
        for e in entries:
            local, f = object_store.resolve_local(str(e["path"]), LOCAL_ROOT)
            if f is not None:
                fetched.append(f)
            abs_paths.append(Path(local))
        # On-disk paths are UUIDs; pass the authoritative export name so the classifier
        # can keyword-match (Kick/Snare/Bass/...) before falling back to audio content.
        names = [e.get("original_filename") or Path(e["path"]).name for e in entries]

        # I6 — probe every stem's duration BEFORE any of them reach the
        # classifier (which does a full sf.read + windowed FFT per file).
        # Same guest-vs-real-user cap the mix already follows
        # (source_validation.guest_max_seconds_for): non-guests still get
        # the plain MAX_AUDIO_DURATION_SECONDS ceiling, never "no limit". A
        # stem that fails the probe (too long / bad content) is refused
        # individually and never decoded — the same tolerance classify_one
        # already gives an unreadable file (mapped to role "other" with an
        # evidence string) — so one bad stem can't crash the whole batch or
        # take the other stems down with it. A probe-level ENVIRONMENT error
        # (see source_validation._is_environment_error) is NOT caught here —
        # it propagates to the pre-existing hard-failure handler below, the
        # same as any other unreadable-content exception already did.
        guest_max_seconds = source_validation.guest_max_seconds_for(owner_user_id)
        refused: dict[int, str] = {}
        for idx, p in enumerate(abs_paths):
            try:
                source_validation.validate_source(p, max_seconds=guest_max_seconds)
            except source_validation.InvalidFileError as exc:
                refused[idx] = str(exc)

        keep = [i for i in range(len(abs_paths)) if i not in refused]
        proposals = (
            classify_audio([abs_paths[i] for i in keep], [names[i] for i in keep])
            if keep else []
        )
        prop_iter = iter(proposals)
        updated = []
        for idx, e in enumerate(entries):
            ne = dict(e)
            if idx in refused:
                ne["detected_role"] = "other"
                ne["confidence"] = 0.0
                ne["evidence"] = refused[idx]
            else:
                prop = next(prop_iter)
                ne["detected_role"] = prop.role.value
                ne["confidence"] = round(float(prop.confidence), 3)
                ne["evidence"] = prop.evidence
            updated.append(ne)
    except Exception:
        # E3.1 — a whole-actor crash (resolve/fetch/import failure) used to
        # leave every entry without a detected_role, so the BFF's poll reported
        # classified=false forever and the review UI spun. Degrade ALL entries
        # to "other" and still write Phase C: classified flips true and the
        # review UI falls back to manual role assignment. Do not re-raise —
        # a dramatiq retry would race the user's manual confirm.
        logger.exception("classify_stems: hard failure version=%s — degrading all "
                         "entries to role 'other'", version_id)
        updated = []
        for e in entries:
            ne = dict(e)
            ne["detected_role"] = "other"
            ne["confidence"] = 0.0
            ne["evidence"] = "classification unavailable"
            updated.append(ne)
    finally:
        object_store.cleanup_all(fetched)

    # Phase C — write the proposals back (fresh short tx). Reassign so
    # SQLAlchemy flags the JSONB column dirty (in-place mutation isn't tracked).
    with SessionFactory.begin() as s:
        version = s.get(SongVersion, vid)
        if version is None:
            return
        version.stem_paths_raw = updated

    logger.info("classify_stems: done version=%s (%d stems)", version_id, len(entries))


def _render_and_store_images(job_id: str, file_abs: str) -> tuple[str | None, str | None]:
    """Render the result spectrogram + waveform and store them under LOCAL_ROOT.

    Keyed by ``job_id`` (``analysis/images/{job_id}/{kind}.webp``) so the BFF —
    whose ``IFileStorage`` resolves against the SAME ``data/`` root — can serve
    them by key. Best-effort: any render/IO failure is logged and swallowed so a
    completed analysis is never undone over a missing image (mirrors
    ``_try_write_artifact``). Returns ``(spectrogram_key, waveform_key)``; either
    is ``None`` when unavailable.
    """
    if render_analysis_images is None:
        return None, None
    try:
        images = render_analysis_images(file_abs)
        base = f"analysis/images/{job_id}"
        out_dir = Path(LOCAL_ROOT) / base
        out_dir.mkdir(parents=True, exist_ok=True)
        keys: dict[str, str] = {}
        for kind in ("spectrogram", "waveform"):
            data = images.get(kind)
            if not data:
                continue
            (out_dir / f"{kind}.webp").write_bytes(data)
            keys[kind] = f"{base}/{kind}.webp"
        return keys.get("spectrogram"), keys.get("waveform")
    except Exception:  # pragma: no cover — never fail a done analysis over an image
        logger.warning("image render failed for job=%s", job_id, exc_info=True)
        return None, None


def _try_write_artifact(job_id: str, result_dict: dict) -> None:
    """Best-effort JSON dump alongside the Postgres row.

    Useful for debugging and offline inspection; the canonical store is the
    ``analyses.final_json`` column. Failures here are logged and swallowed.
    """
    try:
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        date_str = datetime.now().strftime("%Y-%m-%d")
        out = RESULTS_DIR / f"{date_str}_{job_id}.json"
        out.write_text(json.dumps(result_dict, indent=2, default=str), encoding="utf-8")
    except Exception:
        logger.debug("artifact write failed (non-fatal)", exc_info=True)


def _try_upload_durables(
    job_id: str,
    result_dict: dict,
    spectrogram_key: str | None,
    waveform_key: str | None,
) -> None:
    """Story 3.3 (AC2/AR20) — durable copies in object storage, best-effort.

    ``reports/{jobId}.json`` is the AR20 durable report; the result images go
    up under their EXISTING local keys so the BFF's media routes (local-first,
    presigned-GET fallback) serve them unchanged in prod, where the worker box
    and the BFF box do not share a disk. The canonical report store remains
    ``analyses.final_json`` — failures here never fail a completed job.
    """
    if not object_store.s3_enabled():
        return
    try:
        object_store.put_json(f"reports/{job_id}.json", result_dict)
    except Exception:
        logger.warning("durable report upload failed job=%s (non-fatal)", job_id, exc_info=True)
    for key in (spectrogram_key, waveform_key):
        if not key:
            continue
        local = Path(LOCAL_ROOT) / key
        if not local.exists():
            continue
        try:
            object_store.put_file(key, local, content_type="image/webp")
        except Exception:
            logger.warning("image upload failed key=%s (non-fatal)", key, exc_info=True)
