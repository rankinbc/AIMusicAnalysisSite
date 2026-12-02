"""Main pipeline orchestrator — run_pipeline() is the single public entry point."""

from __future__ import annotations

import logging
import os
import time
from pathlib import Path

from .coach import generate_coached_fixes
from .converters import to_wav
from .recommendations import translation_fixes
from .schemas import ANALYSIS_SCHEMA_VERSION, PhaseResult, PipelineResult
from .scorers.danceability import danceability_score
from .phases import (
    phase1_universal,
    phase2_genre,
    phase3_genre_specific,
    phase4_stems,
    phase5_reference,
    phase6_gap,
    phase7_arrangement,
    phase9_translation,
)
from .phases.phase8_als import analyze_als

logger = logging.getLogger(__name__)

PHASE_DEFS = [
    (1, "Universal Mix Analysis"),
    (2, "Genre Detection"),
    (3, "Genre-Specific Scoring"),
    (4, "Stem Separation & Clash"),
    (5, "Reference Comparison"),
    (6, "Gap Analysis"),
    (7, "Arrangement Advice"),
    (9, "Mix Translation"),
]

# Phase-number → display name (phases 1–7; phase 8 is the conditional ALS step).
_PHASE_NAMES = {num: name for num, name in PHASE_DEFS}


def run_single_phase(
    phase_num: int,
    *,
    wav_path,
    phase_data: dict[int, dict],
    reference_path: str | None = None,
    als_file_path: str | None = None,
    stem_paths: dict | None = None,
    reference_stem_paths: dict | None = None,
    genre_hint: str | None = None,
    stem_mode: str = "grouped",
    defer_structure: bool = False,
    reference_profile: dict | None = None,
    progress_cb=None,
    phase_done_cb=None,
) -> PhaseResult:
    """Run one phase (1–7) against an already-converted WAV and return its
    :class:`PhaseResult`.

    Any upstream data the phase needs (phase-1 output, detected genre, structure)
    is read from *phase_data* — it is NOT mutated here; the caller is responsible
    for folding the returned ``data`` back in on success. Phase 8 (ALS) is handled
    by the caller, not this function. Behaviour mirrors the original ``run_pipeline``
    loop body exactly (same dispatch args, logging, progress_cb, try/except).

    *phase_done_cb* — see :func:`run_pipeline`. Purely observational: it is
    never allowed to change or fail the returned result.
    """
    phase_name = _PHASE_NAMES.get(phase_num, f"Phase {phase_num}")
    if progress_cb:
        progress_cb(phase_num, phase_name, 0.0)
    logger.info("phase %d (%s) starting", phase_num, phase_name)
    t0 = time.perf_counter()
    try:
        if phase_num == 1:
            if phase_done_cb is not None:
                # Only pass the hook when someone listens, so the call (and
                # any test double of analyze) is unchanged otherwise.
                data = phase1_universal.analyze(
                    wav_path, progress_cb, defer_structure=defer_structure,
                    partial_cb=lambda d: _notify(phase_done_cb, 1, phase_name, d, None),
                )
            else:
                data = phase1_universal.analyze(wav_path, progress_cb, defer_structure=defer_structure)
        elif phase_num == 2:
            data = phase2_genre.classify(wav_path, phase_data.get(1, {}), progress_cb, genre_hint=genre_hint)
        elif phase_num == 3:
            genre = phase_data.get(2, {}).get("genre", "other")
            data = phase3_genre_specific.score(
                wav_path, genre, phase_data.get(1, {}), progress_cb
            )
        elif phase_num == 4:
            data = phase4_stems.analyze(
                wav_path, progress_cb, stem_paths=stem_paths, stem_mode=stem_mode,
            )
        elif phase_num == 5:
            genre = phase_data.get(2, {}).get("genre", "other")
            data = phase5_reference.compare(
                wav_path, reference_path, phase_data.get(1, {}), progress_cb,
                genre=genre,
                user_stem_paths=stem_paths,
                reference_stem_paths=reference_stem_paths,
            )
        elif phase_num == 6:
            genre = phase_data.get(2, {}).get("genre", "other")
            data = phase6_gap.analyze(
                wav_path, genre, phase_data.get(1, {}), progress_cb,
                reference_profile=reference_profile,
            )
        elif phase_num == 7:
            structure = phase_data.get(1, {}).get("structure", {})
            genre = phase_data.get(2, {}).get("genre", "other")
            bpm = float(phase_data.get(1, {}).get("bpm", 128.0))
            duration_seconds = float(phase_data.get(1, {}).get("duration_seconds", 0.0))
            data = phase7_arrangement.advise(
                structure, genre, progress_cb,
                bpm=bpm, duration_seconds=duration_seconds,
            )
        elif phase_num == 9:
            data = phase9_translation.analyze(wav_path, progress_cb)
        else:
            data = {}

        elapsed = time.perf_counter() - t0
        logger.info("phase %d (%s) done in %.1fs", phase_num, phase_name, elapsed)
        result = PhaseResult(
            phase=phase_num,
            name=phase_name,
            status="ok",
            data=data,
            error=None,
            duration_s=round(elapsed, 2),
        )
        if progress_cb:
            progress_cb(phase_num, phase_name, 1.0)
        _notify(phase_done_cb, phase_num, phase_name, result, result["duration_s"])
        return result

    except Exception as exc:
        elapsed = time.perf_counter() - t0
        logger.exception("phase %d (%s) FAILED after %.1fs: %s", phase_num, phase_name, elapsed, exc)
        failed = PhaseResult(
            phase=phase_num,
            name=phase_name,
            status="failed",
            data={},
            error=str(exc),
            duration_s=round(elapsed, 2),
        )
        _notify(phase_done_cb, phase_num, phase_name, failed, failed["duration_s"])
        return failed


def _notify(phase_done_cb, phase: int, name: str, data, seconds) -> None:
    """Call *phase_done_cb* best-effort — an observer error is logged, never raised."""
    if phase_done_cb is None:
        return
    try:
        phase_done_cb(phase, name, data, seconds)
    except Exception:  # noqa: BLE001 — live-progress hook must not fail a phase
        logger.warning("phase_done_cb failed (phase=%s)", phase, exc_info=True)


def finalize_result(
    phase_data: dict[int, dict],
    phase_results: list[PhaseResult],
    file_path: str,
) -> PipelineResult:
    """Derive the top-level rollups from the full phase set and assemble the
    :class:`PipelineResult`. Shared by ``run_pipeline`` (full run) and
    ``rerun_single_phase`` (in-place per-phase re-run) so both stay consistent.
    """
    ok_phases = [r for r in phase_results if r["status"] == "ok"]
    if phase_data.get(3):
        overall_score = float(phase_data[3].get("total_score", 50.0))
    else:
        overall_score = 50.0 * (len(ok_phases) / len(PHASE_DEFS))

    grade = _score_to_grade(overall_score)
    top_fixes = _extract_fixes(phase_data)

    p1 = phase_data.get(1, {})
    p2 = phase_data.get(2, {})
    genre = p2.get("genre", "other") or "other"

    transients = p1.get("transients", {})
    onset_density = transients.get("transients_per_second")
    if onset_density is None:
        onset_density = 4.0  # preserve existing degenerate-input fallback

    dance_score = danceability_score(
        bpm=float(p1.get("bpm", 128.0)),
        onset_density=float(onset_density),
        low_energy=float(p1.get("low_energy", 0.2)),
        genre=str(genre),
    )

    coaching = generate_coached_fixes(
        {**p1, "translation": phase_data.get(9, {}), "top_fixes": top_fixes}
    )

    # {phase: seconds}. Phases merged from a pre-2.2.0 stored result carry no
    # duration_s — they're simply absent here (rerun keeps what it re-measured).
    phase_durations = {
        str(p["phase"]): float(p["duration_s"])
        for p in phase_results
        if "duration_s" in p
    }

    return PipelineResult(
        file_path=str(file_path),
        analysis_schema_version=ANALYSIS_SCHEMA_VERSION,
        phases=phase_results,
        phase_durations=phase_durations,
        overall_score=overall_score,
        grade=grade,
        top_fixes=top_fixes,
        danceability_score=dance_score,
        coach_name=coaching["coach_name"],
        coach_intro=coaching["coach_intro"],
        coached_fixes=coaching["coached_fixes"],
    )


def run_pipeline(
    file_path: str,
    reference_path: str | None = None,
    als_file_path: str | None = None,
    genre_hint: str | None = None,
    progress_cb=None,
    stem_paths: dict | None = None,
    reference_stem_paths: dict | None = None,
    stem_mode: str = "grouped",
    defer_structure: bool = False,
    phase_done_cb=None,
) -> PipelineResult:
    """Run all 7 analysis phases (+ optional ALS phase 8) and return a structured
    result dict.

    When *defer_structure* is True, Phase 1 skips the ~60-90 s allin1 structure
    step and emits a "deferred" placeholder; a background job fills it in later
    via :func:`detect_structure_and_rescore`. Phase 7 then scores "pending"
    rather than blocking the whole run.

    The input *file_path* is converted to a temporary 44100 Hz WAV before any phase
    runs.  The temp file is always deleted in the ``finally`` block — even if the
    pipeline raises an unhandled exception.

    Args:
        file_path:      Path to the uploaded audio file (MP3, FLAC, WAV …).
        reference_path: Optional path to a reference track for Phase 5.
        progress_cb:    Optional callback — ``(phase: int, name: str, pct: float)``.
        phase_done_cb:  Optional live-results hook —
                        ``(phase: int, name: str, data, seconds: float | None)``.
                        Called with the finished :class:`PhaseResult` and its
                        duration when each phase (incl. 8) completes or fails;
                        and with ``seconds=None`` plus a dict of early
                        sub-results (LUFS, true peak, tempo, key) while phase 1
                        is still running. Observational only — errors are
                        swallowed and the returned result is byte-identical
                        with or without it.

    Returns:
        :class:`~audio_analysis.schemas.PipelineResult` TypedDict.
    """
    wav_path: Path | None = None
    try:
        wav_path = to_wav(file_path)
        phase_results: list[PhaseResult] = []
        phase_data: dict[int, dict] = {}

        for phase_num, _phase_name in PHASE_DEFS:
            pr = run_single_phase(
                phase_num,
                wav_path=wav_path,
                phase_data=phase_data,
                reference_path=reference_path,
                als_file_path=als_file_path,
                stem_paths=stem_paths,
                reference_stem_paths=reference_stem_paths,
                genre_hint=genre_hint,
                stem_mode=stem_mode,
                defer_structure=defer_structure,
                progress_cb=progress_cb,
                phase_done_cb=phase_done_cb,
            )
            phase_results.append(pr)
            if pr["status"] == "ok":
                phase_data[phase_num] = pr["data"]

        # Phase 8: ALS analysis (skipped when als_file_path is None)
        if progress_cb:
            progress_cb(8, "ALS Analysis", 0.0)
        t8 = time.perf_counter()
        phase8 = dict(analyze_als(als_file_path))
        phase8["duration_s"] = round(time.perf_counter() - t8, 2)
        phase_results.append(phase8)  # type: ignore[arg-type]  # analyze_als returns the PhaseResult keys
        if progress_cb:
            progress_cb(8, "ALS Analysis", 1.0)
        _notify(phase_done_cb, 8, "ALS Analysis", phase8, phase8["duration_s"])

        return finalize_result(phase_data, phase_results, file_path)
    finally:
        if wav_path is not None and os.path.exists(wav_path):
            try:
                os.unlink(wav_path)
            except OSError:
                logger.warning("Could not delete temp WAV: %s", wav_path)


def rerun_single_phase(
    phase_num: int,
    file_path: str,
    prior_result: PipelineResult | dict,
    *,
    reference_path: str | None = None,
    als_file_path: str | None = None,
    stem_paths: dict | None = None,
    reference_stem_paths: dict | None = None,
    stem_mode: str = "grouped",
    reference_profile: dict | None = None,
    genre_hint: str | None = None,
    progress_cb=None,
) -> PipelineResult:
    """Re-run a single phase and merge it into *prior_result* in place, re-deriving
    the rollups. Every other phase is preserved byte-for-byte.

    Inputs for the re-run come from the stored result: the prior ``phases`` list is
    rebuilt into a ``phase_data`` map (ok phases only) so dependent phases (3/5/6/7)
    get phase-1 output + genre without recomputing them. Phases 2–7 re-convert the
    audio to WAV; phase 8 re-parses the ``.als``. No cascade — re-running phase N
    does NOT re-run its dependents; the caller (``rerun_phase_actor.py``) is
    responsible for looping this function across [2, 3, 5, 6] when a genre
    correction needs to propagate to genre-reading phases.

    ``genre_hint`` is only consulted when ``phase_num == 2`` (forwarded to
    ``phase2_genre.classify()``'s user-confirmed override); ignored otherwise.
    """
    prior_phases = list(prior_result.get("phases", []))
    phase_data: dict[int, dict] = {
        p["phase"]: p["data"] for p in prior_phases if p.get("status") == "ok"
    }

    wav_path: Path | None = None
    new_pr: PhaseResult
    try:
        if phase_num == 8:
            if progress_cb:
                progress_cb(8, "ALS Analysis", 0.0)
            t8 = time.perf_counter()
            phase8 = dict(analyze_als(als_file_path))
            phase8["duration_s"] = round(time.perf_counter() - t8, 2)
            new_pr = phase8  # type: ignore[assignment]  # analyze_als returns the PhaseResult keys
            if progress_cb:
                progress_cb(8, "ALS Analysis", 1.0)
        else:
            # Phase 7 scores the stored Phase-1 structure and never opens the
            # audio, so it needs no WAV. Skipping the decode makes resolving a
            # deferred arrangement instant and independent of the source file
            # still being on disk (in prod it is only fetched during Phase B).
            if phase_num != 7:
                wav_path = to_wav(file_path)
            new_pr = run_single_phase(
                phase_num,
                wav_path=wav_path,
                phase_data=phase_data,
                reference_path=reference_path,
                als_file_path=als_file_path,
                stem_paths=stem_paths,
                reference_stem_paths=reference_stem_paths,
                genre_hint=genre_hint,
                stem_mode=stem_mode,
                reference_profile=reference_profile,
                progress_cb=progress_cb,
            )

        # Replace the existing entry for this phase (append if it wasn't present).
        replaced = False
        for i, p in enumerate(prior_phases):
            if p.get("phase") == phase_num:
                prior_phases[i] = new_pr
                replaced = True
                break
        if not replaced:
            prior_phases.append(new_pr)

        if new_pr["status"] == "ok":
            phase_data[phase_num] = new_pr["data"]
        else:
            phase_data.pop(phase_num, None)

        return finalize_result(phase_data, prior_phases, str(file_path))
    finally:
        if wav_path is not None and os.path.exists(wav_path):
            try:
                os.unlink(wav_path)
            except OSError:
                logger.warning("Could not delete temp WAV: %s", wav_path)


def detect_structure_and_rescore(
    file_path: str,
    prior_result: PipelineResult | dict,
    *,
    use_gpu: bool | None = None,
    progress_cb=None,
) -> PipelineResult:
    """Run allin1 structure detection, fold it into *prior_result*'s Phase 1,
    then re-score Phase 7 and re-derive the rollups.

    This is the background half of deferred structure detection: the main run
    used ``defer_structure=True`` (Phase 1 emitted a "deferred" placeholder); a
    worker later calls this to fill it in. Patches the Phase-1 ``structure``
    sub-dict in place, then delegates to :func:`rerun_single_phase` for Phase 7
    so every other phase is preserved byte-for-byte.

    This never raises for a detector problem — it resolves the deferred state
    one way or the other, and says WHY:

    * detector not installed (:class:`Allin1Unavailable`) → ``unavailable``;
    * track longer than ``ALLIN1_MAX_SECONDS`` → ``failed`` / ``too_long``
      (the container is never started);
    * OOM-killed → ``failed`` / ``out_of_memory``; timed out → ``failed`` /
      ``timeout``; anything else → ``failed`` / ``error``.

    A crashed detector is NOT reported as ``unavailable``: that reads to the
    user as "your track has no clear structure", which is untrue.
    """
    from audio_analysis.structure.docker_allin1 import (
        Allin1OutOfMemory,
        Allin1Timeout,
        Allin1Unavailable,
        DockerAllin1,
        structure_dict_from_result,
    )

    if progress_cb:
        progress_cb(7, "Arrangement", 0.0)

    duration_s = _prior_duration_seconds(prior_result)
    max_seconds = _structure_max_seconds()
    if max_seconds > 0 and duration_s > max_seconds:
        logger.warning(
            "Deferred structure detection skipped: track is %.0fs, limit %ds "
            "(ALLIN1_MAX_SECONDS)", duration_s, max_seconds,
        )
        return resolve_structure(
            prior_result, _failed_structure("too_long"),
            file_path=file_path, progress_cb=progress_cb,
        )

    # Arm order matters: OOM and timeout are RuntimeError subclasses.
    try:
        result = DockerAllin1(use_gpu=use_gpu).analyze(file_path)
        structure = structure_dict_from_result(result)
    except Allin1Unavailable as exc:
        logger.warning("Deferred structure detection unavailable: %s", exc)
        structure = {"available": False, "reason": str(exc), "segments": [], "beats": []}
    except Allin1OutOfMemory as exc:
        logger.warning("Deferred structure detection failed: %s", exc)
        structure = _failed_structure("out_of_memory")
    except Allin1Timeout as exc:
        logger.warning("Deferred structure detection failed: %s", exc)
        structure = _failed_structure("timeout")
    except Exception as exc:  # noqa: BLE001 — resolve deferred state; don't crash the job
        # The raw exception goes to the log only: `reason` is stored in the
        # report and must never carry exception text or a filesystem path.
        logger.warning("Deferred structure detection failed: %s", exc)
        structure = _failed_structure("error")

    return resolve_structure(
        prior_result, structure, file_path=file_path, progress_cb=progress_cb,
    )


# Fixed, user-safe sentences per failure code (stored in the report).
STRUCTURE_FAILURE_REASONS = {
    "out_of_memory": "structure detection ran out of memory",
    "timeout": "structure detection timed out",
    "too_long": "track is too long for structure detection on this server",
    "error": "structure detection did not finish",
}

STRUCTURE_DISABLED_REASON = "structure detection is not enabled on this server"


def _failed_structure(error_code: str) -> dict:
    return {
        "available": False,
        "reason": STRUCTURE_FAILURE_REASONS[error_code],
        "error_code": error_code,
        "segments": [],
        "beats": [],
    }


def _structure_max_seconds() -> int:
    """``ALLIN1_MAX_SECONDS`` — tracks longer than this skip structure
    detection (it would burn minutes of batch-pool time and then run out of
    memory). ``0``/unset/malformed = no limit."""
    raw = os.getenv("ALLIN1_MAX_SECONDS", "").strip()
    try:
        return max(0, int(raw)) if raw else 0
    except ValueError:
        return 0


def _prior_duration_seconds(prior_result: PipelineResult | dict) -> float:
    for p in prior_result.get("phases", []) or []:
        if p.get("phase") == 1 and isinstance(p.get("data"), dict):
            try:
                return float(p["data"].get("duration_seconds") or 0.0)
            except (TypeError, ValueError):
                return 0.0
    return 0.0


def resolve_structure(
    prior_result: PipelineResult | dict,
    structure: dict,
    *,
    file_path: str | None = None,
    progress_cb=None,
) -> PipelineResult:
    """Fold *structure* into *prior_result*'s Phase 1, re-score Phase 7 and
    re-derive the rollups. Needs no audio (Phase 7 reads only stored data)."""
    patched = dict(prior_result)
    phases = [dict(p) for p in patched.get("phases", [])]
    for p in phases:
        if p.get("phase") == 1 and isinstance(p.get("data"), dict):
            p["data"] = {**p["data"], "structure": structure}
            break
    patched["phases"] = phases
    path = file_path if file_path is not None else str(prior_result.get("file_path", ""))
    return rerun_single_phase(7, path, patched, progress_cb=progress_cb)


def mark_structure_unavailable(
    prior_result: PipelineResult | dict,
    reason: str = STRUCTURE_DISABLED_REASON,
) -> PipelineResult:
    """Settle a deferred arrangement as ``unavailable`` without running the
    detector — for hosts where structure detection is switched off. The caller
    uses this INSTEAD of enqueuing the background job, so Phase 7 is never
    left ``pending`` with nothing coming to resolve it."""
    return resolve_structure(
        prior_result,
        {"available": False, "reason": reason, "segments": [], "beats": []},
    )


def _score_to_grade(score: float) -> str:
    if score >= 90:
        return "A"
    if score >= 80:
        return "B"
    if score >= 70:
        return "C"
    if score >= 60:
        return "D"
    return "F"


def _extract_fixes(phase_data: dict) -> list[str]:
    fixes: list[str] = []

    # Priority 0: mix-translation fixes from phase 9 (mono collapse, weak bass
    # translation, headphone fatigue). These are playback-failure issues, so they
    # outrank arrangement nits — cap at 2 to leave room for other categories.
    fixes.extend(translation_fixes(phase_data.get(9))[:2])

    # Priority 1: arrangement fixes from phase 7
    arr = phase_data.get(7, {})
    # Prefer new ArrangementScore "suggestions" key; fall back to legacy "fixes".
    fixes.extend(arr.get("suggestions", arr.get("fixes", []))[:3])

    # Priority 2: stem clash descriptions from phase 4
    if len(fixes) < 3 and phase_data.get(4, {}).get("clashes"):
        clashes = phase_data[4]["clashes"]
        for c in clashes[:2]:
            fixes.append(
                f"EQ clash between {c.get('stems', 'stems')}: reduce "
                f"{c.get('frequency_range', 'overlapping frequencies')}"
            )

    # Pad to exactly 3 items
    while len(fixes) < 3:
        fixes.append("Optimize mix levels for streaming targets")

    return fixes[:3]
