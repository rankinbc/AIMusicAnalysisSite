"""Fixtures for the arrange tests: synthetic audio (built once per session) and hand-made song maps."""
from __future__ import annotations

import copy

import numpy as np
import pytest

from tests.arrange.synth import THREE_SECTIONS, make_track, write_wav


@pytest.fixture(scope="session")
def three_wav(tmp_path_factory) -> str:
    """96 bars at 138 BPM, 44.1 kHz stereo: 32 kick+hats | 32 pad (no kick) | 32 kick+saw."""
    return write_wav(tmp_path_factory.mktemp("arrange") / "three.wav", make_track(THREE_SECTIONS))


@pytest.fixture(scope="session")
def three_map(three_wav) -> dict:
    from audio_analysis.arrange import prepare_song_map

    return prepare_song_map(three_wav, capability="mix_only", genre="trance", length_range=(360.0, 540.0))


@pytest.fixture(scope="session")
def short_wav(tmp_path_factory) -> str:
    """32 bars: 16 kick+hats | 16 kick+saw — cheap enough for extra preps."""
    return write_wav(tmp_path_factory.mktemp("arrange_short") / "short.wav",
                     make_track([(16, {"kick", "hats"}), (16, {"kick", "saw"})]))


SECTIONS = [  # (id, kind, start, bars, energy, drums, lufs)
    ("A", "intro", 0, 32, 0.40, 1.0, -16.0),
    ("B", "groove", 32, 32, 0.62, 1.0, -14.0),
    ("C", "breakdown", 64, 32, 0.30, 0.0, -18.0),
    ("D", "build", 96, 16, 0.55, 0.6, -15.0),
    ("E", "drop", 112, 32, 0.90, 1.0, -10.0),
    ("F", "breakdown", 144, 16, 0.35, 0.0, -17.0),
    ("G", "drop", 160, 32, 0.95, 1.0, -9.5),
    ("H", "outro", 192, 32, 0.45, 1.0, -15.5),
]


def build_map(sections=SECTIONS, *, unit=8, cut_mode="full", is_trance=True, bar_s=240 / 138.0,
              harmonic=None, length_range=(360.0, 540.0)) -> dict:
    n = sum(s[3] for s in sections)
    energy, rows = [], []
    for sid, kind, start, bars, e, d, lufs in sections:
        energy += [e] * bars
        rows.append({"id": sid, "label": sid, "kind_guess": kind, "start_bar": start, "bars": bars, "energy": e,
                     "drums": d, "lufs": lufs, "alike": [], "best": False, "locked": False})
    if harmonic is None:
        harmonic = [0.1] * 32 + [0.6] * (n - 64) + [0.1] * 32
    return {
        "prep_version": 1,
        "song": {"tempo": 138.0, "downbeat_s": 0.25, "bars": n, "bar_s": bar_s, "seconds": 0.25 + n * bar_s + 1,
                 "key": None, "genre": "trance" if is_trance else "house", "is_trance": is_trance,
                 "kick_agreement": 0.9, "cycle_bars": unit, "cycle_source": "detected", "unit_bars": unit,
                 "cut_mode": cut_mode, "capability": "mix_only", "stem_count": 0, "track_count": 0,
                 "edit_scope": "sections", "length_range": list(length_range) if length_range else None},
        "sections": rows,
        "energy_bars": energy,
        "harmonic_bars": harmonic,
        "boundaries": {"used": "novelty", "novelty": [s[2] for s in sections], "loudness": [0], "user": None},
        "checks": [],
        "version_diff": [],
    }


@pytest.fixture
def song_map() -> dict:
    return build_map()


@pytest.fixture
def make_map():
    return lambda *a, **k: copy.deepcopy(build_map(*a, **k))


def sine_source(seconds: float, sr: int, hz: float = 220.0, amp: float = 0.5) -> np.ndarray:
    t = np.arange(int(seconds * sr)) / sr
    y = (amp * np.sin(2 * np.pi * hz * t)).astype(np.float32)
    return np.stack([y, y])
