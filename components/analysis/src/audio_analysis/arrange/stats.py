"""Proposal numbers computed from the cut list — never echoed from the LLM."""
from __future__ import annotations

from .daw_plan import _lis


def proposal_stats(song_map: dict, cut_list: dict) -> dict:
    """{old_bars, new_bars, old_seconds, new_seconds, sections_changed}.

    A section counts as changed when it is removed, shortened, repeated, or moved out of the longest run
    of pieces that keeps the original order."""
    song = song_map["song"]
    pieces = cut_list["pieces"]
    secs = song_map["sections"]
    first_full = {}
    for i, p in enumerate(pieces):
        s = next((x for x in secs if x["id"] == p["section"]), None)
        if s and p["src_bar"] == s["start_bar"] and p["bars"] == s["bars"] and p["section"] not in first_full:
            first_full[p["section"]] = i
    idx = sorted(first_full.values())
    in_order = {pieces[idx[k]]["section"] for k in _lis([pieces[i]["src_bar"] for i in idx])}
    changed = 0
    for s in secs:
        uses = [p for p in pieces if p["section"] == s["id"]]
        whole_once = len(uses) == 1 and s["id"] in first_full
        if not (whole_once and s["id"] in in_order):
            changed += 1
    return {"old_bars": int(song["bars"]), "new_bars": int(cut_list["total_bars"]),
            "old_seconds": round(float(song["seconds"]), 2), "new_seconds": round(float(cut_list["seconds"]), 2),
            "sections_changed": changed}
