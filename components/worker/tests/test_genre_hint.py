"""Upload-form genre hint → phase 2 vocabulary (trance / house / techno / dnb) or None."""
from __future__ import annotations

import pytest

from app.genre_hint import phase2_genre


@pytest.mark.parametrize("hint, expected", [
    ("Trance", "trance"),
    ("  uplifting TRANCE ", "trance"),
    ("Psytrance", "trance"),
    ("Techno", "techno"),
    ("Tech House", "house"),
    ("Deep house", "house"),
    ("Drum & Bass", "dnb"),
    ("drum and bass", "dnb"),
    ("DnB", "dnb"),
    ("d&b", "dnb"),
    ("Jungle", "dnb"),
])
def test_known_families_map_onto_phase2_genres(hint, expected):
    assert phase2_genre(hint) == expected


@pytest.mark.parametrize("hint", ["Hip-Hop", "Pop", "Ambient", "Lo-fi", "", "   ", None, 42])
def test_everything_else_leaves_auto_detection_on(hint):
    assert phase2_genre(hint) is None
