import numpy as np
import pytest

from audio_analysis.arrange.grid import coarse_tempo, find_grid
from tests.arrange.synth import BPM, DOWNBEAT_S, make_track


@pytest.fixture(scope="module")
def mono16():
    return make_track([(16, {"kick", "hats"})], sr=22050, stereo=False)[0]


def test_tempo_and_downbeat_from_the_kick_fit(three_map):
    song = three_map["song"]
    assert abs(song["tempo"] - BPM) <= 0.05
    assert abs(song["downbeat_s"] - DOWNBEAT_S) <= 0.010
    assert song["bars"] == 96
    assert song["kick_agreement"] > 0.5


def test_silent_input_returns_a_default_grid_without_raising():
    g = find_grid(np.zeros(22050), 22050)
    assert g.bars == 1 and g.kick_agreement == 0.0 and g.tempo > 0


def test_tempo_override_is_respected(mono16):
    g = find_grid(mono16, 22050, tempo=140.0)
    assert g.tempo == pytest.approx(140.0, abs=1e-3)


def test_downbeat_override_is_respected(mono16):
    g = find_grid(mono16, 22050, downbeat_s=0.5)
    assert g.downbeat_s == pytest.approx(0.5)
    assert abs(g.tempo - BPM) <= 0.05


def test_coarse_tempo_degenerate_envelope_falls_back():
    assert coarse_tempo(np.zeros(4), 22050) == 132.0
