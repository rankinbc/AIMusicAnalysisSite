"""Dramatiq actors on the ``arrange`` queue (PRP tasks A7 + C3) — DSP only.

    prepare_arrangement(version_id)
        One song map per version -> ``arrange_preps``. Enqueued after every
        versioned analysis (tasks_dramatiq Phase D) and by the BFF
        (prepare / boundary or grid edits).
    render_arrangement(proposal_id, join_index=None, join_settings=None)
        Splice the user's own mix per the proposal's cut list -> one FLAC per
        proposal + an ``arrange_renders`` row; also stores the DAW plan + stats.
        ``join_index``/``join_settings`` re-render ONE join without an AI call.

Both follow the 3-phase pattern (short tx -> DSP with no tx -> short tx) and
both have give-up hooks (runlog/hooks.py) for the time-limit / crash paths.
The arrange pool runs ONE thread (librosa memory profile), its own process so
a prep never queues behind a 7-minute analysis (PRP D9).
"""
from __future__ import annotations

import logging
import os
import uuid
from dataclasses import dataclass
from pathlib import Path

import dramatiq
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from aimusic_shared.models import SongVersion
from aimusic_shared.models_arrange import (
    PREP_FAILED,
    PREP_PENDING,
    PREP_READY,
    PROPOSAL_READY,
    PROPOSAL_RENDERING,
    RENDER_READY,
    ArrangePrep,
    ArrangeProposal,
    ArrangeRender,
    Arrangement,
)

from . import object_store
from .arrange_lib import persist
from .arrange_lib.context import apply_overlay
from .arrange_lib.prep_inputs import PrepInputs, length_range, load_and_mark_processing
from .db_sync import SessionFactory
from .tasks_dramatiq import LOCAL_ROOT

logger = logging.getLogger(__name__)

try:
    from audio_analysis import arrange as aa
except ImportError:  # pragma: no cover — the worker image always has it
    logger.warning("audio_analysis.arrange not installed — arrange actors will fail")
    aa = None  # type: ignore[assignment]

QUEUE = "arrange"
MISSING_MIX = "The mix file for this version is missing."


def enqueue_prepare(version_id: uuid.UUID) -> None:
    """Post-analysis hook: make sure a prep row exists (``pending``) so the
    Structure card shows "Detecting…", then enqueue the prep."""
    persist.ensure_prep_row(version_id)
    prepare_arrangement.send(str(version_id))


# ── prepare_arrangement ────────────────────────────────────────────────────

def _load_prep(version_id: uuid.UUID) -> PrepInputs | None:
    for attempt in (1, 2):
        try:
            with SessionFactory.begin() as s:
                return load_and_mark_processing(s, version_id)
        except IntegrityError:  # the BFF created the row between our read and insert
            if attempt == 2:
                raise
    return None  # pragma: no cover


def _build_song_map(inputs: PrepInputs) -> tuple[dict | None, str | None]:
    fetched = None
    try:
        path, fetched = object_store.resolve_local(inputs.file_path, LOCAL_ROOT)
        if not Path(path).exists():
            return None, MISSING_MIX
        song_map = aa.prepare_song_map(
            path, capability=inputs.capability, stem_count=inputs.stem_count,
            track_count=inputs.track_count, key=inputs.key, genre=inputs.genre,
            length_range=length_range(inputs.genre), user_edits=inputs.user_edits or None,
            previous_map=inputs.previous_map,
        )
        return persist.json_safe(song_map), None
    except ValueError as exc:  # undecodable / too short — the message is user-facing
        return None, str(exc)[:500] or "This mix couldn't be read."
    except Exception as exc:
        logger.exception("prepare_arrangement: song map failed for %s", inputs.version_id)
        return None, f"Couldn't map this song's sections ({type(exc).__name__})."
    finally:
        object_store.cleanup_local(fetched)


def _store_prep(inputs: PrepInputs, song_map: dict | None, error: str | None) -> None:
    with SessionFactory.begin() as s:
        prep = s.execute(select(ArrangePrep).where(
            ArrangePrep.song_version_id == inputs.version_id)).scalars().first()
        if prep is None:  # version deleted mid-prep
            return
        if error is not None:
            prep.status, prep.error = PREP_FAILED, error
        else:
            prep.song_map = song_map
            prep.prep_version = int(aa.PREP_VERSION)
            prep.error = None
            # A boundary/grid edit landed while we ran: its own prep is queued,
            # so stay pending rather than flash a map built from old edits as ready.
            prep.status = PREP_READY if dict(prep.user_edits or {}) == inputs.user_edits \
                else PREP_PENDING
        prep.updated_at = persist.utc_now()


@dramatiq.actor(actor_name="prepare_arrangement", queue_name=QUEUE, max_retries=1,
                time_limit=600_000)
def prepare_arrangement(version_id: str) -> None:
    vid = uuid.UUID(version_id)
    inputs = _load_prep(vid)
    if inputs is None:
        logger.info("prepare_arrangement: version %s not found — skipping", vid)
        return
    if aa is None:
        persist.mark_prep_failed(vid, "Arrange is not installed on this worker.")
        return
    song_map, error = _build_song_map(inputs)
    _store_prep(inputs, song_map, error)
    logger.info("prepare_arrangement: version=%s status=%s", vid,
                "failed" if error else "ready")


# ── render_arrangement ─────────────────────────────────────────────────────

_JOIN_KEYS = {
    "crossfade_ms": ("crossfade_ms", "crossfadeMs"),
    "tail_beats": ("tail_beats", "tailBeats"),
    "tail_gain_db": ("tail_gain_db", "tailGainDb"),
    "reverse_swell": ("reverse_swell", "reverseSwell"),
}


def normalize_join_settings(settings: dict | None) -> dict:
    """BFF body keys may arrive camelCase; the cut list stores snake_case."""
    out: dict = {}
    for key, aliases in _JOIN_KEYS.items():
        val = next(((settings or {})[a] for a in aliases if a in (settings or {})), None)
        if val is None:
            continue
        out[key] = bool(val) if key == "reverse_swell" else float(val)
    return out


def render_key(version_id: uuid.UUID, proposal_id: uuid.UUID) -> str:
    return f"audio/arrange/{version_id}/{proposal_id}/r{int(aa.RENDER_VERSION)}.flac"


@dataclass
class _RenderJob:
    proposal_id: uuid.UUID
    version_id: uuid.UUID
    file_path: str
    song_map: dict          # raw (for cut list / rules / render)
    labelled_map: dict      # overlay applied (labels for the DAW plan)
    order: list
    cut_list: dict | None
    target_seconds: int | None


def _load_render(pid: uuid.UUID, join_index: int | None) -> _RenderJob | str | None:
    """Phase 1. Returns the job, an error string (proposal -> failed), or None
    (nothing to do)."""
    with SessionFactory.begin() as s:
        p = s.get(ArrangeProposal, pid)
        if p is None:
            return None
        if p.status == PROPOSAL_READY and join_index is None:
            done = s.execute(select(ArrangeRender.id).where(
                ArrangeRender.proposal_id == pid, ArrangeRender.status == RENDER_READY,
                ArrangeRender.render_version == int(aa.RENDER_VERSION))).first()
            if done is not None:
                return None  # redelivery of a finished render
        arr = s.get(Arrangement, p.arrangement_id)
        version = s.get(SongVersion, arr.song_version_id) if arr is not None else None
        prep = s.execute(select(ArrangePrep).where(
            ArrangePrep.song_version_id == arr.song_version_id)).scalars().first() \
            if arr is not None else None
        if version is None or prep is None or prep.status != PREP_READY \
                or not isinstance(prep.song_map, dict):
            return "This song's map isn't ready, so the proposal can't be rendered yet."
        p.status, p.error = PROPOSAL_RENDERING, None
        return _RenderJob(
            proposal_id=pid, version_id=version.id, file_path=version.file_path,
            song_map=prep.song_map, labelled_map=apply_overlay(prep.song_map, prep.user_edits),
            order=list(p.order or []), cut_list=p.cut_list if isinstance(p.cut_list, dict) else None,
            target_seconds=p.target_seconds,
        )


@dataclass
class _Rendered:
    key: str
    seconds: float
    join_scores: list
    cut_list: dict
    daw_plan: list
    stats: dict
    order: list | None = None       # normalized (user edits only)
    findings: list | None = None    # computed for user edits only


def _plan_cut_list(job: _RenderJob, join_index: int | None,
                   join_settings: dict | None) -> tuple[dict, list | None, list | None]:
    """Cut list to render (+ normalized order and findings for a user edit).
    Raises ``aa.OrderError`` (unit rule) / ``ValueError`` (bad join)."""
    order = findings = None
    cut_list = job.cut_list
    if cut_list is None:  # a manual edit: validate the unit rule, note the rest
        order = aa.normalize_order(job.song_map, job.order)
        cut_list = aa.build_cut_list(job.song_map, order)
        hard = list(aa.new_breaks(job.song_map, order, target_seconds=job.target_seconds))
        soft = [f for f in aa.check_rules(job.song_map, order, target_seconds=job.target_seconds)
                if f.get("kind") == "soft"]
        findings = hard + soft
    if join_index is not None:
        joins = [dict(j) for j in cut_list.get("joins") or []]
        if not 0 <= join_index < len(joins):
            raise ValueError("That join doesn't exist in this proposal.")
        joins[join_index].update(normalize_join_settings(join_settings))
        cut_list = {**cut_list, "joins": joins}
    return cut_list, order, findings


def _render(job: _RenderJob, join_index: int | None, join_settings: dict | None) -> _Rendered:
    cut_list, order, findings = _plan_cut_list(job, join_index, join_settings)
    key = render_key(job.version_id, job.proposal_id)
    dest = Path(LOCAL_ROOT) / key
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(f"{dest.stem}.{uuid.uuid4().hex[:8]}.part.flac")
    fetched = None
    try:
        src, fetched = object_store.resolve_local(job.file_path, LOCAL_ROOT)
        if not Path(src).exists():
            raise FileNotFoundError(MISSING_MIX)
        meta = aa.render_cut_list(src, job.song_map, cut_list, str(tmp))
        os.replace(tmp, dest)  # atomic: a re-render never exposes a half-written file
    finally:
        object_store.cleanup_local(fetched)
        tmp.unlink(missing_ok=True)
    if object_store.s3_enabled():
        object_store.put_file(key, dest, "audio/flac")
    return _Rendered(
        key=key, seconds=float(meta.get("seconds") or 0.0),
        join_scores=list(meta.get("join_scores") or []), cut_list=cut_list,
        daw_plan=list(aa.daw_plan(job.labelled_map, cut_list)),
        stats=dict(aa.proposal_stats(job.song_map, cut_list)), order=order, findings=findings,
    )


def _store_render(pid: uuid.UUID, r: _Rendered) -> list[str]:
    """Phase 3. Returns render objects to delete (older keys of this proposal)."""
    with SessionFactory.begin() as s:
        p = s.get(ArrangeProposal, pid)
        if p is None:  # proposal deleted mid-render
            return [r.key]
        old = s.execute(select(ArrangeRender.storage_key).where(
            ArrangeRender.proposal_id == pid, ArrangeRender.storage_key.is_not(None))
        ).scalars().all()
        s.add(ArrangeRender(
            proposal_id=pid, storage_key=r.key, render_version=int(aa.RENDER_VERSION),
            join_scores=persist.json_safe(r.join_scores), seconds=r.seconds,
            status=RENDER_READY, created_at=persist.utc_now()))
        p.cut_list = persist.json_safe(r.cut_list)
        p.daw_plan = persist.json_safe(r.daw_plan)
        p.stats = persist.json_safe(r.stats)
        if r.order is not None:
            p.order = persist.json_safe(r.order)
        if r.findings is not None:
            p.findings = persist.json_safe(r.findings)
        p.status, p.error = PROPOSAL_READY, None
    # Same key = overwritten in place (os.replace / S3 PUT); never delete it.
    return sorted({k for k in old if k and k != r.key})


def _delete_objects(keys: list[str]) -> None:
    for key in keys:
        try:
            object_store.delete_object(key, LOCAL_ROOT)
        except Exception:
            logger.warning("render_arrangement: object delete failed key=%s", key, exc_info=True)


@dramatiq.actor(actor_name="render_arrangement", queue_name=QUEUE, max_retries=1,
                time_limit=300_000)
def render_arrangement(proposal_id: str, join_index: int | None = None,
                       join_settings: dict | None = None) -> None:
    pid = uuid.UUID(proposal_id)
    if aa is None:
        persist.mark_proposal_failed(pid, "Arrange is not installed on this worker.")
        return
    job = _load_render(pid, join_index)
    if job is None:
        return
    if isinstance(job, str):
        persist.mark_proposal_failed(pid, job)
        return
    try:
        rendered = _render(job, join_index, join_settings)
    except aa.OrderError as exc:
        persist.mark_proposal_failed(pid, str(exc))
        return
    except (ValueError, FileNotFoundError) as exc:
        persist.mark_proposal_failed(pid, str(exc) or "This proposal couldn't be rendered.")
        return
    except Exception as exc:
        logger.exception("render_arrangement: failed for %s", pid)
        persist.mark_proposal_failed(pid, f"The render failed ({type(exc).__name__}).")
        return
    _delete_objects(_store_render(pid, rendered))
    logger.info("render_arrangement: proposal=%s ready (%.1fs, %d joins)", pid,
                rendered.seconds, len(rendered.join_scores))
