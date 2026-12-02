"""Unit tests for the detect_structure_job actor (merge-in-place + job lifecycle; DB + allin1 mocked)."""
import os
import uuid

import pytest

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg2://u:p@localhost/test")

from aimusic_shared.models import Analysis, AnalysisJob, SongVersion  # noqa: E402
from app import structure_actor as st  # noqa: E402


class _Job:
    def __init__(self):
        self.status = "pending"
        self.current_phase = ""
        self.phase_pct = 0.0
        self.started_at = None
        self.completed_at = None
        self.failed_at = None
        self.error_message = "prev"


class _Analysis:
    def __init__(self, version_id, final_json):
        self.version_id = version_id
        self.final_json = final_json


class _Version:
    def __init__(self, file_path="audio/upload/x/source.wav"):
        self.file_path = file_path


class _FakeSession:
    def __init__(self, registry):
        self._registry = registry

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def get(self, model, _id):
        return self._registry.get(model)


@pytest.fixture(autouse=True)
def _audio_resolves(monkeypatch, tmp_path):
    """The actor resolves audio through object_store.resolve_local (local
    first, else object storage). Default: the file is there."""
    audio = tmp_path / "source.wav"
    audio.write_bytes(b"RIFF")
    calls = []

    def fake_resolve(path_or_key, local_root):
        calls.append(path_or_key)
        return str(audio), None

    monkeypatch.setattr(st.object_store, "resolve_local", fake_resolve)
    return calls


def _registry(final_json, version=None):
    job = _Job()
    analysis = _Analysis(uuid.uuid4(), final_json)
    registry = {
        AnalysisJob: job,
        Analysis: analysis,
        SongVersion: version if version is not None else _Version(),
    }
    return registry, job, analysis


def test_detect_structure_merges_and_completes(monkeypatch):
    final = {"phases": [{"phase": 1, "status": "ok", "data": {}, "error": None}],
             "overall_score": 70.0}
    registry, job, analysis = _registry(final)
    monkeypatch.setattr(st.SessionFactory, "begin", lambda: _FakeSession(registry))

    merged = {"phases": [{"phase": 7, "status": "ok", "data": {"grade": "B"}, "error": None}],
              "overall_score": 70.0}
    monkeypatch.setattr(st, "detect_structure_and_rescore", lambda *a, **k: merged)

    st.detect_structure_job(str(uuid.uuid4()), str(uuid.uuid4()))

    assert job.status == "complete"
    assert job.phase_pct == 1.0
    assert job.error_message is None
    assert analysis.final_json == merged


def test_detect_structure_failure_marks_job_and_preserves_analysis(monkeypatch):
    final = {"phases": [], "overall_score": 70.0}
    registry, job, analysis = _registry(final)
    monkeypatch.setattr(st.SessionFactory, "begin", lambda: _FakeSession(registry))

    def boom(*_a, **_k):
        raise RuntimeError("kaboom")

    monkeypatch.setattr(st, "detect_structure_and_rescore", boom)

    with pytest.raises(RuntimeError):
        st.detect_structure_job(str(uuid.uuid4()), str(uuid.uuid4()))

    assert job.status == "failed"
    assert job.error_message and "kaboom" in job.error_message
    assert analysis.final_json == final  # report not corrupted


def test_detect_structure_failure_writes_arrangement_failed(monkeypatch):
    # E5.1 — a crash must flip the report's still-'pending' Phase 7 to 'failed'
    # so the frontend's arrangement poll terminates on an honest state.
    final = {"phases": [{"phase": 7, "status": "ok",
                         "data": {"arrangement_status": "pending"}, "error": None}],
             "overall_score": 70.0}
    registry, job, analysis = _registry(final)
    monkeypatch.setattr(st.SessionFactory, "begin", lambda: _FakeSession(registry))

    def boom(*_a, **_k):
        raise RuntimeError("kaboom")

    monkeypatch.setattr(st, "detect_structure_and_rescore", boom)

    with pytest.raises(RuntimeError):
        st.detect_structure_job(str(uuid.uuid4()), str(uuid.uuid4()))

    assert job.status == "failed"
    p7 = analysis.final_json["phases"][0]["data"]
    assert p7["arrangement_status"] == "failed"
    # A fixed sentence + a code — never the exception text (the browser
    # renders this report; prod once showed users a raw ENOENT path).
    assert p7["arrangement_error_code"] == "error"
    assert p7["arrangement_error"] == "structure detection did not finish"
    assert "kaboom" not in str(analysis.final_json)
    assert "kaboom" in job.error_message  # raw text stays on the job row


def test_detect_structure_failure_never_clobbers_scored_phase7(monkeypatch):
    # Idempotence: only a still-'pending' status is flipped — a completed
    # rerun's scored Phase 7 must survive a later retry's crash untouched.
    final = {"phases": [{"phase": 7, "status": "ok",
                         "data": {"arrangement_status": "scored", "grade": "A"},
                         "error": None}],
             "overall_score": 70.0}
    registry, job, analysis = _registry(final)
    monkeypatch.setattr(st.SessionFactory, "begin", lambda: _FakeSession(registry))

    def boom(*_a, **_k):
        raise RuntimeError("kaboom")

    monkeypatch.setattr(st, "detect_structure_and_rescore", boom)

    with pytest.raises(RuntimeError):
        st.detect_structure_job(str(uuid.uuid4()), str(uuid.uuid4()))

    p7 = analysis.final_json["phases"][0]["data"]
    assert p7["arrangement_status"] == "scored"
    assert "arrangement_error" not in p7


def test_detect_structure_missing_job_is_noop(monkeypatch):
    # Stale/orphaned message: the structure-job row doesn't exist. Should no-op
    # (not raise → no pointless retries) and never run allin1.
    registry = {}  # _FakeSession.get returns None for every model
    monkeypatch.setattr(st.SessionFactory, "begin", lambda: _FakeSession(registry))

    def must_not_run(*_a, **_k):
        raise AssertionError("should not run allin1 for a missing structure job")

    monkeypatch.setattr(st, "detect_structure_and_rescore", must_not_run)

    st.detect_structure_job(str(uuid.uuid4()), str(uuid.uuid4()))  # no raise


def test_detect_structure_no_audio_marks_failed_without_running(monkeypatch):
    final = {"phases": [], "overall_score": 70.0}
    registry, job, analysis = _registry(final, version=_Version(file_path=None))
    monkeypatch.setattr(st.SessionFactory, "begin", lambda: _FakeSession(registry))

    def must_not_run(*_a, **_k):
        raise AssertionError("should not run allin1 without source audio")

    monkeypatch.setattr(st, "detect_structure_and_rescore", must_not_run)

    st.detect_structure_job(str(uuid.uuid4()), str(uuid.uuid4()))  # no raise

    assert job.status == "failed"
    assert "Source audio missing" in (job.error_message or "")


# ── PRPs/structure-detection-background-ux Task A ──────────────────────────

_PENDING = {"phases": [{"phase": 7, "status": "ok",
                        "data": {"arrangement_status": "pending"}, "error": None}],
            "overall_score": 70.0}


def test_audio_is_resolved_through_object_storage_and_temp_is_cleaned(monkeypatch, tmp_path):
    # Prod audio lives in R2: the actor must fetch it like analyze_audio_job
    # does, hand the FETCHED path to the detector, and delete the temp after.
    registry, job, analysis = _registry(dict(_PENDING), version=_Version("audio/u/v/source.flac"))
    monkeypatch.setattr(st.SessionFactory, "begin", lambda: _FakeSession(registry))
    fetched = tmp_path / "fetched.flac"
    fetched.write_bytes(b"fLaC")
    seen = {}

    def fake_resolve(key, root):
        seen["key"] = key
        return str(fetched), fetched

    def fake_detect(path, prior, **_k):
        seen["path"] = path
        return {"phases": [], "overall_score": 70.0}

    cleaned = []
    monkeypatch.setattr(st.object_store, "resolve_local", fake_resolve)
    monkeypatch.setattr(st.object_store, "cleanup_all", lambda paths: cleaned.extend(paths))
    monkeypatch.setattr(st, "detect_structure_and_rescore", fake_detect)

    st.detect_structure_job(str(uuid.uuid4()), str(uuid.uuid4()))

    assert seen == {"key": "audio/u/v/source.flac", "path": str(fetched)}
    assert cleaned == [fetched]
    assert job.status == "complete"


def test_temp_is_cleaned_when_detection_raises(monkeypatch, tmp_path):
    registry, job, _ = _registry(dict(_PENDING))
    monkeypatch.setattr(st.SessionFactory, "begin", lambda: _FakeSession(registry))
    fetched = tmp_path / "fetched.flac"
    fetched.write_bytes(b"fLaC")
    cleaned = []
    monkeypatch.setattr(st.object_store, "resolve_local", lambda k, r: (str(fetched), fetched))
    monkeypatch.setattr(st.object_store, "cleanup_all", lambda paths: cleaned.extend(paths))

    def boom(*_a, **_k):
        raise RuntimeError("kaboom")

    monkeypatch.setattr(st, "detect_structure_and_rescore", boom)
    with pytest.raises(RuntimeError):
        st.detect_structure_job(str(uuid.uuid4()), str(uuid.uuid4()))
    assert cleaned == [fetched]


@pytest.mark.parametrize("missing", ["local", "s3"])
def test_missing_audio_is_terminal_not_retried(monkeypatch, tmp_path, missing):
    # The file is gone for good: settle the report, fail the vehicle job, and
    # do NOT raise (a raise would retry and re-fail on the same missing object).
    import copy

    registry, job, analysis = _registry(copy.deepcopy(_PENDING))
    monkeypatch.setattr(st.SessionFactory, "begin", lambda: _FakeSession(registry))

    def fake_resolve(key, root):
        if missing == "local":
            return str(tmp_path / "nope" / "source.wav"), None
        err = Exception("An error occurred (404) when calling the HeadObject operation")
        err.response = {"Error": {"Code": "404"}}
        raise err

    def must_not_run(*_a, **_k):
        raise AssertionError("detector must not run without audio")

    monkeypatch.setattr(st.object_store, "resolve_local", fake_resolve)
    monkeypatch.setattr(st, "detect_structure_and_rescore", must_not_run)

    st.detect_structure_job(str(uuid.uuid4()), str(uuid.uuid4()))  # no raise

    assert job.status == "failed"
    p7 = analysis.final_json["phases"][0]["data"]
    assert p7["arrangement_status"] == "failed"
    assert p7["arrangement_error_code"] == "error"
    assert "nope" not in p7["arrangement_error"] and "404" not in p7["arrangement_error"]


def test_no_file_path_also_settles_the_report(monkeypatch):
    import copy

    registry, job, analysis = _registry(copy.deepcopy(_PENDING), version=_Version(file_path=None))
    monkeypatch.setattr(st.SessionFactory, "begin", lambda: _FakeSession(registry))
    st.detect_structure_job(str(uuid.uuid4()), str(uuid.uuid4()))
    assert job.status == "failed"
    assert analysis.final_json["phases"][0]["data"]["arrangement_status"] == "failed"


def test_mark_arrangement_failed_never_stores_free_text(monkeypatch):
    import copy

    registry, _, analysis = _registry(copy.deepcopy(_PENDING))
    monkeypatch.setattr(st.SessionFactory, "begin", lambda: _FakeSession(registry))
    # A caller passing a message where a code belongs still stores a fixed sentence.
    st.mark_arrangement_failed(uuid.uuid4(), "[Errno 2] No such file: '/data/audio/x/source.flac'")
    p7 = analysis.final_json["phases"][0]["data"]
    assert p7["arrangement_error_code"] == "error"
    assert "/data" not in p7["arrangement_error"]


def test_give_up_hook_stores_a_code_not_the_exception(monkeypatch):
    import copy

    from app.runlog import give_up, hooks

    registry, job, analysis = _registry(copy.deepcopy(_PENDING))
    job.error_code = None
    monkeypatch.setattr(st.SessionFactory, "begin", lambda: _FakeSession(registry))
    monkeypatch.setattr(hooks.SessionFactory, "begin", lambda: _FakeSession(registry))
    hooks._structure(
        (str(uuid.uuid4()), str(uuid.uuid4())), {}, give_up.REASON_TIMED_OUT,
        TimeoutError("/data/audio/secret/source.flac"),
    )
    p7 = analysis.final_json["phases"][0]["data"]
    assert p7["arrangement_status"] == "failed"
    assert p7["arrangement_error_code"] == "timeout"
    assert "secret" not in str(analysis.final_json)
