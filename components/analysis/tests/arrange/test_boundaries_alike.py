"""_alike: complete-linkage grouping of sections whose mean features point the same way."""
from __future__ import annotations

import numpy as np

from audio_analysis.arrange.boundaries import ALIKE_COS, _alike
from audio_analysis.arrange.models import Section


def _rows(n: int, bars: int = 8) -> list[Section]:
    return [Section(id=chr(65 + i), label=chr(65 + i), kind_guess="groove", start_bar=i * bars, bars=bars,
                    energy=0.5, drums=0.5) for i in range(n)]


def _features(vectors: list[list[float]], bars: int = 8) -> np.ndarray:
    return np.vstack([np.tile(np.asarray(v, float), (bars, 1)) for v in vectors])


def test_identical_sections_pair_and_different_ones_do_not():
    rows = _rows(3)
    _alike(rows, _features([[1, 0, 0], [0, 1, 0], [1, 0.05, 0]]))
    assert rows[0].alike == ["C"] and rows[2].alike == ["A"] and rows[1].alike == []


def test_a_chain_of_near_neighbours_does_not_snowball():
    # A≈B and B≈C clear the bar, but A and C do not — complete linkage keeps C out of A's group.
    a = np.array([1.0, 0.0])
    ang = np.arccos(ALIKE_COS) * 0.9
    b = np.array([np.cos(ang), np.sin(ang)])
    c = np.array([np.cos(2 * ang), np.sin(2 * ang)])
    rows = _rows(3)
    _alike(rows, _features([a.tolist(), b.tolist(), c.tolist()]))
    groups = {tuple(sorted([r.id] + r.alike)) for r in rows}
    assert ("A", "B", "C") not in groups
    assert all(len(g) <= 2 for g in groups)


def test_single_section_has_no_alike():
    rows = _rows(1)
    _alike(rows, _features([[1, 2, 3]]))
    assert rows[0].alike == []
