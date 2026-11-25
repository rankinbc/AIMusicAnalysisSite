import numpy as np
import pytest

from audio_analysis.arrange import build_cut_list
from audio_analysis.arrange.join_score import measure, score_joins
from audio_analysis.arrange.models import Grid
from audio_analysis.arrange.render import render_audio
from tests.arrange.conftest import build_map
from tests.arrange.synth import make_track

SR = 22050
QUIET_LOUD = [("A", "intro", 0, 8, 0.0, 0.0, None), ("B", "intro", 8, 8, 0.0, 0.0, None),
              ("C", "drop", 16, 8, 1.0, 1.0, -8.0), ("D", "drop", 24, 8, 1.0, 1.0, -8.0)]


@pytest.fixture(scope="module")
def quiet_loud():
    src = make_track([(16, set()), (16, {"kick", "hats"})], sr=SR, bass=False)
    m = build_map(QUIET_LOUD)
    return m, src, Grid.from_song(m["song"])


def _scores(m, src, grid, order):
    cl = build_cut_list(m, order)
    out, _ = render_audio(src, SR, grid, cl)
    return score_joins(src, out, SR, m, cl)


def test_identity_join_is_not_abrupt_even_when_the_original_jumps(quiet_loud):
    m, src, grid = quiet_loud
    scores = _scores(m, src, grid, [{"section": s} for s in "ABCD"])
    into_c = scores[1]
    assert into_c["at_dst_bar"] == 16 and into_c["raw"] > 1.0  # silence → kick: a big measured change …
    assert into_c["excess"] < 0.1 and not into_c["abrupt"]   # … that the original already had


def test_loud_kick_into_silence_is_abrupt(quiet_loud):
    m, src, grid = quiet_loud
    (s,) = _scores(m, src, grid, [{"section": "C"}, {"section": "A"}])
    assert s["abrupt"] and s["level_db"] < -20 and s["baseline"] < 0.5
    assert set(s) == {"index", "at_dst_bar", "raw", "baseline", "excess", "abrupt", "level_db", "centroid_oct",
                      "low_db"}


def test_silent_windows_do_not_produce_nan():
    d = measure(np.zeros((2, SR * 4)), SR, SR * 2, SR // 2, 100)
    assert all(np.isfinite(v) for v in d.values()) and d["raw"] == 0.0
