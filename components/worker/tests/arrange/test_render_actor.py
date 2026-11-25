"""render_arrangement: FLAC on disk + render row + DAW plan; one object per proposal."""
from __future__ import annotations

import uuid
from pathlib import Path

import pytest
import soundfile as sf
from sqlalchemy import select

from aimusic_shared.models_arrange import (
    ArrangePrep,
    ArrangeProposal,
    ArrangeRender,
    Arrangement,
)
from app import arrange_actor

from .conftest import make_fake_aa, seed_version, toy_song_map

ORDER = [{"section": "A", "offset": 0, "bars": 16}, {"section": "B", "offset": 0, "bars": 16},
         {"section": "D", "offset": 0, "bars": 32}]


@pytest.fixture
def fake_aa(monkeypatch):
    aa = make_fake_aa()
    monkeypatch.setattr(arrange_actor, "aa", aa)
    return aa


@pytest.fixture
def seeded(db, tmp_path):
    def _seed(*, source="arranger", order=ORDER, with_cut_list=True, prep_status="ready",
              user_edits=None):
        v = seed_version(db)
        mix = tmp_path / f"audio/upload/{v.version_id}/source.wav"
        mix.parent.mkdir(parents=True, exist_ok=True)
        mix.write_bytes(b"RIFF")
        arr_id, pid = uuid.uuid4(), uuid.uuid4()
        song_map = toy_song_map()
        cut = make_fake_aa().build_cut_list(song_map, order) if with_cut_list else None
        with db.begin() as s:
            s.add(ArrangePrep(song_version_id=v.version_id, status=prep_status,
                              song_map=song_map, user_edits=user_edits or {}, prep_version=1))
            s.add(Arrangement(id=arr_id, song_version_id=v.version_id, user_id=v.user_id))
            s.add(ArrangeProposal(id=pid, arrangement_id=arr_id, ordinal=1, source=source,
                                  summary="", order=order, cut_list=cut, reasons=[],
                                  findings=[], status="pending", daw_ticks=[]))
        return v, pid
    return _seed


def _proposal(db, pid):
    with db() as s:
        p = s.get(ArrangeProposal, pid)
        renders = s.execute(select(ArrangeRender).where(ArrangeRender.proposal_id == pid)
                            .order_by(ArrangeRender.created_at)).scalars().all()
    return p, renders


def test_render_writes_flac_row_daw_plan_and_stats(db, fake_aa, seeded, tmp_path):
    v, pid = seeded()
    arrange_actor.render_arrangement(str(pid))
    p, renders = _proposal(db, pid)
    assert p.status == "ready" and p.error is None
    key = f"audio/arrange/{v.version_id}/{pid}/r1.flac"
    assert [r.storage_key for r in renders] == [key] and renders[0].status == "ready"
    assert renders[0].render_version == 1 and renders[0].seconds == p.cut_list["seconds"]
    assert len(renders[0].join_scores) == 2 and renders[0].join_scores[0]["abrupt"] is False
    info = sf.info(str(tmp_path / key))
    assert (info.format, info.subtype, info.samplerate, info.channels) == (
        "FLAC", "PCM_16", 44100, 2)
    assert p.daw_plan == [{"n": 1, "text": "Arrange 64 bars"}]
    assert p.stats["new_bars"] == 64
    assert fake_aa.calls["render"][0]["audio_path"].endswith("source.wav")
    assert not list(Path(tmp_path / key).parent.glob("*.part.flac"))  # temp file cleaned


def test_user_edit_with_unit_violation_fails_with_the_unit_message(db, fake_aa, seeded):
    _v, pid = seeded(source="user_edit", with_cut_list=False,
                     order=[{"section": "A", "offset": 4, "bars": 8}])
    arrange_actor.render_arrangement(str(pid))
    p, renders = _proposal(db, pid)
    assert p.status == "failed" and "multiples of 8 bars" in p.error and renders == []


def test_user_edit_builds_cut_list_and_stores_findings(db, fake_aa, seeded, monkeypatch):
    def lean_missing(order):
        return [{"rule": "lean_before_drop", "kind": "hard", "section": "D",
                 "message": "no lean section before drop 2", "numbers": {}}]
    monkeypatch.setattr(arrange_actor, "aa", make_fake_aa(breaks=lean_missing))
    _v, pid = seeded(source="user_edit", with_cut_list=False,
                     order=[{"section": "B"}, {"section": "D"}])
    arrange_actor.render_arrangement(str(pid))
    p, renders = _proposal(db, pid)
    assert p.status == "ready" and p.cut_list["total_bars"] == 48
    assert p.order == [{"section": "B", "offset": 0, "bars": 16},
                       {"section": "D", "offset": 0, "bars": 32}]
    # Manual edits may break hard rules: stored as notes, never blocked.
    assert [f["rule"] for f in p.findings][0] == "lean_before_drop"


def test_join_rerender_overrides_one_join_and_keeps_the_object(db, fake_aa, seeded, tmp_path):
    v, pid = seeded()
    arrange_actor.render_arrangement(str(pid))
    arrange_actor.render_arrangement(str(pid), 1, {"crossfadeMs": 28, "reverseSwell": True})
    p, renders = _proposal(db, pid)
    assert p.status == "ready" and len(renders) == 2
    assert p.cut_list["joins"][1]["crossfade_ms"] == 28.0
    assert p.cut_list["joins"][1]["reverse_swell"] is True
    assert p.cut_list["joins"][0]["crossfade_ms"] == 20  # untouched
    assert fake_aa.calls["render"][1]["cut_list"]["joins"][1]["crossfade_ms"] == 28.0
    assert (tmp_path / renders[1].storage_key).exists()  # same key: overwritten, not deleted


def test_bad_join_index_fails_the_proposal(db, fake_aa, seeded):
    _v, pid = seeded()
    arrange_actor.render_arrangement(str(pid), 7, {"crossfadeMs": 10})
    p, _ = _proposal(db, pid)
    assert p.status == "failed" and "join doesn't exist" in p.error


def test_new_render_version_deletes_the_previous_object(db, fake_aa, seeded, tmp_path):
    v, pid = seeded()
    arrange_actor.render_arrangement(str(pid))
    old_key = f"audio/arrange/{v.version_id}/{pid}/r1.flac"
    assert (tmp_path / old_key).exists()
    fake_aa.RENDER_VERSION = 2
    arrange_actor.render_arrangement(str(pid))
    p, renders = _proposal(db, pid)
    assert [r.render_version for r in renders] == [1, 2]
    assert not (tmp_path / old_key).exists()
    assert (tmp_path / f"audio/arrange/{v.version_id}/{pid}/r2.flac").exists()


def test_redelivery_of_a_finished_render_is_a_noop(db, fake_aa, seeded):
    _v, pid = seeded()
    arrange_actor.render_arrangement(str(pid))
    arrange_actor.render_arrangement(str(pid))
    _p, renders = _proposal(db, pid)
    assert len(renders) == 1 and len(fake_aa.calls["render"]) == 1


def test_prep_not_ready_fails_the_proposal(db, fake_aa, seeded):
    _v, pid = seeded(prep_status="processing")
    arrange_actor.render_arrangement(str(pid))
    p, _ = _proposal(db, pid)
    assert p.status == "failed" and "isn't ready" in p.error


def test_render_exception_fails_the_proposal(db, fake_aa, seeded, monkeypatch):
    _v, pid = seeded()

    def boom(*_a, **_k):
        raise RuntimeError("decoder exploded")

    monkeypatch.setattr(fake_aa, "render_cut_list", boom)
    arrange_actor.render_arrangement(str(pid))
    p, renders = _proposal(db, pid)
    assert p.status == "failed" and "RuntimeError" in p.error and renders == []


def test_join_setting_normalization_accepts_both_casings():
    assert arrange_actor.normalize_join_settings(
        {"crossfadeMs": 15, "tail_beats": 2, "tailGainDb": -6, "reverse_swell": 0, "junk": 1}
    ) == {"crossfade_ms": 15.0, "tail_beats": 2.0, "tail_gain_db": -6.0, "reverse_swell": False}
