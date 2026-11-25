from audio_analysis.arrange.checks import structure_checks

from tests.arrange.conftest import SECTIONS, build_map

GOOD = [  # a club arrangement that passes every check: drop at bar 97, 32-bar drums intro, drums outro
    ("A", "intro", 0, 32, 0.40, 1.0, -16.0),
    ("B", "groove", 32, 32, 0.62, 1.0, -14.0),
    ("C", "breakdown", 64, 32, 0.30, 0.0, -18.0),
    ("D", "drop", 96, 64, 0.92, 1.0, -9.0),
    ("E", "outro", 160, 32, 0.45, 1.0, -15.5),
]


def _rows(m, length=(300.0, 600.0)):
    return {r["id"]: r for r in structure_checks(m, length)}


def test_all_green_on_a_well_formed_club_mix():
    m = build_map(GOOD, harmonic=[0.1] * 40 + [0.6] * 120 + [0.1] * 32)
    rows = _rows(m)
    assert list(rows) == ["phrases", "first_drop", "dj_intro", "dj_outro", "contrast", "length"]
    assert {r["tone"] for r in rows.values()} == {"green"}
    assert all(r["fix_request"] is None for r in rows.values())
    assert rows["first_drop"]["value"].startswith("bar 97")
    assert rows["contrast"]["value"] == "9.0 dB"
    assert rows["dj_intro"]["approx"] is True


def test_yellow_rows_carry_a_fix_request():
    m = build_map(SECTIONS)  # D is 16 bars (ok), drop at bar 113 (ok); make a short intro + melodic outro
    m["sections"][0]["bars"] = 24
    m["harmonic_bars"] = [0.6] * m["song"]["bars"]
    rows = _rows(m, (600.0, 700.0))
    assert rows["phrases"]["tone"] == "yellow" and "A" in rows["phrases"]["note"]
    assert rows["dj_intro"]["tone"] == "yellow" and rows["dj_intro"]["fix_request"]
    assert rows["dj_outro"]["tone"] == "yellow" and "melody" in rows["dj_outro"]["note"]
    assert rows["length"]["tone"] == "yellow" and rows["length"]["fix_request"].startswith("extend")
    assert {r["tone"] for r in rows.values()} <= {"green", "yellow"}


def test_early_drop_and_weak_contrast():
    secs = [("A", "intro", 0, 16, 0.4, 1.0, -12.0), ("B", "breakdown", 16, 16, 0.3, 0.0, -11.0),
            ("C", "drop", 32, 32, 0.9, 1.0, -10.0)]
    rows = _rows(build_map(secs, harmonic=[0.1] * 64))
    assert rows["first_drop"]["tone"] == "yellow" and "Early" in rows["first_drop"]["note"]
    assert rows["contrast"]["tone"] == "yellow" and rows["contrast"]["value"] == "1.0 dB"


def test_non_trance_drops_contrast_and_length():
    rows = structure_checks(build_map(GOOD, is_trance=False), (300.0, 600.0))
    assert [r["id"] for r in rows] == ["phrases", "first_drop", "dj_intro", "dj_outro"]


def test_no_drop_and_no_sections():
    secs = [("A", "intro", 0, 32, 0.4, 1.0, -12.0), ("B", "outro", 32, 32, 0.4, 1.0, -12.0)]
    rows = _rows(build_map(secs, harmonic=[0.1] * 64))
    assert rows["first_drop"]["value"] == "none found" and rows["first_drop"]["fix_request"] is None
    assert rows["contrast"]["tone"] == "yellow"
    m = build_map(GOOD)
    m["sections"] = []
    assert structure_checks(m) == []


def _with_kick(m, kick):
    m["kick_bars"] = kick
    assert len(kick) == m["song"]["bars"]
    return m


def test_kick_checks_green_on_a_drums_intro_and_drums_outro():
    m = _with_kick(build_map(GOOD), [1.0] * 64 + [0.0] * 32 + [1.0] * 96)
    rows = _rows(m)
    assert rows["dj_intro"]["tone"] == "green" and rows["dj_intro"]["value"] == "64 bars of beat"
    assert rows["dj_outro"]["tone"] == "green" and rows["dj_outro"]["value"] == "32+ bars of beat"
    assert rows["dj_intro"]["approx"] and rows["dj_outro"]["approx"]


def test_pad_intro_is_yellow_even_though_harmonic_reads_melodic_from_bar_one():
    """The real-audio failure: a pad intro has no kick; the old harmonic test said "0 bars" for every track."""
    m = _with_kick(build_map(GOOD), [0.0] * 40 + [1.0] * 152)
    row = _rows(m)["dj_intro"]
    assert row["tone"] == "yellow" and row["value"] == "kick from bar 41"
    assert row["fix_request"] == "make the intro 32 bars of drums"


def test_short_lead_in_still_counts_and_run_stops_at_the_first_drop():
    m = _with_kick(build_map(GOOD), [0.0] * 8 + [1.0] * 184)
    row = _rows(m)["dj_intro"]
    assert row["tone"] == "green" and row["value"] == "88 bars of beat from bar 9"
    early = [("A", "intro", 0, 16, 0.4, 1.0, -12.0), ("B", "drop", 16, 48, 0.9, 1.0, -9.0)]
    row = _rows(_with_kick(build_map(early), [1.0] * 64))["dj_intro"]
    assert row["tone"] == "yellow" and row["value"] == "16 bars of beat" and "first drop" in row["note"]


def test_outro_tail_without_kick():
    ok = _with_kick(build_map(GOOD), [1.0] * 186 + [0.0] * 6)  # a 6-bar fade is fine
    assert _rows(ok)["dj_outro"]["tone"] == "green"
    late = _with_kick(build_map(GOOD), [1.0] * 168 + [0.0] * 24)
    row = _rows(late)["dj_outro"]
    assert row["tone"] == "yellow" and row["value"] == "beat stops 24 bars early" and row["fix_request"]
    none = _rows(_with_kick(build_map(GOOD), [0.0] * 192))["dj_outro"]
    assert none["tone"] == "yellow" and none["value"] == "no kick" and none["fix_request"] is None


def test_maps_without_kick_bars_keep_the_old_rows():
    m = build_map(GOOD)
    m["kick_bars"] = [1.0] * 10  # wrong length → ignored
    assert _rows(m)["dj_intro"]["value"] == "32 bars"
