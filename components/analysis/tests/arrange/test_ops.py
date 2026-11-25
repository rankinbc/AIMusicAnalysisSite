import pytest

from audio_analysis.arrange import OrderError, normalize_order, original_order
from audio_analysis.arrange.ops import duplicate_item, move_item, remove_item, snap_bars


def test_original_order_is_identity(song_map):
    order = original_order(song_map)
    assert [o["section"] for o in order] == list("ABCDEFGH")
    assert all(o["offset"] == 0 for o in order)


def test_normalize_fills_defaults_and_keeps_reason(song_map):
    out = normalize_order(song_map, [{"section": "A", "reason": "DJ intro"}, "E", {"section": "B", "offset": 8}])
    assert out[0] == {"section": "A", "offset": 0, "bars": 32, "reason": "DJ intro"}
    assert out[1] == {"section": "E", "offset": 0, "bars": 32}
    assert out[2] == {"section": "B", "offset": 8, "bars": 24}  # runs to the section end: allowed


@pytest.mark.parametrize("item, needle", [
    ({"section": "A", "bars": 12}, "use 8 or 16 bars"),
    ({"section": "A", "offset": 4, "bars": 8}, "use 0 or 8"),
    ({"section": "A", "bars": 40}, "only 32 bars"),
    ({"section": "Z"}, "no section called 'Z'"),
    ({"section": "A", "offset": 32}, "outside it"),
    ({"section": "A", "bars": 2.5}, "whole number"),
])
def test_unit_errors_name_the_allowed_values(song_map, item, needle):
    with pytest.raises(OrderError) as e:
        normalize_order(song_map, [item])
    assert needle in str(e.value)


def test_empty_order_rejected(song_map):
    with pytest.raises(OrderError, match="empty"):
        normalize_order(song_map, [])


def test_whole_sections_mode_rejects_partials(make_map):
    m = make_map(cut_mode="whole_sections")
    assert normalize_order(m, [{"section": "C"}])[0]["bars"] == 32
    with pytest.raises(OrderError, match="whole sections only"):
        normalize_order(m, [{"section": "C", "bars": 16}])


def test_destination_shift_is_free_in_mix_only_but_checkable(make_map):
    m = make_map(unit=16)
    order = [{"section": "D"}, {"section": "A"}]  # D (16 bars) lands at 0, A shifted by 16: fine
    assert len(normalize_order(m, order)) == 2
    m2 = make_map(unit=32)
    with pytest.raises(OrderError, match="cycles"):
        normalize_order(m2, order, require_cycle_shift=True)


def test_manual_edit_helpers(song_map):
    order = original_order(song_map)[:3]
    assert [o["section"] for o in move_item(order, 0, 2)] == ["B", "C", "A"]
    assert [o["section"] for o in duplicate_item(order, 1)] == ["A", "B", "B", "C"]
    assert [o["section"] for o in remove_item(order, 0)] == ["B", "C"]
    assert snap_bars(song_map, "A", 0, 13) == 16
    assert snap_bars(song_map, "A", 8, 30) == 24  # capped at the section's end
    assert snap_bars(song_map, "A", 0, 1) == 8
