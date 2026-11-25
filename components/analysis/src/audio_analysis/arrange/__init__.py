"""SPECTR Arrange — measured song maps and mix-only rearrangement of the user's own audio.

FROZEN public API (PRPs/archive/2026-11-25_arrange-m1-m3.md "Python API of audio_analysis.arrange"): the worker calls only the
names exported here. Everything moves on bar lines of a measured grid; the AI never hears audio and never
writes music — it reorders, shortens, repeats and removes pieces of the user's mix."""
from __future__ import annotations

from .cutlist import build_cut_list, section_list_text, with_join
from .daw_plan import daw_plan
from .join_defaults import RENDER_VERSION
from .models import OrderError
from .ops import normalize_order, original_order
from .render import render_cut_list
from .rules import check_rules, new_breaks
from .songmap import PREP_VERSION, apply_overlay, prepare_song_map
from .stats import proposal_stats

__all__ = [
    "PREP_VERSION",
    "RENDER_VERSION",
    "OrderError",
    "prepare_song_map",
    "apply_overlay",
    "original_order",
    "normalize_order",
    "build_cut_list",
    "with_join",
    "check_rules",
    "new_breaks",
    "proposal_stats",
    "render_cut_list",
    "daw_plan",
    "section_list_text",
]
