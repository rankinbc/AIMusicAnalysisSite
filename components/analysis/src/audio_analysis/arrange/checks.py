"""Structure-card rows: measured, no AI, no score, green or yellow only. Thresholds live in check_config.py.

Every yellow row carries a `fix_request` — a plain-language ask the Arrange page can prefill into the
Arranger composer (never auto-sent)."""
from __future__ import annotations

from typing import Optional

from . import check_config as cfg
from .models import mmss


def _row(id_: str, name: str, green: bool, value: str, note: str, fix: Optional[str],
         approx: bool = False) -> dict:
    return {"id": id_, "tone": "green" if green else "yellow", "name": name, "value": value, "note": note,
            "approx": approx, "fix_request": None if green else fix}


def _t(song: dict, bar: int) -> float:
    return float(song["downbeat_s"]) + bar * float(song["bar_s"])


def _first_drop(sections: list[dict]) -> Optional[dict]:
    return next((s for s in sections if s["kind_guess"] == "drop"), None)


def _phrases(sections: list[dict]) -> dict:
    odd = [s for s in sections if s["bars"] % cfg.PHRASE_MULTIPLE]
    ok = len(sections) - len(odd)
    value = f"{ok} of {len(sections)} sections"
    if not odd:
        return _row("phrases", "Phrases", True, value, "Every section runs a multiple of 16 bars.", None)
    s = odd[0]
    target = max(cfg.PHRASE_MULTIPLE, int(round(s["bars"] / cfg.PHRASE_MULTIPLE)) * cfg.PHRASE_MULTIPLE)
    names = ", ".join(f"{o['label']} ({o['bars']})" for o in odd[:3]) + ("…" if len(odd) > 3 else "")
    fix = f"make {s['label']} {target} bars" if len(odd) == 1 else "make every section a multiple of 16 bars"
    return _row("phrases", "Phrases", False, value, f"Off the 16-bar phrase: {names}.", fix)


def _first_drop_row(song: dict, sections: list[dict]) -> dict:
    drop = _first_drop(sections)
    lo, hi = cfg.FIRST_DROP_BARS
    if drop is None:
        return _row("first_drop", "First drop", False, "none found",
                    "No section reads as a drop (loud, with a kick).", None)
    bar1 = drop["start_bar"] + 1
    value = f"bar {bar1} · {mmss(_t(song, drop['start_bar']))}"
    if lo <= bar1 <= hi:
        return _row("first_drop", "First drop", True, value, "Lands where DJs expect it.", None)
    if bar1 < lo:
        return _row("first_drop", "First drop", False, value,
                    f"Early — trance drops usually land between bar {lo} and {hi}.",
                    f"move the first drop later, to around bar {lo}")
    return _row("first_drop", "First drop", False, value,
                f"Late — trance drops usually land between bar {lo} and {hi}.",
                f"bring the first drop in earlier, by bar {hi}")


def melody_bar(harmonic: list[float]) -> Optional[int]:
    return next((i for i, h in enumerate(harmonic) if h >= cfg.MELODY_SHARE), None)


def _beat_phrases(kick: list[float], n_bars: int) -> list[bool]:
    """Per 8-bar phrase: does it carry a kick (mean kick share ≥ BEAT_SHARE)?"""
    out = []
    for a in range(0, n_bars, cfg.BEAT_PHRASE_BARS):
        seg = kick[a: a + cfg.BEAT_PHRASE_BARS]
        out.append(bool(seg) and sum(seg) / len(seg) >= cfg.BEAT_SHARE)
    return out


def beat_intro(kick: list[float], n_bars: int, drop_bar: int) -> tuple[Optional[int], int]:
    """(bar the kick starts at, bars of beat from there) for a timeline whose first drop is at drop_bar.

    The run counts 8-bar phrases with a kick from the top — a lead-in of up to DJ_LEAD_IN_BARS is fine —
    and stops at the first drop or the first phrase without one. The start is None only when there is no
    kick at all; the run is 0 when the kick comes in later than the lead-in allows or with the drop itself
    (start ≥ drop_bar). Shared by the Structure card and the proposal rules, so both judge a DJ intro and
    word it the same way (see intro_words)."""
    beat = _beat_phrases(kick, n_bars)
    p = cfg.BEAT_PHRASE_BARS
    first = next((i for i, b in enumerate(beat) if b), None)
    if first is None:
        return None, 0
    if first * p >= drop_bar or first * p > cfg.DJ_LEAD_IN_BARS:
        return first * p, 0
    end = first
    while end < len(beat) and beat[end] and end * p < drop_bar:
        end += 1
    return first * p, max(0, min(end * p, drop_bar) - first * p)


def intro_words(start: Optional[int], run: int, drop_bar: int) -> tuple[str, str]:
    """(value, note) for a DJ intro that is short of DJ_INTRO_BARS — one wording for card and rules."""
    want = cfg.DJ_INTRO_BARS
    if start is None:
        return "no kick", f"No steady kick anywhere; DJs need {want} bars of beat to mix in."
    if run == 0 and start >= drop_bar:
        return ("kick arrives with the drop", f"The kick only comes in with the first drop (bar {start + 1}); "
                f"DJs like {want} bars of beat before it.")
    if run == 0:
        return f"kick from bar {start + 1}", f"No steady kick until bar {start + 1}; DJs need a beat from the top."
    lead = f" from bar {start + 1}" if start else ""
    stops = "the first drop hits" if start + run >= drop_bar else "the kick drops out"
    return f"{run} bars of beat{lead}", f"Around bar {start + run + 1} {stops}; DJs like {want} bars of beat first."


def _dj_intro_from_kick(song: dict, sections: list[dict], kick: list[float]) -> dict:
    """Bars a DJ can beatmatch over before the track commits (see beat_intro). Harmonic share is no use
    for "before the melody" — a pad intro reads as melodic from bar 1."""
    n = int(song["bars"])
    drop = _first_drop(sections)
    drop_bar = n if drop is None else int(drop["start_bar"])
    start, run = beat_intro(kick, n, drop_bar)
    if run >= cfg.DJ_INTRO_BARS:
        lead = f" from bar {(start or 0) + 1}" if start else ""
        return _row("dj_intro", "DJ intro", True, f"{run} bars of beat{lead}",
                    "32+ bars of beat before the first drop — easy to mix in.", None, approx=True)
    value, note = intro_words(start, run, drop_bar)
    return _row("dj_intro", "DJ intro", False, value, note, "make the intro 32 bars of drums", approx=True)


def _dj_outro_from_kick(song: dict, kick: list[float]) -> dict:
    """The run of kick phrases at the end (a tail of up to DJ_TAIL_BARS without a kick is fine)."""
    n = int(song["bars"])
    beat = _beat_phrases(kick, n)
    p = cfg.BEAT_PHRASE_BARS
    i = len(beat) - 1
    tail = 0
    while i >= 0 and not beat[i]:
        tail += min(p, n - i * p)
        i -= 1
    run = 0
    while i >= 0 and beat[i]:
        run += min(p, n - i * p)
        i -= 1
    if i < 0 and run == 0:
        return _row("dj_outro", "DJ outro", False, "no kick", "No steady kick anywhere to mix out of.",
                    None, approx=True)
    if tail > cfg.DJ_TAIL_BARS:
        return _row("dj_outro", "DJ outro", False, f"beat stops {tail} bars early",
                    f"The kick stops {tail} bars before the end; DJs like 16+ bars of beat to mix out of.",
                    "make the outro 32 bars of drums", approx=True)
    value = f"{run} bars of beat" if run <= cfg.DJ_INTRO_BARS else f"{cfg.DJ_INTRO_BARS}+ bars of beat"
    if run >= cfg.DJ_OUTRO_BARS:
        return _row("dj_outro", "DJ outro", True, value, "Ends on a beat a DJ can mix out of.", None, approx=True)
    return _row("dj_outro", "DJ outro", False, value, "The closing beat is short; DJs like 16+ bars to mix out of.",
                "make the outro 32 bars of drums", approx=True)


def _dj_intro(song: dict, sections: list[dict], harmonic: list[float]) -> dict:
    n = int(song["bars"])
    mel = melody_bar(harmonic)
    mel = n if mel is None else mel
    drop = _first_drop(sections)
    drop_bar = n if drop is None else drop["start_bar"]
    before = min(mel, drop_bar)
    green = mel >= cfg.DJ_INTRO_BARS and drop_bar >= cfg.DJ_INTRO_BARS
    value = f"{before} bars"
    if green:
        return _row("dj_intro", "DJ intro", True, value, "32+ bars before the melody — easy to mix in.", None,
                    approx=True)
    what = "the melody arrives" if mel <= drop_bar else "the first drop hits"
    return _row("dj_intro", "DJ intro", False, value,
                f"Around bar {before + 1} {what}; DJs like 32 bars of drums first.",
                "make the intro 32 bars of drums", approx=True)


def _dj_outro(sections: list[dict], harmonic: list[float]) -> dict:
    last = sections[-1]
    bars = harmonic[last["start_bar"]: last["start_bar"] + last["bars"]]
    drums_only = bool(bars) and max(bars) < cfg.MELODY_SHARE and last["drums"] >= cfg.DRUMS_PRESENT
    green = last["bars"] >= cfg.DJ_OUTRO_BARS and drums_only
    value = f"{last['bars']} bars" + (" · drums only" if drums_only else "")
    if green:
        return _row("dj_outro", "DJ outro", True, value, "A drums-only outro a DJ can mix out of.", None,
                    approx=True)
    why = "is short" if drums_only else "still carries melody"
    return _row("dj_outro", "DJ outro", False, value, f"The last section {why}; DJs like 16+ bars of drums.",
                "make the outro 32 bars of drums", approx=True)


def _contrast(sections: list[dict]) -> dict:
    drop = _first_drop(sections)
    if drop is None:
        return _row("contrast", "Contrast", False, "—", "No drop to compare against.", None)
    before = [s for s in sections if s["start_bar"] < drop["start_bar"] and s["drums"] < cfg.DRUMS_PRESENT]
    if not before:
        return _row("contrast", "Contrast", False, "—", "No breakdown (drums off) before the first drop.",
                    "add a lean section before the first drop")
    lean = min(before, key=lambda s: s["energy"])
    if drop.get("lufs") is None or lean.get("lufs") is None:
        return _row("contrast", "Contrast", False, "—", "Could not measure loudness here.", None)
    diff = float(drop["lufs"]) - float(lean["lufs"])
    value = f"{diff:.1f} dB"
    if diff >= cfg.CONTRAST_DB:
        return _row("contrast", "Contrast", True, value,
                    f"The first drop hits clearly harder than {lean['label']} before it.", None)
    return _row("contrast", "Contrast", False, value,
                f"Only {diff:.1f} dB between {lean['label']} and the first drop; 4 dB or more lands harder.",
                "make the breakdown before the first drop leaner")


def _length(song: dict, length_range: Optional[tuple[float, float]]) -> dict:
    lo, hi = length_range or cfg.TRANCE_LENGTH_S
    sec = float(song["seconds"])
    value = mmss(sec)
    note = f"Typical length is {mmss(lo)}–{mmss(hi)}."
    if lo <= sec <= hi:
        return _row("length", "Length", True, value, note, None)
    fix = f"shorten the track to about {mmss(hi)}" if sec > hi else f"extend the track to about {mmss(lo)}"
    return _row("length", "Length", False, value, note, fix)


def structure_checks(song_map: dict, length_range: Optional[tuple[float, float]] = None) -> list[dict]:
    """Rows for the Structure card. Non-trance songs get the 4 genre-neutral rows (no contrast/length)."""
    song, sections = song_map["song"], song_map["sections"]
    if not sections:
        return []
    harmonic = list(song_map.get("harmonic_bars") or [])
    kick = [float(v) for v in song_map.get("kick_bars") or []]
    if len(kick) == int(song["bars"]):
        dj = [_dj_intro_from_kick(song, sections, kick), _dj_outro_from_kick(song, kick)]
    else:  # maps prepped before PREP_VERSION 2 carry no per-bar kick
        dj = [_dj_intro(song, sections, harmonic), _dj_outro(sections, harmonic)]
    rows = [_phrases(sections), _first_drop_row(song, sections), *dj]
    if song.get("is_trance"):
        rows += [_contrast(sections), _length(song, length_range)]
    return rows
