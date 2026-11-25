"""Structure-card thresholds — ONE place for all of them.

Provisional — from the UI brief (PRPs/arrange/Tab 1.md + PRPs/archive/2026-11-25_arrange-m1-m3.md "Structure checks"); tune
from the test set (Planning notes "Test set and open checks"). Changing a value here changes what the
card says, so bump PREP_VERSION in arrange/__init__.py when a change should re-prep stored maps."""
from __future__ import annotations

PHRASE_MULTIPLE = 16                 # phrases: every section's bars % 16 == 0
FIRST_DROP_BARS = (97, 129)          # first_drop: 1-indexed bar window considered "on time"
DROP_ENERGY, DRUMS_PRESENT = 0.7, 0.5
DJ_INTRO_BARS = 32                   # dj_intro: bars before the melody and before the first drop
DJ_OUTRO_BARS = 16                   # dj_outro: minimum drums-only outro
BEAT_PHRASE_BARS = 8                 # dj_intro/dj_outro read the kick per 8-bar phrase
BEAT_SHARE = 0.35                    # a phrase "has a beat" at this mean kick share (psy rolling bass masks
                                     # some kicks: a released psytrance master reads 0.35–0.5 where it plays)
DJ_LEAD_IN_BARS = 8                  # dj_intro: a kick that starts within this many bars still counts
DJ_TAIL_BARS = 8                     # dj_outro: a kick-less tail up to this long (a fade) is fine
MELODY_SHARE = 0.25                  # harmonic share at or above this = melody has arrived (approximate)
CONTRAST_DB = 4.0                    # contrast: LUFS(first drop) − LUFS(quietest drums-off section before)
TRANCE_LENGTH_S = (360.0, 540.0)     # length: fallback when genre_config gave no range
LENGTH_TOLERANCE = 0.10              # rules.length: ± share of target_seconds
