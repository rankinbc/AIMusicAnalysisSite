import numpy as np
import pytest

from audio_analysis.arrange import boundaries as bnd
from audio_analysis.arrange.features import BarFeatures, bar_features, energy_curve
from audio_analysis.arrange.grid import find_grid
from tests.arrange.synth import make_track


def _features(layout, bass=True):
    y = make_track(layout, sr=22050, stereo=False, bass=bass)[0]
    return bar_features(y, 22050, find_grid(y, 22050))


def test_novelty_finds_the_three_sections(three_map):
    assert three_map["boundaries"]["novelty"] == [0, 32, 64]
    assert three_map["boundaries"]["used"] == "novelty"
    assert [s["start_bar"] for s in three_map["sections"]] == [0, 32, 64]
    assert [s["id"] for s in three_map["sections"]] == ["A", "B", "C"]


def test_all_boundaries_on_8_bar_lines(three_map):
    b = three_map["boundaries"]
    for starts in (b["novelty"], b["loudness"]):
        assert all(s % 8 == 0 for s in starts)


def test_kinds_and_energy(three_map):
    a, b, c = three_map["sections"]
    assert b["kind_guess"] == "breakdown" and b["drums"] < 0.5
    assert a["drums"] > 0.9 and c["drums"] > 0.9
    assert b["energy"] < a["energy"] and b["energy"] < c["energy"]
    assert all(s["lufs"] is not None for s in three_map["sections"])


@pytest.fixture(scope="module")
def flat():
    return _features([(48, {"kick", "hats", "pad"})], bass=False)


def test_flat_signal_yields_one_section(flat):
    f = flat
    starts, _ = bnd.novelty(f)
    assert starts == [0]
    assert bnd.choose(f)["starts"] == [0]


def test_user_boundaries_override(flat):
    out = bnd.choose(flat, user=[16, 0, 40, 999, 16])
    assert out["used"] == "user" and out["starts"] == [0, 16, 40] and out["user"] == [0, 16, 40]


def _fake_features(energy, kick):
    n = len(energy)
    rng = np.random.default_rng(0)
    return BarFeatures(rms=np.ones(n), rms_db=np.zeros(n), kick=np.asarray(kick, float), hats=np.ones(n),
                       hats_db=np.zeros(n), mfcc=rng.standard_normal((n, 13)), chroma=rng.random((n, 12)),
                       harmonic=np.zeros(n), energy=np.asarray(energy, float), score=np.asarray(energy, float),
                       low_db=0.0)


def test_build_is_a_short_rising_section_before_a_drop():
    energy = [0.4] * 16 + list(np.linspace(0.4, 0.65, 16)) + [0.95] * 16
    f = _fake_features(energy, [1.0] * 48)
    kinds = [s.kind_guess for s in bnd.annotate([0, 16, 32], f)]
    assert kinds == ["intro", "build", "drop"]


def test_flat_section_before_drop_is_not_a_build():
    f = _fake_features([0.4] * 16 + [0.5] * 16 + [0.95] * 16, [1.0] * 48)
    assert [s.kind_guess for s in bnd.annotate([0, 16, 32], f)][1] == "groove"


def test_section_ids_are_neutral_letters():
    ids = bnd.section_ids(28)
    assert ids[:3] == ["A", "B", "C"] and ids[25] == "Z" and ids[26:] == ["AA", "AB"]


def test_loudness_second_opinion_port():
    score = np.array([0.2] * 16 + [1.0] * 16 + [0.3] * 16 + [1.0] * 4)
    assert bnd.loudness_starts(score) == [0, 16, 32]
    assert bnd.loudness_starts(np.array([])) == [0]


@pytest.mark.parametrize("score", [np.zeros(16), np.ones(16)])
def test_energy_curve_bounds(score):
    e = energy_curve(score)
    assert e.min() >= 0.0 and e.max() <= 1.0
