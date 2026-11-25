"""Shared harness for the Arrange actor tests.

* ``db``  — an in-memory sqlite database built from the REAL ORM (shared
  models + models_arrange), wired into every module that opens sessions. No
  Postgres (the suite-root conftest forces a dead DATABASE_URL on purpose).
* ``fake_aa`` — a tiny stand-in for ``audio_analysis.arrange`` over a toy song
  map. The actors are thin orchestrators of that package (its DSP + rules have
  their own suite in components/analysis/tests/arrange), so swapping it here
  isolates the orchestration — status flow, retries, persistence, storage.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import aimusic_shared.models_arrange  # noqa: F401 — registers the arrange tables
from aimusic_shared.models import Analysis, AnalysisJob, Base, Song, SongVersion, User
from aimusic_shared.models_arrange import ArrangeMessage, ArrangePrep, Arrangement

T0 = datetime(2026, 11, 24, 12, 0, 0, tzinfo=timezone.utc)

BAR_S = 60.0 / 138.0 * 4


def toy_song_map(**song_overrides) -> dict:
    sections = [
        ("A", "intro", 0, 16, 0.3, 0.8), ("B", "drop", 16, 16, 0.75, 0.9),
        ("C", "breakdown", 32, 16, 0.2, 0.0), ("D", "drop", 48, 32, 0.95, 1.0),
        ("E", "outro", 80, 16, 0.3, 0.8),
    ]
    song = {"tempo": 138.0, "downbeat_s": 0.25, "bars": 96, "bar_s": BAR_S,
            "seconds": 96 * BAR_S, "key": "A min", "genre": "trance", "is_trance": True,
            "kick_agreement": 0.9, "cycle_bars": 8, "cycle_source": "detected", "unit_bars": 8,
            "cut_mode": "full", "capability": "mix_only", "stem_count": 0, "track_count": 0,
            "edit_scope": "sections", **song_overrides}
    return {
        "prep_version": 1, "song": song,
        "sections": [{"id": i, "label": i, "kind_guess": k, "start_bar": s, "bars": b,
                      "energy": e, "drums": d, "lufs": -10.0, "alike": [], "best": False,
                      "locked": False} for i, k, s, b, e, d in sections],
        "energy_bars": [0.5] * 96, "harmonic_bars": [0.1] * 96,
        "boundaries": {"used": "novelty", "novelty": [0, 16, 32, 48, 80], "loudness": [],
                       "user": None},
        "checks": [{"id": "dj_outro", "tone": "yellow", "name": "DJ outro", "value": "16 bars",
                    "note": "short", "approx": False, "fix_request": "make the outro 32 bars"}],
        "version_diff": [],
    }


class OrderError(ValueError):
    pass


def make_fake_aa(*, breaks=None) -> SimpleNamespace:
    """``breaks(order) -> list[finding]`` decides which hard rules an order breaks."""
    calls: dict[str, list] = {"prepare": [], "render": []}

    def _sections(song_map):
        return {s["id"]: s for s in song_map["sections"]}

    def normalize_order(song_map, order):
        if not order:
            raise OrderError("The order is empty — pick at least one section.")
        secs, unit, out = _sections(song_map), song_map["song"]["unit_bars"], []
        for item in order:
            sec = secs.get(item.get("section"))
            if sec is None:
                raise OrderError(f"Unknown section {item.get('section')!r}.")
            off, bars = int(item.get("offset", 0)), int(item.get("bars", sec["bars"]))
            if off % unit or bars % unit:
                raise OrderError(f"Offsets and lengths must be multiples of {unit} bars "
                                 f"(got offset {off}, bars {bars}).")
            if off + bars > sec["bars"]:
                raise OrderError(f"Section {sec['id']} has only {sec['bars']} bars.")
            out.append({**item, "offset": off, "bars": bars})
        return out

    def build_cut_list(song_map, order, join_overrides=None):
        secs, pieces, dst = _sections(song_map), [], 0
        for item in normalize_order(song_map, order):
            pieces.append({"section": item["section"],
                           "src_bar": secs[item["section"]]["start_bar"] + item["offset"],
                           "bars": item["bars"], "dst_bar": dst})
            dst += item["bars"]
        joins = [{"at_dst_bar": p["dst_bar"], "crossfade_ms": 20, "tail_beats": 1.0,
                  "tail_gain_db": -3.0, "reverse_swell": False} for p in pieces[1:]]
        return {"pieces": pieces, "joins": joins, "total_bars": dst,
                "seconds": round(dst * BAR_S, 3)}

    def new_breaks(song_map, order, *, target_seconds=None):
        return list(breaks(order)) if breaks else []

    def check_rules(song_map, order, *, target_seconds=None):
        return new_breaks(song_map, order, target_seconds=target_seconds) + [
            {"rule": "dj_intro", "kind": "soft", "section": "A",
             "message": "intro is under 32 bars", "numbers": {"bars": 16}}]

    def proposal_stats(song_map, cut_list):
        return {"old_bars": song_map["song"]["bars"], "new_bars": cut_list["total_bars"],
                "old_seconds": song_map["song"]["seconds"], "new_seconds": cut_list["seconds"],
                "sections_changed": 1}

    def apply_overlay(song_map, user_edits):
        return song_map

    def prepare_song_map(audio_path, **kwargs):
        calls["prepare"].append({"audio_path": audio_path, **kwargs})
        return toy_song_map()

    def render_cut_list(audio_path, song_map, cut_list, out_path):
        import numpy as np
        import soundfile as sf

        calls["render"].append({"audio_path": audio_path, "cut_list": cut_list,
                                "out_path": out_path})
        sf.write(out_path, np.zeros((441, 2), dtype="float32"), 44100, format="FLAC",
                 subtype="PCM_16")
        return {"seconds": cut_list["seconds"], "join_scores": [
            {"index": i, "at_dst_bar": j["at_dst_bar"], "raw": 0.2, "baseline": 0.1,
             "excess": 0.1, "abrupt": False, "level_db": 0.5, "centroid_oct": 0.1,
             "low_db": 0.2} for i, j in enumerate(cut_list["joins"])]}

    def daw_plan(song_map, cut_list):
        return [{"n": 1, "text": f"Arrange {cut_list['total_bars']} bars"}]

    return SimpleNamespace(
        PREP_VERSION=1, RENDER_VERSION=1, OrderError=OrderError, calls=calls,
        normalize_order=normalize_order, build_cut_list=build_cut_list, new_breaks=new_breaks,
        check_rules=check_rules, proposal_stats=proposal_stats, apply_overlay=apply_overlay,
        prepare_song_map=prepare_song_map, render_cut_list=render_cut_list, daw_plan=daw_plan,
        original_order=lambda m: [{"section": s["id"], "offset": 0, "bars": s["bars"]}
                                  for s in m["sections"]],
        section_list_text=lambda m, c: "",
    )


@pytest.fixture
def db(monkeypatch, tmp_path):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    from app import arrange_actor, arranger_actor  # noqa: F401
    from app.arrange_lib import persist

    monkeypatch.setattr(persist, "SessionFactory", factory)
    monkeypatch.setattr(arrange_actor, "SessionFactory", factory)
    monkeypatch.setattr(arrange_actor, "LOCAL_ROOT", str(tmp_path))
    monkeypatch.delenv("S3_ENDPOINT", raising=False)
    return factory


def seed_version(factory, *, version_number=1, song_id=None, user_id=None, file_path=None,
                 stem_paths=None, als_file_path=None, analysis_json=None, genre_hint=None):
    uid = user_id or uuid.uuid4()
    sid = song_id or uuid.uuid4()
    vid = uuid.uuid4()
    with factory.begin() as s:
        if s.get(User, uid) is None:
            s.add(User(id=uid, email=f"{uid}@t.test", hashed_password="x"))
        if s.get(Song, sid) is None:
            s.add(Song(id=sid, user_id=uid, name="Track", genre_hint=genre_hint))
        s.add(SongVersion(id=vid, song_id=sid, version_number=version_number,
                          file_path=file_path or f"audio/upload/{vid}/source.wav",
                          stem_paths=stem_paths, als_file_path=als_file_path))
        if analysis_json is not None:
            jid = uuid.uuid4()
            s.add(AnalysisJob(id=jid, user_id=uid, version_id=vid, status="complete"))
            s.add(Analysis(id=uuid.uuid4(), job_id=jid, user_id=uid, version_id=vid,
                           song_id=sid, final_json=analysis_json, created_at=T0))
    return SimpleNamespace(user_id=uid, song_id=sid, version_id=vid)


def seed_arrangement(factory, *, prep_status="ready", song_map=None, user_edits=None,
                     request="give me a DJ intro", mode="qa", assistant_status="pending"):
    v = seed_version(factory)
    arr_id, user_mid, asst_mid = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    with factory.begin() as s:
        s.add(ArrangePrep(song_version_id=v.version_id, status=prep_status,
                          song_map=song_map if song_map is not None else toy_song_map(),
                          user_edits=user_edits or {}, prep_version=1))
        s.add(Arrangement(id=arr_id, song_version_id=v.version_id, user_id=v.user_id))
        # Same timestamp on purpose: the BFF writes both rows in one SaveChanges.
        s.add(ArrangeMessage(id=user_mid, arrangement_id=arr_id, role="user", status="complete",
                             mode=mode, content=request, created_at=T0 + timedelta(minutes=5)))
        s.add(ArrangeMessage(id=asst_mid, arrangement_id=arr_id, role="assistant",
                             status=assistant_status, mode=mode, content="",
                             created_at=T0 + timedelta(minutes=5)))
    return SimpleNamespace(**vars(v), arrangement_id=arr_id, user_message_id=user_mid,
                           assistant_message_id=asst_mid)
