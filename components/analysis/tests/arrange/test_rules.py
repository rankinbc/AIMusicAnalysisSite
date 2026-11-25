from audio_analysis.arrange import check_rules, new_breaks, original_order

ORIG = original_order  # A intro, B groove, C breakdown, D build, E drop, F breakdown, G drop, H outro


def _rules(findings, kind=None):
    return [f["rule"] for f in findings if kind is None or f["kind"] == kind]


def test_original_passes_the_hard_rules(song_map):
    assert _rules(check_rules(song_map, ORIG(song_map)), "hard") == []


def test_lean_before_drop_breaks_and_passes(song_map):
    bad = [{"section": s} for s in "BEFGH"]  # E right after a groove (0.62 > 0.6, drums on)
    lean = [f for f in check_rules(song_map, bad) if f["rule"] == "lean_before_drop"]
    assert len(lean) == 1 and lean[0]["section"] == "E" and lean[0]["numbers"]["energies_before"] == [0.62]
    good = [{"section": s} for s in "ACEFGH"]
    assert "lean_before_drop" not in _rules(check_rules(song_map, good))
    doubled = [{"section": s} for s in "ACEGH"]  # E then G back to back: one (long) drop, not two
    assert "lean_before_drop" not in _rules(check_rules(song_map, doubled))
    opens = [f for f in check_rules(song_map, [{"section": s} for s in "EFGH"]) if f["rule"] == "lean_before_drop"]
    assert "opens on it" in opens[0]["message"]


def test_final_drop_fullest(song_map):
    bad = [{"section": s} for s in "ACGFEH"]  # G (0.95) first, E (0.90) last
    f = [x for x in check_rules(song_map, bad) if x["rule"] == "final_drop_fullest"]
    assert f and f[0]["section"] == "E" and f[0]["numbers"]["fullest"] == 0.95
    assert "final_drop_fullest" not in _rules(check_rules(song_map, [{"section": s} for s in "ACEFGH"]))


def test_best_and_locked_must_play_whole(song_map):
    song_map["sections"][4]["best"] = True     # E
    song_map["sections"][7]["locked"] = True   # H
    bad = [{"section": "A"}, {"section": "C"}, {"section": "E", "bars": 16}, {"section": "F"}, {"section": "G"}]
    hits = {f["section"] for f in check_rules(song_map, bad) if f["rule"] == "best_and_locked"}
    assert hits == {"E", "H"}
    split = [{"section": "A"}, {"section": "C"}, {"section": "E", "bars": 16}, {"section": "E", "offset": 16},
             {"section": "F"}, {"section": "G"}, {"section": "H"}]
    assert "best_and_locked" not in _rules(check_rules(song_map, split))


def test_length_target(song_map):
    order = ORIG(song_map)
    secs = 224 * song_map["song"]["bar_s"]
    assert "length" not in _rules(check_rules(song_map, order, target_seconds=secs))
    assert "length" in _rules(check_rules(song_map, order, target_seconds=secs * 0.5))
    # a missed target counts as NEW even though the original also misses it
    assert "length" in _rules(new_breaks(song_map, order, target_seconds=secs * 0.5))


def test_new_breaks_ignores_pre_existing_breaks(make_map):
    m = make_map()
    m["sections"][5].update(kind_guess="groove", energy=0.7, drums=1.0)  # no lean section before drop 2
    m["energy_bars"][144:160] = [0.7] * 16
    order = ORIG(m)
    assert "lean_before_drop" in _rules(check_rules(m, order))
    assert new_breaks(m, order) == []
    shorter = [o for o in order if o["section"] != "H"]
    assert new_breaks(m, shorter) == []
    assert _rules(new_breaks(m, [{"section": s} for s in "ACGFEH"])) == ["final_drop_fullest"]


def test_unit_failure_is_a_hard_finding(song_map):
    f = check_rules(song_map, [{"section": "A", "bars": 5}])
    assert _rules(f) == ["unit"] and f[0]["kind"] == "hard" and "8" in f[0]["message"]
    assert _rules(new_breaks(song_map, [])) == ["unit"]


def test_soft_rules(song_map):
    order = [{"section": "B"}] + [{"section": "E", "bars": 8}] * 4
    soft = _rules(check_rules(song_map, order), "soft")
    assert {"dj_intro", "repetition", "genre_length"} <= set(soft)
    flat = [{"section": s} for s in "BEG"]  # 0.62 → 0.90 → 0.95: no step ≥ 0.3
    assert "contrast_overshoot" in _rules(check_rules(song_map, flat), "soft")


def _dj(findings):
    return [f for f in findings if f["rule"] == "dj_intro"]


def test_dj_intro_reads_the_kick_through_the_cut(song_map):
    """A pad intro (kind 'intro', no kick) used to pass the rule; with kick_bars it is judged like the
    Structure card. Moving a kick section to the top fixes it."""
    m = dict(song_map)
    n = m["song"]["bars"]
    kick = [0.0] * 32 + [1.0] * (n - 32)  # A (bars 0–31) is a pad intro
    for s in m["sections"]:
        if s["drums"] < 0.5:
            kick[s["start_bar"]: s["start_bar"] + s["bars"]] = [0.0] * s["bars"]
    m["kick_bars"] = kick
    as_is = _dj(check_rules(m, original_order(m)))
    assert as_is and as_is[0]["numbers"]["bars"] == 0 and as_is[0]["numbers"]["kick_from"] == 33
    assert "bar 33" in as_is[0]["message"]
    b_first = _dj(check_rules(m, [{"section": s} for s in "BCDEFGH"]))
    assert b_first == []  # B: 32 bars of beat before the breakdown/drop


def test_dj_intro_without_kick_bars_counts_intro_pieces(song_map):
    assert _dj(check_rules(song_map, original_order(song_map))) == []  # A is a 32-bar intro


def test_kick_that_arrives_with_the_drop_is_worded_as_such(song_map):
    """Live 2026-11-25: on a loud master every kick section reads 'drop', so a drum-led opener is the
    first drop. The finding must say the kick comes in WITH the drop, not that there is no kick."""
    m = dict(song_map)
    m["kick_bars"] = [0.0 if s["drums"] < 0.5 else 1.0 for s in m["sections"] for _ in range(s["bars"])]
    f = _dj(check_rules(m, [{"section": "C", "bars": 8}, {"section": "E"}, {"section": "F"}, {"section": "G"}]))
    assert f and "with the first drop (bar 9)" in f[0]["message"] and f[0]["numbers"]["kick_from"] == 9
