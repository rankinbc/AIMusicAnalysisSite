"""Give-up hooks for the three Arrange actors + the post-analysis enqueue."""
from __future__ import annotations

import uuid

from aimusic_shared.models import AnalysisJob, Song, SongVersion
from aimusic_shared.models_arrange import (
    ArrangeMessage,
    ArrangePrep,
    ArrangeProposal,
    Arrangement,
)
from app import tasks_dramatiq as td
from app.runlog import give_up, hooks  # noqa: F401 — registers the give-up hooks

from .conftest import seed_arrangement, seed_version


def test_prep_hook_fails_a_processing_prep_but_not_a_ready_one(db):
    busy, done = seed_version(db), seed_version(db)
    with db.begin() as s:
        s.add(ArrangePrep(song_version_id=busy.version_id, status="processing", user_edits={}))
        s.add(ArrangePrep(song_version_id=done.version_id, status="ready", user_edits={}))
    for v in (busy, done):
        assert give_up.run_hook("prepare_arrangement", (str(v.version_id),), {},
                                give_up.REASON_TIMED_OUT, None)
    with db() as s:
        rows = {r.song_version_id: r for r in s.query(ArrangePrep).all()}
    assert rows[busy.version_id].status == "failed"
    assert "time limit" in rows[busy.version_id].error
    assert rows[done.version_id].status == "ready"


def test_render_hook_fails_a_rendering_proposal(db):
    v = seed_version(db)
    arr, pid = uuid.uuid4(), uuid.uuid4()
    with db.begin() as s:
        s.add(Arrangement(id=arr, song_version_id=v.version_id, user_id=v.user_id))
        s.add(ArrangeProposal(id=pid, arrangement_id=arr, ordinal=1, source="arranger",
                              order=[], status="rendering", daw_ticks=[]))
    give_up.run_hook("render_arrangement", (), {"proposal_id": str(pid)},
                     give_up.REASON_WORKER_CRASHED, None)
    with db() as s:
        p = s.get(ArrangeProposal, pid)
    assert p.status == "failed" and "crashed" in p.error


def test_arranger_hook_fails_only_a_pending_message(db):
    pending = seed_arrangement(db)
    cancelled = seed_arrangement(db, assistant_status="cancelled")
    for seed in (pending, cancelled):
        give_up.run_hook("run_arranger", (str(seed.assistant_message_id),), {},
                         give_up.REASON_TIMED_OUT, None)
    with db() as s:
        a = s.get(ArrangeMessage, pending.assistant_message_id)
        b = s.get(ArrangeMessage, cancelled.assistant_message_id)
    assert (a.status, a.content) == ("failed", "Arranging is unavailable right now.")
    assert b.status == "cancelled"


# ── analyze_audio_job Phase D: enqueue the prep for versioned, user-owned jobs ──

class _FakeSession:
    def __init__(self, registry):
        self._registry = registry

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def get(self, model, _id):
        return self._registry.get(model)

    def add(self, obj):
        pass


def _run_job(monkeypatch, tmp_path, registry):
    prepped, structured = [], []
    monkeypatch.setattr(td, "run_pipeline", lambda **kw: {"phase1": {"ok": True}})
    monkeypatch.setattr(td, "LOCAL_ROOT", str(tmp_path))
    monkeypatch.setattr(td, "_try_write_artifact", lambda *a, **k: None)
    monkeypatch.setattr(td.source_validation, "validate_source", lambda _p, **_k: 120.0)
    monkeypatch.setattr(td, "render_analysis_images", lambda *a, **k: {})
    monkeypatch.setattr(td, "run_rule_engine_for_analysis", lambda _aid: 0)
    monkeypatch.setattr(td, "_enqueue_structure_detection", lambda *a: structured.append(a))
    monkeypatch.setattr(td, "_enqueue_arrangement_prep", lambda vid: prepped.append(vid))
    monkeypatch.setattr(td.SessionFactory, "begin", lambda: _FakeSession(registry))
    td.analyze_audio_job(str(registry[AnalysisJob].id))
    assert registry[AnalysisJob].status == "complete"
    return prepped, structured


def test_versioned_analysis_enqueues_the_prep(monkeypatch, tmp_path):
    vid, sid, uid = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    registry = {
        AnalysisJob: AnalysisJob(id=uuid.uuid4(), user_id=uid, version_id=vid, status="pending"),
        SongVersion: SongVersion(id=vid, song_id=sid, version_number=1,
                                 file_path="audio/upload/v/source.wav"),
        Song: Song(id=sid, user_id=uid, name="Track"),
    }
    monkeypatch.setenv("STRUCTURE_DETECTION_ENABLED", "1")
    prepped, structured = _run_job(monkeypatch, tmp_path, registry)
    assert prepped == [vid] and len(structured) == 1


def test_structure_switch_off_still_enqueues_the_prep(monkeypatch, tmp_path):
    # The switch gates allin1 only — Arrange's song map is separate and works.
    monkeypatch.delenv("STRUCTURE_DETECTION_ENABLED", raising=False)
    vid, sid, uid = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    registry = {
        AnalysisJob: AnalysisJob(id=uuid.uuid4(), user_id=uid, version_id=vid, status="pending"),
        SongVersion: SongVersion(id=vid, song_id=sid, version_number=1,
                                 file_path="audio/upload/v/source.wav"),
        Song: Song(id=sid, user_id=uid, name="Track"),
    }
    prepped, structured = _run_job(monkeypatch, tmp_path, registry)
    assert prepped == [vid] and structured == []


def test_anon_analysis_skips_the_prep(monkeypatch, tmp_path):
    job = AnalysisJob(id=uuid.uuid4(), user_id=None, device_id="01HZZZZZZZZZZZZZZZZZZZZZZZ",
                      version_id=None, file_path="audio/anon/d/j/source.wav", status="pending")
    prepped, structured = _run_job(monkeypatch, tmp_path, {AnalysisJob: job})
    assert prepped == [] and structured == []
