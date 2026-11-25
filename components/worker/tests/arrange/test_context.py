"""What the Arranger reads: overlay, cached song-map block, per-turn message."""
from __future__ import annotations

import json

from app.arrange_lib.context import (
    Turn,
    TurnInput,
    apply_overlay,
    song_map_context,
    user_message,
)

from .conftest import toy_song_map


def test_overlay_applies_renames_best_locked_without_mutating():
    m = toy_song_map()
    out = apply_overlay(m, {"renames": {"B": "Drop 1"}, "best": "D", "locked": ["A"]})
    secs = {s["id"]: s for s in out["sections"]}
    assert secs["B"]["label"] == "Drop 1" and secs["D"]["best"] and secs["A"]["locked"]
    assert not secs["B"]["best"] and m["sections"][1]["label"] == "B"
    assert apply_overlay(m, None) == m


def test_song_map_block_is_one_indexed_and_has_edit_rules():
    text = song_map_context(toy_song_map())
    payload = json.loads(text.splitlines()[1])
    assert payload["sections"][1]["bars"] == "17-32"
    assert payload["structure_checks"][0]["name"] == "DJ outro"
    assert len(payload["energy_per_8_bars"]) == 12
    assert "multiples of 8 bars" in text


def test_whole_sections_mode_changes_the_rules():
    text = song_map_context(toy_song_map(cut_mode="whole_sections"))
    assert "ONLY whole sections" in text and "multiples of" not in text


def test_user_message_carries_history_proposals_question_mode_and_feedback():
    turn = TurnInput(
        request="Keep it", mode="concise",
        history=[Turn("user", "longer intro"), Turn("assistant", "Done.", proposal_ordinal=1)]
        + [Turn("user", f"t{i}") for i in range(10)],
        kept=(1, [{"section": "A", "offset": 0, "bars": 16}]),
        latest=(2, [{"section": "B", "offset": 0, "bars": 16, "reason": "x"}]),
        answering="Keep the breakdown?",
    )
    msg = user_message(turn, retry_feedback="rule unit: bad")
    assert "longer intro" not in msg  # only the last 8 turns
    assert "KEPT PROPOSAL #1" in msg and "LATEST PROPOSAL #2" in msg
    assert "different proposal from #2" in msg
    assert "ANSWERING YOUR QUESTION: Keep the breakdown?" in msg
    assert "at most 12 words" in msg and "REJECTED" in msg and "rule unit: bad" in msg
    assert '"reason"' not in msg  # orders are sent as section/offset/bars only
