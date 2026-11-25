"""Section boundaries of a mixdown, on 8-bar lines.

LEAD: a self-similarity novelty detector (Foote checkerboard) on per-bar features — z-scored MFCC (timbre),
chroma (harmony), rms dB, kick share and hats dB. It hears a change of *what plays*, so it still splits a
loud, flat master whose loudness never moves.
SECOND OPINION: trancegen's loudness+kick+hats grouping (splice/sections.py + references/quick.py
cut_sections). On the reference song it merged bars 113–248 into one 136-bar "breakdown", so it does not
lead; it supplies the energy/drums numbers and the kind guess for whatever boundaries are in use.
"""
from __future__ import annotations

from typing import Optional

import numpy as np
from scipy.signal import find_peaks

from .features import BarFeatures
from .models import Section

PHRASE_BARS = 8
KERNEL_BARS = 8          # checkerboard half-width
MIN_SIDE = 4             # a boundary needs at least this many bars on each side to be scored
MIN_SECTION = 8
NOVELTY_MIN = 0.25       # provisional absolute floor on peak prominence (curve spans roughly 0–4)
ANCHOR = 0.5             # constant extra dimension: near-identical bars (a flat signal) read as similar
# Per-group std floors, in each feature's own units: a feature that barely moves must not be blown up to
# unit variance by the z-score (that is what makes a flat loop look like random sections).
STD_FLOOR = {"mfcc": 2.0, "chroma": 0.05, "rms_db": 1.5, "kick": 0.1, "hats_db": 2.0}
ALIKE_COS = 0.85        # complete linkage — see _alike
# trancegen cut_sections / find_sections constants
NOVELTY_STEP = 0.2       # a phrase this much louder or quieter than the one before starts a new section
MAX_SECTIONS = 16
DROP_ENERGY, DRUMS_PRESENT = 0.7, 0.5
BUILD_MAX_BARS, BUILD_RISE = 16, 0.05


def feature_matrix(f: BarFeatures) -> np.ndarray:
    """(bars, d) z-scored features, each group weighted to unit total variance."""
    groups = {"mfcc": f.mfcc, "chroma": f.chroma, "rms_db": f.rms_db[:, None], "kick": f.kick[:, None],
              "hats_db": f.hats_db[:, None]}
    cols = []
    for name, x in groups.items():
        x = np.asarray(x, float)
        std = np.maximum(x.std(axis=0), STD_FLOOR[name])
        cols.append((x - x.mean(axis=0)) / std / np.sqrt(x.shape[1]))
    return np.hstack(cols)


def self_similarity(x: np.ndarray) -> np.ndarray:
    a = np.hstack([x, np.full((len(x), 1), ANCHOR)])
    unit = a / (np.linalg.norm(a, axis=1, keepdims=True) + 1e-12)
    return unit @ unit.T


def _wmean(s: np.ndarray, a: np.ndarray, c: np.ndarray) -> float:
    return float(a @ s @ c) / float(a.sum() * c.sum())


def novelty_curve(sim: np.ndarray, width: int = KERNEL_BARS) -> np.ndarray:
    """Foote novelty at each bar line b (between bar b-1 and b): within-past + within-future − 2·cross,
    Gaussian-tapered, using whatever bars exist on each side (zero where fewer than MIN_SIDE)."""
    n = len(sim)
    out = np.zeros(n)
    sigma = width / 2.0
    for b in range(MIN_SIDE, n - MIN_SIDE + 1):
        lo, hi = max(0, b - width), min(n, b + width)
        idx = np.arange(lo, hi)
        w = np.exp(-0.5 * ((idx - (b - 0.5)) / sigma) ** 2)
        past, fut = idx < b, idx >= b
        wp, wf = w[past], w[fut]
        s_pp = sim[np.ix_(idx[past], idx[past])]
        s_ff = sim[np.ix_(idx[fut], idx[fut])]
        s_pf = sim[np.ix_(idx[past], idx[fut])]
        out[b] = _wmean(s_pp, wp, wp) + _wmean(s_ff, wf, wf) - 2.0 * _wmean(s_pf, wp, wf)
    return out


def _snap(bars: list[int], n_bars: int) -> list[int]:
    starts = {0}
    for b in bars:
        s = int(np.floor(b / PHRASE_BARS + 0.5)) * PHRASE_BARS
        if MIN_SECTION <= s <= n_bars - MIN_SECTION:
            starts.add(s)
    return sorted(starts)


def novelty(f: BarFeatures) -> tuple[list[int], np.ndarray]:
    """Section start bars (incl. 0) from the novelty detector, and the curve itself."""
    n = f.bars
    if n < 2 * MIN_SIDE:
        return [0], np.zeros(n)
    curve = novelty_curve(self_similarity(feature_matrix(f)))
    valid = curve[MIN_SIDE: n - MIN_SIDE + 1]
    med = float(np.median(valid))
    mad = float(np.median(np.abs(valid - med)))
    thr = max(med + mad, NOVELTY_MIN)
    peaks, _ = find_peaks(curve, distance=PHRASE_BARS, prominence=thr)
    return _snap([int(p) for p in peaks], n), curve


def loudness_starts(score: np.ndarray) -> list[int]:
    """trancegen cut_sections: whole 8-bar phrases; a section starts where the phrase energy jumps."""
    n = len(score)
    if n == 0:
        return [0]
    phrases = [float(np.mean(score[i:i + PHRASE_BARS])) for i in range(0, n, PHRASE_BARS)]
    top = max(phrases)
    norm = [p / top if top > 0 else 0.0 for p in phrases]
    groups: list[list[int]] = [[0]]
    for i in range(1, len(norm)):
        if abs(norm[i] - norm[i - 1]) >= NOVELTY_STEP:
            groups.append([i])
        else:
            groups[-1].append(i)
    while len(groups) > MAX_SECTIONS:  # merge the two neighbours closest in energy
        means = [np.mean([norm[i] for i in g]) for g in groups]
        j = min(range(len(groups) - 1), key=lambda k: abs(means[k] - means[k + 1]))
        groups[j:j + 2] = [groups[j] + groups[j + 1]]
    starts = [g[0] * PHRASE_BARS for g in groups]
    # a ragged last phrase shorter than a section folds into the one before
    return [s for s in starts if s == 0 or n - s >= MIN_SECTION] or [0]


def clean_user_starts(starts: list, n_bars: int) -> list[int]:
    """User section starts → sorted unique ints in [0, n_bars), always including 0."""
    out = {0}
    for b in starts or []:
        b = int(b)
        if 0 <= b < n_bars:
            out.add(b)
    return sorted(out)


def section_ids(n: int) -> list[str]:
    """A..Z, AA, AB, … — neutral names; colour comes from the kind guess."""
    out = []
    for i in range(n):
        name, k = "", i
        while True:
            name = chr(ord("A") + k % 26) + name
            k = k // 26 - 1
            if k < 0:
                break
        out.append(name)
    return out


def _kind(i: int, count: int, energy: float, drums: float) -> str:
    """trancegen find_sections: a phrase without kicks is a breakdown whatever its loudness."""
    first, last = i == 0, i == count - 1
    if drums < DRUMS_PRESENT:
        return "intro" if first and count > 1 else "outro" if last and count > 1 else "breakdown"
    if energy >= DROP_ENERGY:
        return "drop"
    if first and count > 1:
        return "intro"
    if last and count > 1:
        return "outro"
    return "groove"


def _rising(curve: np.ndarray) -> bool:
    if len(curve) < 2:
        return False
    half = len(curve) // 2
    return float(curve[half:].mean()) - float(curve[:half].mean()) >= BUILD_RISE


def annotate(starts: list[int], f: BarFeatures) -> list[Section]:
    """Sections for the given starts, each with energy/drums/kind measured over its own bars."""
    n = f.bars
    starts = [s for s in sorted(set(starts)) if 0 <= s < n] or [0]
    if starts[0] != 0:
        starts = [0] + starts
    ends = starts[1:] + [n]
    ids = section_ids(len(starts))
    rows = []
    for i, (a, b) in enumerate(zip(starts, ends)):
        energy = float(np.mean(f.energy[a:b]))
        drums = float(np.mean(f.kick[a:b]))
        rows.append(Section(id=ids[i], label=ids[i], kind_guess=_kind(i, len(starts), energy, drums),
                            start_bar=a, bars=b - a, energy=round(energy, 3), drums=round(drums, 3)))
    for i, s in enumerate(rows[:-1]):  # a short rising section right before a drop is its build
        nxt = rows[i + 1]
        if (i > 0 and s.kind_guess != "drop" and nxt.kind_guess == "drop" and s.bars <= BUILD_MAX_BARS
                and _rising(f.energy[s.start_bar: s.start_bar + s.bars])):
            s.kind_guess = "build"
    _alike(rows, feature_matrix(f))
    return rows


def _alike(rows: list[Section], x: np.ndarray) -> None:
    """Sections that sound alike share a group: complete linkage on the cosine of their mean feature
    vectors — every pair inside a group is at least ALIKE_COS, so a chain of near-neighbours (H≈I≈J
    with H≉J) never snowballs into one "everything loud is alike" group. Pairs merge best-first, so
    the result does not depend on section order.

    Tuned 2026-11-24 on four real trance masters: 0.92 found no pair on a loud, flat 8:49 bounce; 0.85
    pairs the repeated drop halves and the twin breakdowns there and stays quiet elsewhere."""
    n = len(rows)
    if n < 2:
        for s in rows:
            s.alike = []
        return
    means = np.array([x[s.start_bar: s.start_bar + s.bars].mean(axis=0) for s in rows])
    unit = means / (np.linalg.norm(means, axis=1, keepdims=True) + 1e-12)
    sim = unit @ unit.T
    group = list(range(n))
    pairs = sorted(((float(sim[i, j]), i, j) for i in range(n) for j in range(i + 1, n)
                    if sim[i, j] >= ALIKE_COS), reverse=True)
    for _, i, j in pairs:
        gi, gj = group[i], group[j]
        if gi == gj:
            continue
        a = [k for k in range(n) if group[k] == gi]
        b = [k for k in range(n) if group[k] == gj]
        if all(sim[p, q] >= ALIKE_COS for p in a for q in b):
            for k in b:
                group[k] = gi
    for i, s in enumerate(rows):
        s.alike = [o.id for j, o in enumerate(rows) if j != i and group[j] == group[i]]


def choose(f: BarFeatures, user: Optional[list] = None) -> dict:
    """The boundaries block of the song map, plus the starts in use."""
    nov, _ = novelty(f)
    loud = loudness_starts(f.score)
    if user:
        used, starts = "user", clean_user_starts(user, f.bars)
    elif len(nov) == 1 and len(loud) >= 3:
        # novelty heard nothing at all while loudness clearly moves: the second opinion stands in
        used, starts = "loudness", loud
    else:
        used, starts = "novelty", nov
    return {"used": used, "novelty": nov, "loudness": loud, "user": starts if user else None,
            "starts": starts}
