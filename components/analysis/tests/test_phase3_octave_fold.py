"""Phase 3 tempo adherence folds half/double-time beat-tracker reads once the genre is known."""
from __future__ import annotations

import pytest

from audio_analysis.phases.phase3_genre_specific import _trance_score, octave_fold

BANDS = {"sub_bass": -20.0, "bass": -22.0, "low_mid": -30.0, "mid": -32.0, "presence": -40.0, "air": -50.0}


@pytest.mark.parametrize("bpm, expected", [
    (68.9, 137.8),    # half-time read of a 138 trance track
    (276.0, 138.0),   # double-time read
    (138.0, 138.0),   # already in range
    (100.0, 100.0),   # neither octave lands in range: left alone
    (0.0, 0.0),
])
def test_octave_fold_into_the_trance_range(bpm, expected):
    assert octave_fold(bpm, 130.0, 150.0) == pytest.approx(expected)


def test_half_time_trance_scores_full_tempo_adherence_and_no_bpm_note():
    r = _trance_score(BANDS, 0.6, 68.9)
    assert r["sub_scores"]["bpm_adherence"] == 100.0
    assert not any("BPM" in n for n in r["notes"])


def test_genuinely_off_tempo_trance_still_gets_the_note():
    r = _trance_score(BANDS, 0.6, 100.0)
    assert r["sub_scores"]["bpm_adherence"] < 70.0
    assert any("BPM 100.0" in n for n in r["notes"])


def test_phase6_gap_folds_a_half_time_tempo_into_the_profile_range():
    from audio_analysis.phases.phase6_gap import _analyze_with_profile

    profile = {"track_count": 10, "feature_statistics": {"tempo": {
        "mean": 138.0, "std": 3.0, "p10": 134.0, "p90": 142.0, "acceptable_range": [132.0, 145.0]}}}
    out = _analyze_with_profile(profile, {"bpm": 68.9, "stereo_correlation": 0.5})
    gap = out["gaps"]["bpm"]
    assert gap["user_val"] == pytest.approx(137.8) and gap["in_range"] is True
