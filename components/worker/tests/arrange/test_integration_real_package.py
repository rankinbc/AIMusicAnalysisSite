"""End-to-end through the REAL ``audio_analysis.arrange`` package on a short
synthetic trance-ish file: prepare_arrangement -> song map row, then an
identity proposal through render_arrangement -> a real FLAC + DAW plan.

Slow-ish (real DSP on ~80 s of audio) but the only test that proves the worker
and the package agree on the frozen API and the jsonb shapes."""
from __future__ import annotations

import uuid

import numpy as np
import pytest
import soundfile as sf
from sqlalchemy import select

aa = pytest.importorskip("audio_analysis.arrange")
# librosa imports numba lazily — a broken numba/numpy pairing only surfaces at
# the first DSP call, so probe it up front and skip honestly instead.
pytest.importorskip("numba", reason="the librosa DSP stack (numba) cannot load here")

from aimusic_shared.models_arrange import (  # noqa: E402
    ArrangePrep,
    ArrangeProposal,
    ArrangeRender,
    Arrangement,
)
from app import arrange_actor  # noqa: E402

from .conftest import seed_version  # noqa: E402

SR = 44100
BPM = 138.0
DOWNBEAT = 0.25
BEAT = 60.0 / BPM
BARS = 48


def _synth() -> np.ndarray:
    n = int((DOWNBEAT + BARS * 4 * BEAT + 1.0) * SR)
    y = np.zeros(n, dtype=np.float64)
    t_kick = np.arange(int(0.18 * SR)) / SR
    kick = np.sin(2 * np.pi * 55 * t_kick) * np.exp(-t_kick * 22)
    rng = np.random.default_rng(7)
    hat = rng.standard_normal(int(0.03 * SR)) * np.exp(-np.arange(int(0.03 * SR)) / SR * 120)
    bass_notes = [55.0, 55.0, 65.4, 65.4, 49.0, 49.0, 58.3, 58.3]  # 8-bar cycle
    for bar in range(BARS):
        bar_start = DOWNBEAT + bar * 4 * BEAT
        section = bar // 16
        s0, s1 = int(bar_start * SR), int((bar_start + 4 * BEAT) * SR)
        tt = np.arange(s1 - s0) / SR
        y[s0:s1] += 0.12 * np.sin(2 * np.pi * bass_notes[bar % 8] * tt)
        if section == 1:  # pad only, no drums
            y[s0:s1] += 0.08 * sum(np.sin(2 * np.pi * f * tt) for f in (220.0, 261.6, 329.6))
        if section == 2:  # saw chord over the kick
            y[s0:s1] += 0.05 * sum(2 * ((tt * f) % 1.0) - 1 for f in (220.0, 277.2, 329.6))
        if section in (0, 2):
            for b in range(4):
                k0 = int((bar_start + b * BEAT) * SR)
                y[k0:k0 + kick.size] += 0.8 * kick
                h0 = int((bar_start + (b + 0.5) * BEAT) * SR)
                y[h0:h0 + hat.size] += 0.15 * hat
    y /= max(1.0, float(np.max(np.abs(y))) / 0.9)
    return np.stack([y, y * 0.98], axis=1).astype(np.float32)


@pytest.fixture
def synthetic_version(db, tmp_path):
    v = seed_version(db)
    rel = f"audio/upload/{v.version_id}/source.wav"
    (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(tmp_path / rel), _synth(), SR, subtype="PCM_16")
    return v


def test_real_prepare_then_identity_render(db, synthetic_version, tmp_path, monkeypatch):
    monkeypatch.setattr(arrange_actor, "aa", aa)
    v = synthetic_version
    arrange_actor.prepare_arrangement(str(v.version_id))
    with db() as s:
        prep = s.execute(select(ArrangePrep)).scalar_one()
    assert prep.status == "ready", prep.error
    song = prep.song_map["song"]
    assert abs(song["tempo"] - BPM) < 0.5
    assert song["capability"] == "mix_only" and song["bars"] >= 40
    assert prep.song_map["sections"] and prep.prep_version == aa.PREP_VERSION

    order = aa.original_order(prep.song_map)
    arr, pid = uuid.uuid4(), uuid.uuid4()
    with db.begin() as s:
        s.add(Arrangement(id=arr, song_version_id=v.version_id, user_id=v.user_id))
        s.add(ArrangeProposal(id=pid, arrangement_id=arr, ordinal=1, source="user_edit",
                              summary="identity", order=order, status="pending", daw_ticks=[]))
    arrange_actor.render_arrangement(str(pid))
    with db() as s:
        p = s.get(ArrangeProposal, pid)
        render = s.execute(select(ArrangeRender)).scalar_one()
    assert p.status == "ready", p.error
    assert p.cut_list["total_bars"] == sum(o["bars"] for o in order)
    assert isinstance(p.daw_plan, list) and p.stats["new_bars"] == p.cut_list["total_bars"]
    info = sf.info(str(tmp_path / render.storage_key))
    assert (info.format, info.subtype, info.samplerate, info.channels) == (
        "FLAC", "PCM_16", 44100, 2)
    assert len(render.join_scores) == len(p.cut_list["joins"])
