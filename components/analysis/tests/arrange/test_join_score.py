import numpy as np
import pytest

from audio_analysis.arrange import build_cut_list
from audio_analysis.arrange.join_score import _worst, measure, score_joins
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
                      "low_db", "chroma_dist"}


def test_silent_windows_do_not_produce_nan():
    d = measure(np.zeros((2, SR * 4)), SR, SR * 2, SR // 2, 100)
    assert all(np.isfinite(v) for v in d.values()) and d["raw"] == 0.0


# ── key clash + the overlap beat (render v2) ─────────────────────────────────────────────────────────────

TONES = [("A", "groove", 0, 8, 0.6, 0.0, -12.0), ("B", "groove", 8, 8, 0.6, 0.0, -12.0),
         ("C", "groove", 16, 8, 0.6, 0.0, -12.0), ("D", "groove", 24, 8, 0.6, 0.0, -12.0)]


@pytest.fixture(scope="module")
def two_notes():
    """A, B play 220 Hz (an A); C, D play 311.13 Hz (a D#). The original only ever changes note at B → C."""
    m = build_map(TONES)
    grid = Grid.from_song(m["song"])
    n = int((m["song"]["seconds"] + 2) * SR)
    t = np.arange(n) / SR
    change = int(round(grid.bar_time(16) * SR))
    mono = 0.3 * np.where(np.arange(n) < change, np.sin(2 * np.pi * 220.0 * t), np.sin(2 * np.pi * 311.13 * t))
    return m, np.stack([mono, mono]).astype(np.float32), grid


def test_same_pitch_join_has_no_key_clash(two_notes):
    m, src, grid = two_notes
    (s,) = _scores(m, src, grid, [{"section": "B"}, {"section": "A"}])
    assert s["chroma_dist"] < 0.1 and not s["abrupt"]


def test_a_pitch_jump_the_original_never_had_is_abrupt(two_notes):
    m, src, grid = two_notes
    (s,) = _scores(m, src, grid, [{"section": "A"}, {"section": "D"}])
    assert s["chroma_dist"] > 0.4 and s["abrupt"]


def test_the_overlap_beat_is_measured_when_a_join_rings_out():
    beat, at = SR // 2, SR * 2
    t = np.arange(SR * 4) / SR
    mono = 0.1 * np.sin(2 * np.pi * 1000.0 * t)
    mono[at: at + beat] += 0.6 * np.sin(2 * np.pi * 60.0 * t[at: at + beat])  # doubled lows, overlap beat only
    audio = np.stack([mono, mono])
    assert measure(audio, SR, at, beat, 100, skip=beat)["raw"] < 0.1
    assert measure(audio, SR, at, beat, 100, skip=0)["raw"] > 1.0
    assert _worst(audio, SR, at, beat, 100, beat, tailed=True)["raw"] > 1.0
    assert _worst(audio, SR, at, beat, 100, beat, tailed=False)["raw"] < 0.1
