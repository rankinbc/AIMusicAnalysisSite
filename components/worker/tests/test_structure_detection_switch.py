"""STRUCTURE_DETECTION_ENABLED — the on/off switch for background allin1
structure detection (PRPs/structure-detection-background-ux, Task A).

Off (the default): the analysis settles its arrangement as "unavailable" in
the SAME write as the report, enqueues nothing and creates no second
analysis_jobs row. On: Phase 7 stays "pending" and the background job is
enqueued.
"""
import os
import uuid

import pytest

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg2://u:p@localhost/test")

from aimusic_shared.models import Analysis, AnalysisJob, Song, SongVersion  # noqa: E402
from app import tasks_dramatiq as td  # noqa: E402


class _FakeSession:
    def __init__(self, registry, added):
        self._registry = registry
        self._added = added

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def get(self, model, _id):
        return self._registry.get(model)

    def add(self, obj):
        self._added.append(obj)
        self._registry.setdefault(type(obj), obj)


def _deferred_result() -> dict:
    """The shape run_pipeline(defer_structure=True) returns: Phase 1 carries
    the deferred placeholder and Phase 7 is 'pending'."""
    return {
        "file_path": "x.wav",
        "overall_score": 71.0,
        "grade": "C",
        "phases": [
            {"phase": 1, "name": "Universal", "status": "ok", "error": None,
             "data": {"bpm": 128.0, "duration_seconds": 240.0,
                      "structure": {"available": False, "deferred": True,
                                    "segments": [], "beats": []}}},
            {"phase": 3, "name": "Genre", "status": "ok", "error": None,
             "data": {"total_score": 71.0}},
            {"phase": 7, "name": "Arrangement", "status": "ok", "error": None,
             "data": {"arrangement_status": "pending", "grade": "…"}},
        ],
    }


@pytest.fixture
def run(monkeypatch, tmp_path):
    added: list = []
    enqueued: list = []

    monkeypatch.setattr(td, "run_pipeline", lambda **k: _deferred_result())
    monkeypatch.setattr(td, "LOCAL_ROOT", str(tmp_path))
    monkeypatch.setattr(td, "_try_write_artifact", lambda *a, **k: None)
    monkeypatch.setattr(td.source_validation, "validate_source", lambda _p, **_k: 240.0)
    monkeypatch.setattr(td, "render_analysis_images", lambda *a, **k: {})
    monkeypatch.setattr(td, "run_rule_engine_for_analysis", lambda aid: 0)
    monkeypatch.setattr(td, "expected_prompt_version_set", lambda: "triage@1.0.0")
    monkeypatch.setattr(td, "_enqueue_structure_detection", lambda *a, **k: enqueued.append(a))
    monkeypatch.setattr(td, "_enqueue_arrangement_prep", lambda vid: None)

    def _run(*, anon: bool = False):
        version_id, song_id, user_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
        if anon:
            job = AnalysisJob(id=uuid.uuid4(), user_id=None,
                              device_id="01HZZZZZZZZZZZZZZZZZZZZZZZ", version_id=None,
                              file_path="audio/anon/d/j/source.wav", status="pending")
            registry = {AnalysisJob: job}
        else:
            job = AnalysisJob(id=uuid.uuid4(), user_id=user_id, version_id=version_id,
                              status="pending")
            registry = {
                AnalysisJob: job,
                SongVersion: SongVersion(id=version_id, song_id=song_id, version_number=1,
                                         file_path="audio/upload/v/source.wav"),
                Song: Song(id=song_id, user_id=user_id, name="Track"),
            }
        monkeypatch.setattr(td.SessionFactory, "begin", lambda: _FakeSession(registry, added))
        td.analyze_audio_job(str(job.id))
        assert job.status == "complete"
        analysis = next(o for o in added if isinstance(o, Analysis))
        jobs = [o for o in added if isinstance(o, AnalysisJob)]
        p7 = next(p["data"] for p in analysis.final_json["phases"] if p["phase"] == 7)
        p1 = next(p["data"] for p in analysis.final_json["phases"] if p["phase"] == 1)
        return p1, p7, enqueued, jobs

    return _run


@pytest.mark.parametrize("value", [None, "", "0", "false", "off", "nope"])
def test_off_settles_unavailable_in_the_first_write_and_enqueues_nothing(run, monkeypatch, value):
    if value is None:
        monkeypatch.delenv("STRUCTURE_DETECTION_ENABLED", raising=False)
    else:
        monkeypatch.setenv("STRUCTURE_DETECTION_ENABLED", value)
    p1, p7, enqueued, jobs = run()
    assert p7["arrangement_status"] == "unavailable"
    assert "arrangement_error" not in p7 and "arrangement_error_code" not in p7
    assert p1["structure"].get("deferred") is not True
    assert enqueued == []
    assert jobs == []  # no second analysis_jobs row


@pytest.mark.parametrize("value", ["1", "true", "YES", " on "])
def test_on_leaves_pending_and_enqueues_the_background_job(run, monkeypatch, value):
    monkeypatch.setenv("STRUCTURE_DETECTION_ENABLED", value)
    _, p7, enqueued, _ = run()
    assert p7["arrangement_status"] == "pending"
    assert len(enqueued) == 1


def test_anon_job_is_settled_even_with_the_switch_on(run, monkeypatch):
    # Anon jobs never get the follow-up job, so nothing would ever resolve a
    # pending arrangement for them.
    monkeypatch.setenv("STRUCTURE_DETECTION_ENABLED", "1")
    _, p7, enqueued, _ = run(anon=True)
    assert p7["arrangement_status"] == "unavailable"
    assert enqueued == []


def test_a_failed_enqueue_settles_the_arrangement(run, monkeypatch):
    monkeypatch.setenv("STRUCTURE_DETECTION_ENABLED", "1")
    settled = []

    def boom(*_a, **_k):
        raise RuntimeError("redis down")

    from app import structure_actor

    monkeypatch.setattr(td, "_enqueue_structure_detection", boom)
    monkeypatch.setattr(structure_actor, "mark_arrangement_failed", lambda aid: settled.append(aid))
    run()
    assert len(settled) == 1


# ── live slice: never "mapping in the background" when nothing will run ─────

def test_live_slice_settles_pending_arrangement_when_detection_is_off():
    from app.live_partial import settle_pending_arrangement

    pending = {"status": "ok", "data": {"arrangement_status": "pending", "grade": None}}
    out = settle_pending_arrangement(pending)
    assert out["data"]["arrangement_status"] == "unavailable"
    assert pending["data"]["arrangement_status"] == "pending"  # the pipeline's own result is untouched
    scored = {"status": "ok", "data": {"arrangement_status": "scored", "grade": "B"}}
    assert settle_pending_arrangement(scored) is scored
    assert settle_pending_arrangement(None) is None


def test_phase_recorder_rewrites_phase7_only_when_structure_will_not_run():
    import logging
    from contextlib import contextmanager

    from app.live_partial import make_phase_recorder

    class Job:
        partial_json = None

    def recorder(will_run):
        job = Job()

        class S:
            def get(self, *_a):
                return job

        @contextmanager
        def factory():
            yield S()

        return job, make_phase_recorder(factory, Job, "j", logging.getLogger("t"), structure_will_run=will_run)

    p7 = {"status": "ok", "data": {"arrangement_status": "pending"}}
    job, cb = recorder(False)
    cb(7, "Arrangement", p7, 0.1)
    assert job.partial_json["phases"]["7"]["data"]["arrangement_status"] == "unavailable"
    job, cb = recorder(True)
    cb(7, "Arrangement", p7, 0.1)
    assert job.partial_json["phases"]["7"]["data"]["arrangement_status"] == "pending"
