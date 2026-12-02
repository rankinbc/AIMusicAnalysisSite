"""Join defaults and renderer constants. Provisional — the owner's ears decide (PRP "Risks"): tune
ABRUPT_EXCESS and the defaults on the test set. Bump RENDER_VERSION whenever the renderer's output for the
same cut list changes (it is stored on every render row)."""
from __future__ import annotations

from .models import JoinSettings

RENDER_VERSION = 2
# A plain splice on the downbeat. On a mix, "the outgoing source past its end" is the ORIGINAL'S NEXT BAR
# (kick and bass included), so a ring-out is opt-in per join and never the default.
DEFAULT_JOIN = JoinSettings(crossfade_ms=20.0, tail_beats=0.0, tail_gain_db=-3.0, reverse_swell=False)

CROSSFADE_MS = (10.0, 30.0)   # equal-power crossfade centred on the bar line, clamped to this range
TAIL_BEATS = (0.0, 4.0)       # outgoing ring-out under the incoming piece
TAIL_GAIN_DB = (-24.0, 0.0)
FINAL_RINGOUT_BARS = 1        # the last piece keeps playing (fading) this long after the arrangement ends
EDGE_S = 0.005                # the file's own first and last 5 ms are faded
TAIL_LOW_CUT_HZ = 200.0       # a ring-out keeps only content above this; lows follow the no-tail crossfade
LIMIT_WINDOW_MS = 20.0        # limiter smoothing; gain is held over twice this
DITHER_SEED = 0x5EED          # seeded TPDF dither: the same cut list always gives the same samples

# join_score: deltas 1 beat before vs after a join are normalised by these and the max is `raw`
NORM_LEVEL_DB, NORM_CENTROID_OCT, NORM_LOW_DB = 6.0, 0.5, 6.0
CHROMA_BAND_HZ = (80.0, 2000.0)   # pitch-class profile band (above kick fundamentals)
NORM_CHROMA_DIST = 0.5            # provisional: 1 − cosine of the two profiles is normalised by this
LOW_SCORE_HZ = 150.0
ABRUPT_EXCESS = 0.5           # raw − baseline at or above this = the abrupt-join tick
