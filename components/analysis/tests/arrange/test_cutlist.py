import pytest

from audio_analysis.arrange import OrderError, build_cut_list, section_list_text, with_join


def test_pieces_joins_and_totals(song_map):
    cl = build_cut_list(song_map, [{"section": "A", "bars": 16}, {"section": "E"}, {"section": "A"}])
    assert cl["pieces"] == [
        {"section": "A", "src_bar": 0, "bars": 16, "dst_bar": 0},
        {"section": "E", "src_bar": 112, "bars": 32, "dst_bar": 16},
        {"section": "A", "src_bar": 0, "bars": 32, "dst_bar": 48},
    ]
    assert len(cl["joins"]) == 2 and [j["at_dst_bar"] for j in cl["joins"]] == [16, 48]
    assert cl["joins"][0] == {"at_dst_bar": 16, "crossfade_ms": 20.0, "tail_beats": 1.0, "tail_gain_db": -3.0,
                              "reverse_swell": False}
    assert cl["total_bars"] == 80
    assert cl["seconds"] == pytest.approx(80 * song_map["song"]["bar_s"], abs=1e-3)


def test_offset_reuses_a_bar_range(song_map):
    cl = build_cut_list(song_map, [{"section": "E", "offset": 16, "bars": 16}])
    assert cl["pieces"][0]["src_bar"] == 128 and cl["joins"] == []


def test_join_overrides_camel_or_snake_and_clamped(song_map):
    order = [{"section": "A"}, {"section": "B"}, {"section": "C"}]
    cl = build_cut_list(song_map, order, {"0": {"crossfadeMs": 100, "reverseSwell": True}, 1: {"tail_beats": 2}})
    assert cl["joins"][0]["crossfade_ms"] == 30.0 and cl["joins"][0]["reverse_swell"] is True
    assert cl["joins"][1]["tail_beats"] == 2.0
    again = with_join(cl, 1, {"tailGainDb": -60})
    assert again["joins"][1]["tail_gain_db"] == -24.0 and again["joins"][1]["tail_beats"] == 2.0
    assert cl["joins"][1]["tail_gain_db"] == -3.0  # the original is untouched
    with pytest.raises(IndexError):
        with_join(cl, 5, {})


def test_unit_rule_raises(song_map):
    with pytest.raises(OrderError):
        build_cut_list(song_map, [{"section": "A", "bars": 3}])


def test_section_list_text_is_1_indexed_with_labels(song_map):
    song_map["sections"][4]["label"] = "Main drop"
    cl = build_cut_list(song_map, [{"section": "A"}, {"section": "E"}])
    lines = section_list_text(song_map, cl).splitlines()
    assert lines[0] == "1\tA\t0:00"
    assert lines[1].startswith("33\tMain drop\t0:5")
