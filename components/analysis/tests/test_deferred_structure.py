"""Deferred (background) structure detection: the defer_structure knob and the
detect_structure_and_rescore fill-in helper."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest
import soundfile as sf

from audio_analysis import detect_structure_and_rescore, run_pipeline
from audio_analysis.phases import phase1_universal
from audio_analysis.structure.docker_allin1 import (
    Allin1Result,
    Allin1Segment,
    Allin1Unavailable,
    DockerAllin1,
)


def _wav(tmp_path: Path, secs: float = 8.0) -> Path:
    sr = 44100
    t = np.arange(int(secs * sr)) / sr
    audio = 0.3 * np.sin(2 * np.pi * 110 * t) + 0.2 * np.sin(2 * np.pi * 55 * t)
    out = tmp_path / "mix.wav"
    sf.write(out, audio.astype(np.float32), sr)
    return out


def _no_demucs():
    return patch("audio_analysis.phases.phase4_stems.get_model", return_value=None)


# ── T1: defer_structure ────────────────────────────────────────────────────

def test_phase1_defer_skips_detection(tmp_path):
    wav = _wav(tmp_path)
    # If defer worked, _detect_structure is never called — make it explode if it is.
    with patch.object(
        phase1_universal, "_detect_structure", side_effect=AssertionError("should not run")
    ):
        data = phase1_universal.analyze(wav, defer_structure=True)
    st = data["structure"]
    assert st["deferred"] is True
    assert st["available"] is False
    assert st["segments"] == []


def test_run_pipeline_defer_marks_phase7_pending(tmp_path):
    wav = _wav(tmp_path)
    with _no_demucs():
        result = run_pipeline(str(wav), defer_structure=True)
    phase7 = next(p["data"] for p in result["phases"] if p["phase"] == 7)
    assert phase7["arrangement_status"] == "pending"
    assert phase7["grade"] == "…"


# ── T2: detect_structure_and_rescore ───────────────────────────────────────

@pytest.mark.uses_docker_wrapper
def test_rescore_fills_in_structure(tmp_path):
    wav = _wav(tmp_path)
    with _no_demucs():
        prior = run_pipeline(str(wav), defer_structure=True)

    fake = Allin1Result(
        bpm=128.0,
        beats=[],
        downbeats=[],
        segments=[
            Allin1Segment("intro", 0.0, 60.0),
            Allin1Segment("drop", 60.0, 120.0),
            Allin1Segment("breakdown", 120.0, 150.0),
            Allin1Segment("outro", 150.0, 180.0),
        ],
    )
    with _no_demucs(), patch.object(DockerAllin1, "analyze", lambda self, p, **k: fake):
        merged = detect_structure_and_rescore(str(wav), prior)

    phase1 = next(p["data"] for p in merged["phases"] if p["phase"] == 1)
    phase7 = next(p["data"] for p in merged["phases"] if p["phase"] == 7)
    assert phase1["structure"]["available"] is True
    assert phase1["structure"].get("deferred") is not True
    assert phase7["arrangement_status"] == "scored"
    assert phase7["grade"] in {"A", "B", "C", "D", "F"}  # a real grade, not "…"/"N/A"


@pytest.mark.uses_docker_wrapper
def test_rescore_unavailable_is_not_assessed(tmp_path):
    wav = _wav(tmp_path)
    with _no_demucs():
        prior = run_pipeline(str(wav), defer_structure=True)

    def _boom(self, p, **k):
        raise Allin1Unavailable("image not found")

    with _no_demucs(), patch.object(DockerAllin1, "analyze", _boom):
        merged = detect_structure_and_rescore(str(wav), prior)

    phase1 = next(p["data"] for p in merged["phases"] if p["phase"] == 1)
    phase7 = next(p["data"] for p in merged["phases"] if p["phase"] == 7)
    assert phase1["structure"]["available"] is False
    assert phase1["structure"].get("deferred") is not True  # resolved, not pending
    assert phase7["arrangement_status"] == "unavailable"
    assert phase7["grade"] == "N/A"


# ── typed failures, duration guard, settle-as-unavailable ──────────────────
# (PRPs/structure-detection-background-ux — a crashed detector is "failed"
# with a code, never "unavailable", and never carries exception text.)

from audio_analysis import mark_structure_unavailable  # noqa: E402
from audio_analysis.structure.docker_allin1 import (  # noqa: E402
    Allin1OutOfMemory,
    Allin1Timeout,
)


@pytest.fixture(scope="module")
def _prior(tmp_path_factory):
    wav = _wav(tmp_path_factory.mktemp("deferred"))
    with _no_demucs():
        return str(wav), run_pipeline(str(wav), defer_structure=True)


def _phase(result, n):
    return next(p["data"] for p in result["phases"] if p["phase"] == n)


@pytest.mark.uses_docker_wrapper
@pytest.mark.parametrize(
    "exc, code",
    [
        (Allin1OutOfMemory("structure detection ran out of memory (limit 4g)"), "out_of_memory"),
        (Allin1Timeout("allin1 timed out after 1800s"), "timeout"),
        (RuntimeError("allin1 container failed (exit 1): /input/secret/path.flac"), "error"),
        (FileNotFoundError("Audio file not found: /data/audio/u/source.flac"), "error"),
    ],
)
def test_rescore_failure_is_typed_and_carries_no_exception_text(_prior, exc, code):
    wav, prior = _prior

    def _boom(self, p, **k):
        raise exc

    with patch.object(DockerAllin1, "analyze", _boom):
        merged = detect_structure_and_rescore(wav, prior)

    p7 = _phase(merged, 7)
    assert p7["arrangement_status"] == "failed"
    assert p7["arrangement_error_code"] == code
    for leaked in ("path", "source.flac", "exit 1", "4g", "1800"):
        assert leaked not in p7["arrangement_error"]
        assert leaked not in _phase(merged, 1)["structure"]["reason"]
    assert _phase(merged, 1)["structure"].get("deferred") is not True


@pytest.mark.uses_docker_wrapper
def test_rescore_unavailable_has_no_error_code(_prior):
    wav, prior = _prior

    def _boom(self, p, **k):
        raise Allin1Unavailable("image not found")

    with patch.object(DockerAllin1, "analyze", _boom):
        merged = detect_structure_and_rescore(wav, prior)
    p7 = _phase(merged, 7)
    assert p7["arrangement_status"] == "unavailable"
    assert "arrangement_error_code" not in p7
    assert "arrangement_error" not in p7


@pytest.mark.uses_docker_wrapper
def test_too_long_track_never_starts_the_container(_prior, monkeypatch):
    wav, prior = _prior
    monkeypatch.setenv("ALLIN1_MAX_SECONDS", "5")  # the synthetic track is 8 s

    def _must_not_run(self, *a, **k):
        raise AssertionError("container must not start for a too-long track")

    with patch.object(DockerAllin1, "__init__", _must_not_run), \
            patch.object(DockerAllin1, "analyze", _must_not_run):
        merged = detect_structure_and_rescore(wav, prior)
    p7 = _phase(merged, 7)
    assert p7["arrangement_status"] == "failed"
    assert p7["arrangement_error_code"] == "too_long"


@pytest.mark.uses_docker_wrapper
@pytest.mark.parametrize("limit", ["0", "", "60", "junk"])
def test_duration_guard_off_or_above_runs_the_detector(_prior, monkeypatch, limit):
    wav, prior = _prior
    monkeypatch.setenv("ALLIN1_MAX_SECONDS", limit)
    called = []

    def _unavail(self, p, **k):
        called.append(p)
        raise Allin1Unavailable("no docker")

    with patch.object(DockerAllin1, "analyze", _unavail):
        merged = detect_structure_and_rescore(wav, prior)
    assert called
    assert _phase(merged, 7)["arrangement_status"] == "unavailable"


def test_mark_structure_unavailable_settles_without_audio(_prior):
    _, prior = _prior
    # No file at all: Phase 7 re-scores from stored data only.
    gone = {**prior, "file_path": "/nonexistent/source.flac"}
    settled = mark_structure_unavailable(gone)
    p7 = _phase(settled, 7)
    assert p7["arrangement_status"] == "unavailable"
    assert "arrangement_error_code" not in p7
    assert _phase(settled, 1)["structure"].get("deferred") is not True
    assert settled["file_path"] == "/nonexistent/source.flac"
    # Everything else is untouched.
    assert settled["overall_score"] == prior["overall_score"]
    for n in (2, 3, 4, 6):
        assert _phase(settled, n) == _phase(prior, n)
