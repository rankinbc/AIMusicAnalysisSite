"""Song map + chat history -> what the Arranger reads.

Split for prompt caching (gateway ``cached_context``): the song map block is
stable for one prep, so it is cached; the per-turn user message carries the
conversation, the kept/latest proposal orders and the request.

The Arranger sees ONLY this text — never audio, notes or raw final_json (PRP
anti-patterns). Bars are 0-indexed in data; everything shown here is 1-indexed.
"""
from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from typing import Any

HISTORY_TURNS = 8
_TURN_CHARS = 600

MODE_RULES = {
    "concise": "MODE concise: `reply` is at most 12 words.",
    "qa": "MODE normal: `reply` is one line.",
    "teach": ("MODE teach: `reply` may be up to 3 sentences that explain WHY the change "
              "works (set-up, hold-back, pay-off, contrast)."),
}


def apply_overlay(song_map: dict, user_edits: dict | None) -> dict:
    """Renames / best / locked from ``arrange_preps.user_edits`` -> a COPY of the
    song map (never written back). Same overlay the BFF applies on GET."""
    out = copy.deepcopy(song_map or {})
    edits = user_edits or {}
    renames = edits.get("renames") or {}
    best = edits.get("best")
    locked = set(edits.get("locked") or [])
    for sec in out.get("sections") or []:
        sid = sec.get("id")
        if sid in renames and str(renames[sid]).strip():
            sec["label"] = str(renames[sid]).strip()
        if "best" in edits:
            sec["best"] = sid == best
        if "locked" in edits:
            sec["locked"] = sid in locked
    return out


def _r(x: Any, nd: int = 2) -> Any:
    return round(float(x), nd) if isinstance(x, (int, float)) else x


def _energy_by_unit(song_map: dict, unit: int) -> list[float]:
    bars = [float(v) for v in song_map.get("energy_bars") or [] if isinstance(v, (int, float))]
    unit = max(1, unit)
    return [round(sum(bars[i:i + unit]) / len(bars[i:i + unit]), 2)
            for i in range(0, len(bars), unit)]


def _edit_rules(song: dict) -> list[str]:
    unit = int(song.get("unit_bars") or 8)
    if song.get("cut_mode") == "whole_sections":
        return [
            "This song's beat grid is weak, so ONLY whole sections can move: every order item "
            "must use offset 0 and the section's full length.",
            "You may reorder, repeat, or leave out whole sections.",
        ]
    return [
        f"Piece offsets and lengths must be multiples of {unit} bars (this song's unit).",
        "A piece can be a whole section or a part of one (offset + bars inside the section).",
        "To run a section longer than it is, repeat it as consecutive items.",
        "You may reorder, shorten, repeat, duplicate, reuse a bar range, or leave sections out.",
    ]


def song_map_context(song_map: dict) -> str:
    """The cached block: the song map in the Arranger's terms."""
    song = song_map.get("song") or {}
    unit = int(song.get("unit_bars") or 8)
    sections = []
    for s in song_map.get("sections") or []:
        start = int(s.get("start_bar") or 0)
        length = int(s.get("bars") or 0)
        sections.append({
            "id": s.get("id"), "label": s.get("label") or s.get("id"),
            "kind_hint": s.get("kind_guess"),
            "bars": f"{start + 1}-{start + length}", "length": length,
            "energy": _r(s.get("energy")), "drums": _r(s.get("drums")),
            "lufs": _r(s.get("lufs"), 1), "alike": s.get("alike") or [],
            "best": bool(s.get("best")), "locked": bool(s.get("locked")),
        })
    payload = {
        "song": {k: song.get(k) for k in (
            "tempo", "bars", "seconds", "key", "genre", "is_trance", "unit_bars", "cycle_bars",
            "cut_mode", "capability")},
        "sections": sections,
        f"energy_per_{unit}_bars": _energy_by_unit(song_map, unit),
        "structure_checks": [
            {"name": c.get("name"), "value": c.get("value"), "note": c.get("note")}
            for c in song_map.get("checks") or [] if c.get("tone") == "yellow"],
    }
    rules = "\n".join(f"- {line}" for line in _edit_rules(song))
    return (
        "SONG MAP (bars are 1-indexed; `kind_hint` is a measured guess, not truth; "
        "offsets inside a section start at 0)\n"
        f"{json.dumps(payload, separators=(',', ':'))}\n\n"
        f"EDIT RULES FOR THIS SONG ({song.get('capability') or 'mix_only'}: whole-mix pieces)\n"
        f"{rules}"
    )


@dataclass
class Turn:
    role: str
    content: str
    proposal_ordinal: int | None = None


@dataclass
class TurnInput:
    request: str
    mode: str = "qa"
    history: list[Turn] = field(default_factory=list)
    kept: tuple[int, list] | None = None        # (ordinal, order)
    latest: tuple[int, list] | None = None      # (ordinal, order)
    answering: str | None = None                # the question text being answered


def _order_text(order: list) -> str:
    return json.dumps([
        {k: item.get(k) for k in ("section", "offset", "bars") if k in item}
        for item in order or [] if isinstance(item, dict)], separators=(",", ":"))


def user_message(turn: TurnInput, *, retry_feedback: str | None = None) -> str:
    parts: list[str] = []
    history = [t for t in turn.history if t.content.strip()][-HISTORY_TURNS:]
    if history:
        lines = []
        for t in history:
            who = "user" if t.role == "user" else "arranger"
            tag = f" [proposal #{t.proposal_ordinal}]" if t.proposal_ordinal else ""
            lines.append(f"{who}: {t.content.strip()[:_TURN_CHARS]}{tag}")
        parts.append("CONVERSATION SO FAR (oldest first)\n" + "\n".join(lines))
    if turn.kept is not None:
        parts.append(f"KEPT PROPOSAL #{turn.kept[0]} order: {_order_text(turn.kept[1])}")
    if turn.latest is not None and (turn.kept is None or turn.latest[0] != turn.kept[0]):
        parts.append(f"LATEST PROPOSAL #{turn.latest[0]} order: {_order_text(turn.latest[1])}")
    if turn.latest is not None:
        parts.append(f"If the request asks for another option, give a meaningfully different "
                     f"proposal from #{turn.latest[0]}.")
    if turn.answering:
        parts.append(f"THE USER IS ANSWERING YOUR QUESTION: {turn.answering}")
    parts.append(f"REQUEST: {turn.request.strip()}")
    parts.append(MODE_RULES.get(turn.mode, MODE_RULES["qa"]))
    if retry_feedback:
        parts.append(
            "YOUR PREVIOUS ANSWER WAS REJECTED:\n"
            f"{retry_feedback}\n"
            "Send a corrected reply as ONE JSON object, nothing else.")
    else:
        parts.append("Answer with ONE JSON object (the reply contract), nothing else.")
    return "\n\n".join(parts)
