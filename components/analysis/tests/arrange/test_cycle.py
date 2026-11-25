import numpy as np

from audio_analysis.arrange.cycle import cycle_from_bar_chroma, find_cycle
from audio_analysis.arrange.models import Grid


def test_detects_the_8_bar_bass_cycle(three_map):
    song = three_map["song"]
    assert song["cycle_bars"] == 8
    assert song["cycle_source"] == "detected"
    assert song["unit_bars"] == 8


def test_noise_is_not_credible_and_falls_back_to_8():
    rng = np.random.default_rng(1)
    sr = 22050
    y = (rng.standard_normal(sr * 60) * 0.2).astype(np.float32)
    c = find_cycle(y, sr, Grid(tempo=138.0, downbeat_s=0.0, bars=32))
    assert c.bars == 8 and c.source == "fallback"


def test_one_bar_period_is_not_credible():
    bars = np.tile(np.eye(12)[0], (32, 1))  # the same chroma every bar → period 1
    c = cycle_from_bar_chroma(bars)
    assert c.bars == 8 and c.source == "fallback"


def test_silent_chroma_falls_back_and_user_override_wins():
    assert cycle_from_bar_chroma(np.zeros((32, 12))).source == "fallback"
    c = find_cycle(np.zeros(100), 22050, Grid(tempo=138.0, downbeat_s=0.0, bars=1), user_bars=16)
    assert (c.bars, c.source) == (16, "user")
