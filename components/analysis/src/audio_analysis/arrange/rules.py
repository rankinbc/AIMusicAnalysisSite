"""Arrangement rules for mix-only proposals — the energy-based subset of TranceGen rules.py.

Hard rules reject an Arranger proposal (one retry); soft rules are allowed with a reason. Every finding
carries the numbers behind it. Only hard breaks a proposal INTRODUCES count (`new_breaks`), so a song that
already breaks a rule can still be rearranged. Manual edits may break hard rules: the worker stores those
findings as notes and never blocks (except `unit`, which the UI snaps to).

PARTS_RULES_TODO: the part-based rules (melodic layer budget per section, one part per family, at most two
parts changing per 16 bars, every part keeps a feature spot, ask before switching off the newest parts) are
NOT evaluated in mix-only. Port them from TranceGen server/hum2trance/rules.py (budget_of, soft_breaks
one_per_family/one_change, LEAN) for the stems/.als PRP, where parts exist.
"""
from __future__ import annotations

from typing import Optional

from . import check_config as cfg
from .checks import beat_intro, intro_words
from .models import Finding, OrderError
from .ops import normalize_order, original_order

LEAN_ENERGY = 0.6
FULLEST_SLACK = 0.02
REPEAT_MAX = 3
CONTRAST_STEP = 0.3


def _pieces(song_map: dict, items: list[dict]) -> list[dict]:
    """Normalized items annotated with the numbers the rules read (energy over the piece's own bars)."""
    secs = {s["id"]: s for s in song_map["sections"]}
    energy_bars = song_map.get("energy_bars") or []
    out = []
    for it in items:
        s = secs[it["section"]]
        a = int(s["start_bar"]) + int(it["offset"])
        span = energy_bars[a: a + int(it["bars"])]
        energy = sum(span) / len(span) if span else float(s.get("energy", 0.0))
        out.append({**it, "kind": s.get("kind_guess"), "energy": round(float(energy), 3),
                    "drums": float(s.get("drums", 0.0)), "label": s.get("label") or s["id"],
                    "size": int(s["bars"])})
    return out


def _drop_runs(pieces: list[dict]) -> list[tuple[int, int]]:
    """(first, last) piece index of each run of adjacent drop-kind pieces — a doubled drop is one drop."""
    runs: list[tuple[int, int]] = []
    for i, p in enumerate(pieces):
        if p["kind"] != "drop":
            continue
        if runs and runs[-1][1] == i - 1:
            runs[-1] = (runs[-1][0], i)
        else:
            runs.append((i, i))
    return runs


def _run_energy(pieces: list[dict], run: tuple[int, int]) -> float:
    ps = pieces[run[0]: run[1] + 1]
    bars = sum(p["bars"] for p in ps)
    return sum(p["energy"] * p["bars"] for p in ps) / bars if bars else 0.0


def _lean(p: dict) -> bool:
    return p["energy"] <= LEAN_ENERGY or p["drums"] < cfg.DRUMS_PRESENT


def _covered(pieces: list[dict], sid: str, size: int) -> bool:
    """A section appears whole: one full piece, or consecutive pieces of it covering 0..size in order."""
    i = 0
    while i < len(pieces):
        if pieces[i]["section"] == sid and pieces[i]["offset"] == 0:
            end, j = pieces[i]["bars"], i + 1
            while end < size and j < len(pieces) and pieces[j]["section"] == sid and pieces[j]["offset"] == end:
                end += pieces[j]["bars"]
                j += 1
            if end >= size:
                return True
        i += 1
    return False


def hard_breaks(song_map: dict, items: list[dict], target_seconds: Optional[float] = None) -> list[Finding]:
    pieces = _pieces(song_map, items)
    out: list[Finding] = []
    runs = _drop_runs(pieces)
    prev_end = -1
    for n, run in enumerate(runs):
        between = pieces[prev_end + 1: run[0]]
        if not any(_lean(p) for p in between):
            p = pieces[run[0]]
            where = "the first drop" if n == 0 else f"drop {n + 1}"
            why = ("the song opens on it" if not between else f"every piece before it since the last drop has "
                   f"energy over {LEAN_ENERGY} with drums on")
            out.append(Finding("lean_before_drop", "hard", p["section"],
                               f"No lean section before {where} ({p['label']}): {why}.",
                               {"drop": n + 1, "energies_before": [q["energy"] for q in between]}, tag=str(n)))
        prev_end = run[1]
    if runs:
        energies = [_run_energy(pieces, r) for r in runs]
        top = max(energies)
        if energies[-1] < top - FULLEST_SLACK:
            p = pieces[runs[-1][0]]
            out.append(Finding("final_drop_fullest", "hard", p["section"],
                               f"The final drop ({p['label']}, energy {energies[-1]:.2f}) is not the fullest: "
                               f"an earlier drop reaches {top:.2f}.",
                               {"final": round(energies[-1], 3), "fullest": round(top, 3)}, tag="final"))
    for s in song_map["sections"]:
        marks = [m for m, on in (("best", s.get("best")), ("locked", s.get("locked"))) if on]
        if marks and not _covered(pieces, s["id"], int(s["bars"])):
            label = s.get("label") or s["id"]
            out.append(Finding("best_and_locked", "hard", s["id"],
                               f"{label} is marked {' and '.join(marks)}, so it must play at least once at its "
                               f"full {s['bars']} bars.", {"marks": marks, "bars": int(s["bars"])}))
    if target_seconds:
        total = sum(p["bars"] for p in pieces) * float(song_map["song"]["bar_s"])
        tol = cfg.LENGTH_TOLERANCE * float(target_seconds)
        if abs(total - float(target_seconds)) > tol:
            out.append(Finding("length", "hard", None,
                               f"The proposal runs {total:.0f} s; the target was {float(target_seconds):.0f} s "
                               f"(±{cfg.LENGTH_TOLERANCE * 100:.0f} %).",
                               {"seconds": round(total, 1), "target_seconds": float(target_seconds)}, tag="target"))
    return out


def _kick_timeline(song_map: dict, pieces: list[dict]) -> Optional[list[float]]:
    """The proposal's per-bar kick share, read through the cut (None for maps without kick_bars)."""
    kick = song_map.get("kick_bars") or []
    if len(kick) != int(song_map["song"]["bars"]):
        return None
    secs = {s["id"]: s for s in song_map["sections"]}
    out: list[float] = []
    for p in pieces:
        a = int(secs[p["section"]]["start_bar"]) + int(p["offset"])
        out += [float(v) for v in kick[a: a + int(p["bars"])]]
    return out


def _dj_intro_finding(song_map: dict, pieces: list[dict]) -> list[Finding]:
    """Soft dj_intro: bars of beat before the first drop, judged like the Structure card (beat_intro).
    Maps prepped before kick_bars fall back to counting leading intro-kind pieces."""
    want = cfg.DJ_INTRO_BARS
    first = pieces[0]["section"]
    kick = _kick_timeline(song_map, pieces)
    if kick is None:
        intro = 0
        for p in pieces:
            if p["kind"] != "intro":
                break
            intro += p["bars"]
        if intro >= want:
            return []
        return [Finding("dj_intro", "soft", first, f"{intro} bars of intro material up front; DJs like {want}.",
                        {"bars": intro, "want": want})]
    drop_bar, at = len(kick), 0
    for p in pieces:
        if p["kind"] == "drop":
            drop_bar = at
            break
        at += p["bars"]
    start, run = beat_intro(kick, len(kick), drop_bar)
    if run >= want:
        return []
    _, msg = intro_words(start, run, drop_bar)
    return [Finding("dj_intro", "soft", first, msg,
                    {"bars": run, "want": want, "kick_from": None if start is None else start + 1})]


def soft_breaks(song_map: dict, items: list[dict]) -> list[Finding]:
    pieces = _pieces(song_map, items)
    song = song_map["song"]
    out: list[Finding] = []
    rng = song.get("length_range") or (cfg.TRANCE_LENGTH_S if song.get("is_trance") else None)
    total = sum(p["bars"] for p in pieces) * float(song["bar_s"])
    if rng and not (float(rng[0]) <= total <= float(rng[1])):
        out.append(Finding("genre_length", "soft", None,
                           f"{total:.0f} s is outside the usual {float(rng[0]):.0f}–{float(rng[1]):.0f} s.",
                           {"seconds": round(total, 1), "range": [float(rng[0]), float(rng[1])]}))
    out += _dj_intro_finding(song_map, pieces)
    run = 1
    for i in range(1, len(pieces) + 1):
        same = i < len(pieces) and all(pieces[i][k] == pieces[i - 1][k] for k in ("section", "offset", "bars"))
        if same:
            run += 1
            continue
        if run > REPEAT_MAX:
            p = pieces[i - 1]
            out.append(Finding("repetition", "soft", p["section"],
                               f"{p['label']} plays {run} times in a row; more than {REPEAT_MAX} gets repetitive.",
                               {"times": run}, tag=str(i)))
        run = 1
    steps = [abs(pieces[i]["energy"] - pieces[i - 1]["energy"]) for i in range(1, len(pieces))]
    if len(pieces) > 1 and max(steps) < CONTRAST_STEP:
        out.append(Finding("contrast_overshoot", "soft", None,
                           f"No energy step of {CONTRAST_STEP} or more anywhere (largest {max(steps):.2f}): "
                           "lean everywhere sounds boring, full everywhere sounds like junk.",
                           {"largest_step": round(max(steps), 3)}))
    return out


def check_rules(song_map: dict, order: list[dict], *, target_seconds: Optional[float] = None) -> list[dict]:
    """Hard + soft findings as dicts. A unit-rule failure is returned alone (nothing else can be judged)."""
    try:
        items = normalize_order(song_map, order)
    except OrderError as exc:
        return [Finding("unit", "hard", None, str(exc)).to_dict()]
    return [f.to_dict() for f in hard_breaks(song_map, items, target_seconds) + soft_breaks(song_map, items)]


def new_breaks(song_map: dict, order: list[dict], *, target_seconds: Optional[float] = None) -> list[dict]:
    """Hard findings the proposal introduces versus original_order(song_map)."""
    try:
        items = normalize_order(song_map, order)
    except OrderError as exc:
        return [Finding("unit", "hard", None, str(exc)).to_dict()]
    # The original is judged WITHOUT the target: a song that is already off-length must not excuse a
    # proposal that misses the length it was asked for.
    old = {f.key for f in hard_breaks(song_map, original_order(song_map))}
    return [f.to_dict() for f in hard_breaks(song_map, items, target_seconds) if f.key not in old]
