import random

import pytest

from audio_analysis.arrange import build_cut_list, daw_plan, original_order, proposal_stats
from audio_analysis.arrange.daw_plan import apply_op, plan_steps, replay, target_timeline


def _random_order(song_map, rng):
    secs = song_map["sections"]
    unit = song_map["song"]["unit_bars"]
    order = []
    for _ in range(rng.randint(1, 9)):
        s = rng.choice(secs)
        offset = rng.randrange(0, s["bars"], unit)
        bars = rng.randrange(unit, s["bars"] - offset + 1, unit)
        order.append({"section": s["id"], "offset": offset, "bars": bars})
    return order


def test_identity_is_zero_steps(song_map):
    cl = build_cut_list(song_map, original_order(song_map))
    assert daw_plan(song_map, cl) == []
    assert proposal_stats(song_map, cl)["sections_changed"] == 0


@pytest.mark.parametrize("seed", range(20))
def test_replaying_the_plan_reproduces_the_cut_list(song_map, seed):
    rng = random.Random(1000 + seed)
    cl = build_cut_list(song_map, _random_order(song_map, rng))
    steps = plan_steps(song_map, cl)
    assert replay(song_map, steps) == target_timeline(cl)
    assert [s["n"] for s in steps] == list(range(1, len(steps) + 1))
    assert all(s["text"] for s in steps)


def test_step_texts_use_current_project_bar_numbers(song_map):
    order = [{"section": s} for s in "ACDEFG"] + [{"section": "G"}, {"section": "H", "bars": 16}]
    steps = daw_plan(song_map, build_cut_list(song_map, order))
    texts = [s["text"] for s in steps]
    assert texts[0] == "Delete B (bars 33–64)"
    assert texts[1] == "Shorten H to its first 16 bars (delete bars 177–192): 32 → 16"
    assert texts[2] == "Duplicate bars 129–160 so G runs 64 bars"


def test_move_uses_the_longest_kept_run(song_map):
    order = [{"section": s} for s in "BCDEFGHA"]  # A moved to the end: one move, not seven
    steps = daw_plan(song_map, build_cut_list(song_map, order))
    assert [s["text"] for s in steps] == ["Move A (bars 1–32) to start at bar 193"]


def test_apply_op_rejects_unknown_ops():
    with pytest.raises(ValueError):
        apply_op([0, 1], {"op": "explode"})


def test_stats(song_map):
    cl = build_cut_list(song_map, [{"section": s} for s in "ACEFGH"])
    st = proposal_stats(song_map, cl)
    assert st["old_bars"] == 224 and st["new_bars"] == 176 and st["sections_changed"] == 2
    assert st["new_seconds"] == pytest.approx(176 * song_map["song"]["bar_s"], abs=0.01)
