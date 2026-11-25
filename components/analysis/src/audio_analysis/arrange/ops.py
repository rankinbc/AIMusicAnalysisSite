"""Orders: what the Arranger or a manual edit asks for, as `{section, offset, bars, reason?}` items.

The unit rule (Units in the PRP): piece offsets and lengths are multiples of song.unit_bars, except that a
piece may always run to its section's end (a 12-bar section can still be used whole). In mix-only the whole
mix moves, bass included, so WHERE a piece lands is free — trancegen's `shift % cycle` check is kept only
behind `require_cycle_shift` for the later per-part path. In `whole_sections` cut mode every piece must be
a whole section."""
from __future__ import annotations

from typing import Any, Mapping

from .models import OrderError


def _sections(song_map: dict) -> dict[str, dict]:
    return {s["id"]: s for s in song_map["sections"]}


def original_order(song_map: dict) -> list[dict]:
    """The identity order: every section once, whole, in song order."""
    return [{"section": s["id"], "offset": 0, "bars": int(s["bars"])} for s in song_map["sections"]]


def _allowed(n: int, unit: int, cap: int) -> str:
    lo, hi = (n // unit) * unit, (n // unit + 1) * unit
    opts = [v for v in (lo, hi) if 0 < v <= cap] if n > 0 else [unit]
    return " or ".join(str(v) for v in opts) or str(unit)


def _int(v: Any, what: str) -> int:
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise OrderError(f"{what} must be a whole number of bars, not {v!r}") from None
    if f != int(f):
        raise OrderError(f"{what} must be a whole number of bars, not {v!r}")
    return int(f)


def normalize_order(song_map: dict, order: list, *, require_cycle_shift: bool = False) -> list[dict]:
    """Fill offset=0 / bars=rest-of-section and enforce the unit rule. Raises OrderError with a reason."""
    secs = _sections(song_map)
    song = song_map["song"]
    unit = max(1, int(song.get("unit_bars") or 8))
    whole = song.get("cut_mode") == "whole_sections"
    if not order:
        raise OrderError("the order is empty: name at least one section")
    out: list[dict] = []
    dst = 0
    for raw in order:
        it = raw if isinstance(raw, Mapping) else {"section": str(raw)}
        sid = str(it.get("section", ""))
        s = secs.get(sid)
        if s is None:
            raise OrderError(f"no section called {sid!r}; the sections are {', '.join(secs)}")
        size = int(s["bars"])
        offset = _int(it.get("offset") or 0, f"the offset into {sid}")
        if offset < 0 or offset >= size:
            raise OrderError(f"{sid} has {size} bars; an offset of {offset} is outside it")
        bars = size - offset if it.get("bars") in (None, "") else _int(it["bars"], f"the length of {sid}")
        if bars < 1:
            raise OrderError(f"a piece of {sid} needs at least {unit} bars, not {bars}")
        if offset + bars > size:
            raise OrderError(f"{sid} has only {size} bars; {bars} bars from bar {offset + 1} of it "
                             f"runs past its end (at most {size - offset})")
        if whole and (offset != 0 or bars != size):
            raise OrderError(f"this song moves whole sections only (its grid is not sure enough to cut "
                             f"inside one): use all {size} bars of {sid} from its start")
        if offset % unit:
            lo = (offset // unit) * unit
            opts = " or ".join(str(v) for v in (lo, lo + unit) if v < size)
            raise OrderError(f"{sid} can only be entered on its {unit}-bar lines: an offset of {offset} bars "
                             f"is not allowed, use {opts}")
        if bars % unit and offset + bars != size:
            raise OrderError(f"{bars} bars of {sid} is not a whole number of {unit}-bar units: "
                             f"use {_allowed(bars, unit, size - offset)} bars, or all {size - offset}")
        if require_cycle_shift and (dst - (int(s["start_bar"]) + offset)) % unit:
            raise OrderError(f"{sid} would land {dst - int(s['start_bar']) - offset} bars from where it was, "
                             f"which is not a whole number of {unit}-bar cycles")
        item = {"section": sid, "offset": offset, "bars": bars}
        if it.get("reason"):
            item["reason"] = str(it["reason"])
        out.append(item)
        dst += bars
    return out


# ── manual-edit helpers (pure; the page does the same math client-side) ──────────────────────────────

def snap_bars(song_map: dict, section_id: str, offset: int, bars: int) -> int:
    """Resize snap: nearest legal length for a piece of `section_id` starting at `offset`."""
    s = _sections(song_map)[section_id]
    unit = max(1, int(song_map["song"].get("unit_bars") or 8))
    cap = int(s["bars"]) - offset
    snapped = max(unit, int(round(bars / unit)) * unit)
    return cap if snapped >= cap else snapped


def move_item(order: list[dict], src: int, dst: int) -> list[dict]:
    out = [dict(o) for o in order]
    item = out.pop(src)
    out.insert(max(0, min(dst, len(out))), item)
    return out


def duplicate_item(order: list[dict], i: int) -> list[dict]:
    out = [dict(o) for o in order]
    out.insert(i + 1, dict(out[i]))
    return out


def remove_item(order: list[dict], i: int) -> list[dict]:
    out = [dict(o) for o in order]
    del out[i]
    return out
