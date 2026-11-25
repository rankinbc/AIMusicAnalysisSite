"""prepare_arrangement: one song map per version, 3-phase, idempotent rows."""
from __future__ import annotations

import math
import uuid

import pytest
from sqlalchemy import select

from aimusic_shared.models_arrange import ArrangePrep
from app import arrange_actor

from .conftest import make_fake_aa, seed_version, toy_song_map

FINAL_JSON = {"phases": [
    {"phase": 1, "data": {"detected_key": "A", "key_estimate": {
        "key": "A", "mode": "minor", "confidence": 0.8}}},
    {"phase": 2, "data": {"genre": "trance"}},
    {"phase": 8, "data": {"tracks": [{"name": "Kick"}, {"name": "Bass"}, {"name": "Lead"}]}},
]}


@pytest.fixture
def fake_aa(monkeypatch):
    aa = make_fake_aa()
    monkeypatch.setattr(arrange_actor, "aa", aa)
    return aa


def _write_mix(tmp_root, rel):
    p = tmp_root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"RIFF")
    return p


def _prep(factory, vid):
    with factory() as s:
        return s.execute(select(ArrangePrep).where(ArrangePrep.song_version_id == vid)).scalar_one()


def test_ready_row_created_with_song_map_and_analysis_facts(db, fake_aa, tmp_path):
    v = seed_version(db, analysis_json=FINAL_JSON, stem_paths={"drums": ["a.wav", "b.wav"]},
                     als_file_path="als/x.als")
    _write_mix(tmp_path, f"audio/upload/{v.version_id}/source.wav")
    arrange_actor.prepare_arrangement(str(v.version_id))

    prep = _prep(db, v.version_id)
    assert prep.status == "ready" and prep.error is None and prep.prep_version == 1
    assert prep.song_map["song"]["tempo"] == 138.0
    kw = fake_aa.calls["prepare"][0]
    assert kw["audio_path"].endswith("source.wav")
    assert (kw["capability"], kw["stem_count"], kw["track_count"]) == ("als_stems", 2, 3)
    assert (kw["key"], kw["genre"]) == ("A min", "trance")
    assert kw["length_range"] == (360.0, 540.0)  # genre_config trance profile
    assert kw["previous_map"] is None and kw["user_edits"] is None


def test_previous_versions_ready_map_feeds_the_version_diff(db, fake_aa, tmp_path):
    v1 = seed_version(db)
    with db.begin() as s:
        s.add(ArrangePrep(song_version_id=v1.version_id, status="ready", song_map={"v": 1},
                          user_edits={}, prep_version=1))
    v2 = seed_version(db, version_number=2, song_id=v1.song_id, user_id=v1.user_id)
    _write_mix(tmp_path, f"audio/upload/{v2.version_id}/source.wav")
    arrange_actor.prepare_arrangement(str(v2.version_id))
    assert fake_aa.calls["prepare"][0]["previous_map"] == {"v": 1}
    assert fake_aa.calls["prepare"][0]["capability"] == "mix_only"


def test_missing_mix_file_fails_the_prep(db, fake_aa):
    v = seed_version(db)
    arrange_actor.prepare_arrangement(str(v.version_id))
    prep = _prep(db, v.version_id)
    assert prep.status == "failed" and prep.error == arrange_actor.MISSING_MIX
    assert fake_aa.calls["prepare"] == []


def test_too_short_audio_value_error_is_the_user_message(db, fake_aa, tmp_path, monkeypatch):
    v = seed_version(db)
    _write_mix(tmp_path, f"audio/upload/{v.version_id}/source.wav")

    def short(_path, **_kw):
        raise ValueError("This mix is shorter than 16 bars.")

    monkeypatch.setattr(fake_aa, "prepare_song_map", short)
    arrange_actor.prepare_arrangement(str(v.version_id))
    prep = _prep(db, v.version_id)
    assert (prep.status, prep.error) == ("failed", "This mix is shorter than 16 bars.")


def test_user_edits_are_passed_and_nan_is_stored_as_null(db, fake_aa, tmp_path, monkeypatch):
    v = seed_version(db)
    _write_mix(tmp_path, f"audio/upload/{v.version_id}/source.wav")
    edits = {"boundaries": [0, 32], "grid": {"tempo": 138.0, "downbeat_s": 0.25}}
    with db.begin() as s:
        s.add(ArrangePrep(song_version_id=v.version_id, status="pending", user_edits=edits,
                          prep_version=0))

    def with_nan(_path, **_kw):
        m = toy_song_map()
        m["sections"][0]["lufs"] = math.nan
        return m

    seen = []
    monkeypatch.setattr(fake_aa, "prepare_song_map",
                        lambda p, **kw: seen.append(kw) or with_nan(p, **kw))
    arrange_actor.prepare_arrangement(str(v.version_id))
    prep = _prep(db, v.version_id)
    assert seen[0]["user_edits"] == edits
    assert prep.status == "ready" and prep.song_map["sections"][0]["lufs"] is None


def test_edit_landing_mid_prep_keeps_the_row_pending(db, fake_aa, tmp_path, monkeypatch):
    v = seed_version(db)
    _write_mix(tmp_path, f"audio/upload/{v.version_id}/source.wav")

    def user_edits_meanwhile(_path, **_kw):
        with db.begin() as s:
            row = s.execute(select(ArrangePrep).where(
                ArrangePrep.song_version_id == v.version_id)).scalar_one()
            row.user_edits = {"boundaries": [0, 48]}
            row.status = "pending"
        return toy_song_map()

    monkeypatch.setattr(fake_aa, "prepare_song_map", user_edits_meanwhile)
    arrange_actor.prepare_arrangement(str(v.version_id))
    prep = _prep(db, v.version_id)
    assert prep.status == "pending" and prep.song_map is not None


def test_unknown_version_is_a_noop(db, fake_aa):
    arrange_actor.prepare_arrangement(str(uuid.uuid4()))
    with db() as s:
        assert s.execute(select(ArrangePrep)).first() is None


def test_enqueue_prepare_creates_a_pending_row_once(db, monkeypatch):
    sent = []
    monkeypatch.setattr(arrange_actor.prepare_arrangement, "send", lambda *a: sent.append(a))
    v = seed_version(db)
    arrange_actor.enqueue_prepare(v.version_id)
    arrange_actor.enqueue_prepare(v.version_id)
    with db() as s:
        rows = s.execute(select(ArrangePrep)).scalars().all()
    assert [r.status for r in rows] == ["pending"]
    assert sent == [(str(v.version_id),), (str(v.version_id),)]


HALF_TIME_JSON = {"phases": [{"phase": 2, "data": {"genre": "other", "confidence": 0.5}}]}


def test_song_genre_hint_beats_a_half_time_other_guess(db, fake_aa, tmp_path):
    """Analyses from before the hint reached phase 2 read 'other' for half-time trance."""
    v = seed_version(db, analysis_json=HALF_TIME_JSON, genre_hint="Uplifting Trance")
    _write_mix(tmp_path, f"audio/upload/{v.version_id}/source.wav")
    arrange_actor.prepare_arrangement(str(v.version_id))
    kw = fake_aa.calls["prepare"][0]
    assert kw["genre"] == "trance" and kw["length_range"] == (360.0, 540.0)


def test_genre_correction_beats_the_upload_hint(db, fake_aa, tmp_path):
    corrected = {"phases": [{"phase": 2, "data": {"genre": "techno", "confidence": 1.0}}]}
    v = seed_version(db, analysis_json=corrected, genre_hint="Trance")
    _write_mix(tmp_path, f"audio/upload/{v.version_id}/source.wav")
    arrange_actor.prepare_arrangement(str(v.version_id))
    assert fake_aa.calls["prepare"][0]["genre"] == "techno"


def test_unknown_hint_keeps_the_detected_genre(db, fake_aa, tmp_path):
    v = seed_version(db, analysis_json=HALF_TIME_JSON, genre_hint="Lo-fi")
    _write_mix(tmp_path, f"audio/upload/{v.version_id}/source.wav")
    arrange_actor.prepare_arrangement(str(v.version_id))
    assert fake_aa.calls["prepare"][0]["genre"] == "other"
