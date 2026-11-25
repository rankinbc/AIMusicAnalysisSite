"""prepare_song_map: one pass over a mix → the song map (contract: PRPs/archive/2026-11-25_arrange-m1-m3.md "Song map").

Decode once at 44.1 kHz (LUFS and, later, the render use it); everything else runs on a 22.05 kHz mono copy
so an 8-minute track preps in seconds, not minutes."""
from __future__ import annotations

import copy
from typing import Optional

import numpy as np

from . import boundaries as bnd
from . import check_config as cfg
from .audio_io import FEATURE_SR, SR, load_44k, mono_22k
from .checks import structure_checks
from .cycle import FALLBACK_BARS, find_cycle
from .features import bar_features
from .grid import _lowband, find_grid
from .models import Grid, Section, mmss

PREP_VERSION = 2  # 2: kick_bars + kick-based DJ checks, complete-linkage alike (2026-11-24)
MIN_BARS = 16
CAPABILITIES = ("mix_only", "stems", "als", "als_stems")
WEAK_KICK = 0.5           # kick_agreement under this → whole-section moves only (the grid may be off)
WEAK_SECTIONS, WEAK_MIN_BARS = 3, 64
DIFF_DURATION, DIFF_LOW_DB = 0.10, 6.0
LUFS_FLOOR = -70.0


def _lufs(audio: np.ndarray, a: int, b: int) -> Optional[float]:
    import pyloudnorm as pyln

    seg = audio[:, max(0, a): max(0, b)]
    if seg.shape[1] < int(0.5 * SR):
        return None
    # pyloudnorm wants (samples, channels) float64 — librosa-style (channels, samples) reads silently wrong
    value = pyln.Meter(SR).integrated_loudness(seg.T.astype(np.float64))
    if not np.isfinite(value):
        return None
    return round(max(LUFS_FLOOR, float(value)), 2)


def _grid_override(user_edits: dict) -> tuple[Optional[float], Optional[float]]:
    g = user_edits.get("grid") or {}
    tempo = g.get("tempo")
    db = g.get("downbeat_s", g.get("downbeatS"))
    return (float(tempo) if tempo else None), (float(db) if db is not None else None)


def _cut_mode(grid: Grid, used: str, novelty_starts: list[int]) -> str:
    if grid.kick_agreement < WEAK_KICK:
        return "whole_sections"
    if used != "user" and len(novelty_starts) < WEAK_SECTIONS and grid.bars > WEAK_MIN_BARS:
        return "whole_sections"
    return "full"


def version_diff(previous_map: Optional[dict], song_map: dict) -> list[dict]:
    """What changed since the previous version's prep: length ±10 %, low end down > 6 dB, section count."""
    if not previous_map or not previous_map.get("song"):
        return []
    out: list[dict] = []
    old, new = previous_map["song"], song_map["song"]
    o_s, n_s = float(old.get("seconds") or 0), float(new["seconds"])
    if o_s > 0 and abs(n_s - o_s) / o_s > DIFF_DURATION:
        pct = (n_s - o_s) / o_s * 100.0
        out.append({"kind": "duration", "message": f"Length changed {mmss(o_s)} → {mmss(n_s)} ({pct:+.0f} %).",
                    "numbers": {"old_seconds": round(o_s, 2), "new_seconds": round(n_s, 2)}})
    if old.get("low_db") is not None and new.get("low_db") is not None:
        drop = float(old["low_db"]) - float(new["low_db"])
        if drop > DIFF_LOW_DB:
            out.append({"kind": "low_end", "message": f"Low end (under 120 Hz) is {drop:.1f} dB quieter than "
                        "the previous version.", "numbers": {"drop_db": round(drop, 2)}})
    o_n, n_n = len(previous_map.get("sections") or []), len(song_map["sections"])
    if o_n and o_n != n_n:
        out.append({"kind": "sections", "message": f"Sections: {o_n} → {n_n}.",
                    "numbers": {"old": o_n, "new": n_n}})
    return out


def apply_overlay(song_map: dict, user_edits: Optional[dict]) -> dict:
    """A copy with the user's renames / best / locked marks applied (never stored in song_map itself)."""
    out = copy.deepcopy(song_map)
    edits = user_edits or {}
    renames = edits.get("renames") or {}
    best = edits.get("best")
    locked = set(edits.get("locked") or [])
    for s in out.get("sections", []):
        label = renames.get(s["id"])
        s["label"] = str(label).strip() if label and str(label).strip() else s["id"]
        s["best"] = best == s["id"]
        s["locked"] = s["id"] in locked
    return out


def prepare_song_map(audio_path: str, *, capability: str, stem_count: int = 0, track_count: int = 0,
                     key: Optional[str] = None, genre: Optional[str] = None,
                     length_range: Optional[tuple[float, float]] = None,
                     user_edits: Optional[dict] = None, previous_map: Optional[dict] = None) -> dict:
    if capability not in CAPABILITIES:
        raise ValueError(f"unknown capability {capability!r}; expected one of {', '.join(CAPABILITIES)}")
    edits = user_edits or {}
    audio = load_44k(audio_path)
    if audio.shape[1] == 0 or not np.isfinite(audio).all():
        raise ValueError("audio is empty or not finite")
    seconds = audio.shape[1] / SR
    y = mono_22k(audio)
    tempo, downbeat = _grid_override(edits)
    grid = find_grid(y, FEATURE_SR, tempo=tempo, downbeat_s=downbeat)
    if grid.bars < MIN_BARS:
        raise ValueError(f"too short to arrange: {grid.bars} bars (needs {MIN_BARS})")
    low = _lowband(y, FEATURE_SR)
    feats = bar_features(y, FEATURE_SR, grid, low=low)
    cycle = find_cycle(y, FEATURE_SR, grid, user_bars=edits.get("cycle_bars"))
    unit = cycle.bars if cycle.source != "fallback" and cycle.bars >= 4 else FALLBACK_BARS
    chosen = bnd.choose(feats, edits.get("boundaries"))
    sections: list[Section] = bnd.annotate(chosen["starts"], feats)
    for s in sections:
        a = int(round(grid.bar_time(s.start_bar) * SR))
        b = int(round(grid.bar_time(s.start_bar + s.bars) * SR))
        s.lufs = _lufs(audio, a, b)
    is_trance = bool(genre) and "trance" in str(genre).lower()
    song = {
        "tempo": grid.tempo, "downbeat_s": grid.downbeat_s, "bars": grid.bars,
        "bar_s": round(grid.bar_s, 6), "seconds": round(seconds, 3), "key": key, "genre": genre,
        "is_trance": is_trance, "kick_agreement": grid.kick_agreement, "cycle_bars": int(cycle.bars),
        "cycle_source": cycle.source, "unit_bars": int(unit),
        "cut_mode": _cut_mode(grid, chosen["used"], chosen["novelty"]),
        "capability": capability, "stem_count": int(stem_count), "track_count": int(track_count),
        "edit_scope": "sections",
        # additive (not in the UI contract): what version_diff and the genre_length rule read later
        "low_db": round(feats.low_db, 2),
        "length_range": [float(length_range[0]), float(length_range[1])] if length_range else None,
    }
    song_map = {
        "prep_version": PREP_VERSION,
        "song": song,
        "sections": [s.to_dict() for s in sections],
        "energy_bars": [round(float(v), 3) for v in feats.energy],
        "harmonic_bars": [round(float(v), 3) for v in feats.harmonic],
        "kick_bars": [round(float(v), 3) for v in feats.kick],
        "boundaries": {k: chosen[k] for k in ("used", "novelty", "loudness", "user")},
        "checks": [],
        "version_diff": [],
    }
    rng = (float(length_range[0]), float(length_range[1])) if length_range else None
    song_map["checks"] = structure_checks(song_map, rng or (cfg.TRANCE_LENGTH_S if is_trance else None))
    song_map["version_diff"] = version_diff(previous_map, song_map)
    return song_map
