"""An order becomes a cut list — ported from TranceGen splice/cutlist.py and extended with offsets (a piece
can reuse any unit-aligned bar range of a section) and per-join settings stored on the cut list, so one
join can be re-rendered with different settings without asking the Arranger again.

Shape (frozen): {pieces:[{section, src_bar, bars, dst_bar}], joins:[{at_dst_bar, crossfade_ms, tail_beats,
tail_gain_db, reverse_swell}], total_bars, seconds}; len(joins) == len(pieces) - 1."""
from __future__ import annotations

from typing import Any, Optional

from . import join_defaults as jd
from .models import JoinSettings, mmss
from .ops import normalize_order

_CAMEL = {"crossfadeMs": "crossfade_ms", "tailBeats": "tail_beats", "tailGainDb": "tail_gain_db",
          "reverseSwell": "reverse_swell"}


def _clamp(v: float, lo_hi: tuple[float, float]) -> float:
    return float(min(lo_hi[1], max(lo_hi[0], v)))


def join_settings(base: Optional[dict] = None, override: Optional[dict] = None) -> JoinSettings:
    """Defaults ← base ← override (snake_case or the BFF's camelCase keys), clamped to the safe ranges."""
    d: dict[str, Any] = {**jd.DEFAULT_JOIN.to_dict(0)}
    for src in (base or {}, override or {}):
        for k, v in src.items():
            k = _CAMEL.get(k, k)
            if k in d and v is not None:
                d[k] = v
    s = JoinSettings.from_dict(d)
    return JoinSettings(crossfade_ms=_clamp(s.crossfade_ms, jd.CROSSFADE_MS),
                        tail_beats=_clamp(s.tail_beats, jd.TAIL_BEATS),
                        tail_gain_db=_clamp(s.tail_gain_db, jd.TAIL_GAIN_DB), reverse_swell=s.reverse_swell)


def build_cut_list(song_map: dict, order: list[dict],
                   join_overrides: Optional[dict[int, dict]] = None) -> dict:
    """Raises OrderError (unit rule) with a user-facing reason."""
    items = normalize_order(song_map, order)
    secs = {s["id"]: s for s in song_map["sections"]}
    bar_s = float(song_map["song"]["bar_s"])
    overrides = {int(k): v for k, v in (join_overrides or {}).items()}
    pieces, dst = [], 0
    for it in items:
        src = int(secs[it["section"]]["start_bar"]) + int(it["offset"])
        pieces.append({"section": it["section"], "src_bar": src, "bars": int(it["bars"]), "dst_bar": dst})
        dst += int(it["bars"])
    joins = [join_settings(None, overrides.get(i)).to_dict(pieces[i + 1]["dst_bar"])
             for i in range(len(pieces) - 1)]
    return {"pieces": pieces, "joins": joins, "total_bars": dst, "seconds": round(dst * bar_s, 3)}


def with_join(cut_list: dict, join_index: int, settings: dict) -> dict:
    """A copy of the cut list with one join's settings overridden (the re-render-one-join path)."""
    joins = cut_list.get("joins") or []
    if not 0 <= int(join_index) < len(joins):
        raise IndexError(f"join {join_index} does not exist; this cut list has {len(joins)} joins")
    out = {**cut_list, "pieces": [dict(p) for p in cut_list["pieces"]], "joins": [dict(j) for j in joins]}
    cur = out["joins"][int(join_index)]
    out["joins"][int(join_index)] = join_settings(cur, settings).to_dict(int(cur["at_dst_bar"]))
    return out


def section_list_text(song_map: dict, cut_list: dict) -> str:
    """One line per piece for setting locators by hand: "bar\\tlabel\\tm:ss", bars counted from 1 the way a
    DAW shows them, times in the proposal render (which starts on bar 1)."""
    labels = {s["id"]: s.get("label") or s["id"] for s in song_map["sections"]}
    bar_s = float(song_map["song"]["bar_s"])
    return "".join(f"{p['dst_bar'] + 1}\t{labels.get(p['section'], p['section'])}\t{mmss(p['dst_bar'] * bar_s)}\n"
                   for p in cut_list["pieces"])
