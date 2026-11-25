import json

import pytest

from audio_analysis.arrange import PREP_VERSION, apply_overlay, prepare_song_map
from audio_analysis.arrange.songmap import version_diff
from tests.arrange.synth import make_track, write_wav

SONG_KEYS = {"tempo", "downbeat_s", "bars", "bar_s", "seconds", "key", "genre", "is_trance", "kick_agreement",
             "cycle_bars", "cycle_source", "unit_bars", "cut_mode", "capability", "stem_count", "track_count",
             "edit_scope"}
SECTION_KEYS = {"id", "label", "kind_guess", "start_bar", "bars", "energy", "drums", "lufs", "alike", "best",
                "locked"}


def test_song_map_matches_the_contract(three_map):
    m = three_map
    assert m["prep_version"] == PREP_VERSION
    assert SONG_KEYS <= set(m["song"])
    assert all(set(s) == SECTION_KEYS for s in m["sections"])
    assert len(m["energy_bars"]) == len(m["harmonic_bars"]) == m["song"]["bars"]
    assert all(0.0 <= v <= 1.0 for v in m["energy_bars"] + m["harmonic_bars"])
    assert set(m["boundaries"]) == {"used", "novelty", "loudness", "user"}
    assert [c["id"] for c in m["checks"]] == ["phrases", "first_drop", "dj_intro", "dj_outro", "contrast",
                                              "length"]
    assert m["song"]["cut_mode"] == "full" and m["song"]["capability"] == "mix_only"
    assert sum(s["bars"] for s in m["sections"]) == m["song"]["bars"]
    json.dumps(m, allow_nan=False)  # jsonb-safe: no NaN / inf anywhere


def test_user_edits_boundaries_and_grid(short_wav):
    m = prepare_song_map(short_wav, capability="als_stems", stem_count=4, track_count=12,
                         user_edits={"boundaries": [0, 8, 16], "grid": {"tempo": 138.0, "downbeat_s": 0.25}})
    assert m["boundaries"]["used"] == "user" and [s["start_bar"] for s in m["sections"]] == [0, 8, 16]
    assert m["song"]["tempo"] == pytest.approx(138.0) and m["song"]["downbeat_s"] == pytest.approx(0.25)
    assert (m["song"]["capability"], m["song"]["stem_count"], m["song"]["track_count"]) == ("als_stems", 4, 12)
    assert m["song"]["is_trance"] is False and len(m["checks"]) == 4


def test_too_short_undecodable_and_bad_capability(tmp_path):
    short = write_wav(tmp_path / "tiny.wav", make_track([(4, {"kick"})]))
    with pytest.raises(ValueError, match="too short"):
        prepare_song_map(short, capability="mix_only")
    junk = tmp_path / "junk.mp3"
    junk.write_bytes(b"not audio at all" * 64)
    with pytest.raises(ValueError):
        prepare_song_map(str(junk), capability="mix_only")
    with pytest.raises(ValueError, match="capability"):
        prepare_song_map(short, capability="midi")


def test_version_diff(three_map):
    prev = json.loads(json.dumps(three_map))
    prev["song"]["seconds"] = three_map["song"]["seconds"] * 1.3
    prev["song"]["low_db"] = three_map["song"]["low_db"] + 8.0
    prev["sections"] = prev["sections"][:2]
    kinds = [d["kind"] for d in version_diff(prev, three_map)]
    assert kinds == ["duration", "low_end", "sections"]
    assert version_diff(None, three_map) == [] and version_diff(three_map, three_map) == []


def test_apply_overlay_is_a_copy(three_map):
    out = apply_overlay(three_map, {"renames": {"A": "Intro groove", "B": "  "}, "best": "C", "locked": ["A"]})
    a, b, c = out["sections"]
    assert (a["label"], a["locked"], a["best"]) == ("Intro groove", True, False)
    assert b["label"] == "B" and c["best"] is True
    assert three_map["sections"][0]["label"] == "A" and three_map["sections"][2]["best"] is False
    assert apply_overlay(three_map, None)["sections"] == three_map["sections"]
