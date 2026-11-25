"""The chord cycle of a mixdown from the bass — ported from TranceGen splice/cycle.py, plus a credibility check.

The cycle is the shortest period (in bars) at which the bass-band chroma repeats as well as it ever does.
On the reference test song the port returned 1 bar (a flat, kick-dominated bass band repeats every bar),
which would let pieces be cut anywhere. So a period under MIN_CREDIBLE bars, or candidates whose similarities
barely differ (nothing actually repeats more than anything else), falls back to FALLBACK_BARS."""
from __future__ import annotations

from typing import Optional

import numpy as np

from . import grid as grid_mod
from .models import Cycle, Grid

CANDIDATES = (1, 2, 4, 8, 16, 32)
CLOSE = 0.03         # a shorter period this close to the best similarity is the cycle
MIN_CREDIBLE = 4     # provisional: a cycle shorter than this is not a chord cycle we trust
MIN_SPREAD = 0.02    # provisional: best − worst candidate similarity under this = no real repetition
FALLBACK_BARS = 8


def cycle_from_bar_chroma(bars: np.ndarray) -> Cycle:
    """bars: (n_bars, 12) bass chroma per bar."""
    n = len(bars)
    norms = np.linalg.norm(bars, axis=1)
    unit = bars / (norms[:, None] + 1e-9)
    live = norms > 1e-6
    sims: dict[int, float] = {}
    for p in CANDIDATES:
        if p > n // 2:
            break
        ok = live[:-p] & live[p:]
        if not ok.any():
            continue
        dots = np.sum(unit[:-p] * unit[p:], axis=1)[ok]
        sims[p] = round(float(dots.mean()), 4)
    if not sims:
        return Cycle(bars=FALLBACK_BARS, similarity={}, source="fallback")
    best = max(sims.values())
    period = min(p for p, s in sims.items() if s >= best - CLOSE)
    spread = best - min(sims.values())
    if period < MIN_CREDIBLE or spread < MIN_SPREAD:
        return Cycle(bars=FALLBACK_BARS, similarity=sims, source="fallback")
    return Cycle(bars=period, similarity=sims, source="detected")


def find_cycle(y: np.ndarray, sr: int, grid: Grid, user_bars: Optional[int] = None) -> Cycle:
    if user_bars:
        return Cycle(bars=int(user_bars), similarity={}, source="user")
    y = np.asarray(y, dtype=np.float32)
    beats = grid_mod.beat_chroma(y, sr, grid.beat_s, grid.downbeat_s, grid.bars * 4)
    bars = beats.reshape(grid.bars, 4, 12).mean(axis=1)
    return cycle_from_bar_chroma(bars)
