"""Map the song's free-text genre hint onto phase 2's genre vocabulary.

``songs.genre_hint`` is whatever the user typed or picked in the upload form ("Trance", "Drum & Bass",
"uplifting trance", "Lo-fi" …). Phase 2 only knows ``trance / house / techno / dnb / other`` (the same
set ``ReportPhaseEndpoints.ValidGenreHints`` accepts for a genre correction). A hint outside that
vocabulary returns ``None`` so phase 2's own BPM classifier still runs — "Hip-Hop" must not be forced to
"other" at confidence 1.0.
"""
from __future__ import annotations

import re

# Order matters: "tech house" is house, "trance-techno" crossovers read as the first named family.
_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("dnb", re.compile(r"\b(dnb|d\s*&\s*b|d\s*n\s*b|drum\s*(?:&|and|n|'n')\s*bass|jungle|neurofunk|liquid)\b")),
    ("trance", re.compile(r"trance")),
    ("house", re.compile(r"house")),
    ("techno", re.compile(r"techno")),
)


def phase2_genre(hint: object) -> str | None:
    """``"Uplifting Trance"`` → ``"trance"``; unknown / empty → ``None``."""
    if not isinstance(hint, str):
        return None
    text = hint.strip().lower()
    if not text:
        return None
    for genre, pattern in _PATTERNS:
        if pattern.search(text):
            return genre
    return None
