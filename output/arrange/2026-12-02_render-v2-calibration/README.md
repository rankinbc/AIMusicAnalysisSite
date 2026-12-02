# Render v2 calibration — listening set (2026-12-02)

For the owner to A/B by ear. Nothing here claims the joins sound clean; the numbers only say what the
scorer measured.

## What is here

- `<track>_<order>_v1_joins.flac` — the old renderer (commit 82809b2: 1-beat full-band ring-out at -3 dB,
  hard clip, no dither).
- `<track>_<order>_v2_joins.flac` — the new renderer (plain splice, source-peak limiter, dithered 16-bit).
- Each file is a reel: 4 bars before and 4 bars after every **changed** join, with half a second of silence
  between joins. The join itself lands halfway through each clip. `scores_v*.json` → `reel` lists the bar
  and the time of each join inside the reel and inside the full render.
- `scores_v1.json`, `scores_v2.json` — join scores per render. `scores_v2.json` also has
  `v1_rescored_with_v2` (the old audio measured by the new scorer) and `limited_ms`.
- `maps/` — the song maps used (exported from `arrange_preps`). `probe.py` — the script.

Tracks: Paraglide, song "46" v4 and v6 (owner bounces), Night Circuit. Magnetic Fields was not used: it has
no ready song map in the dev DB.

Orders: `a_drums_first` (first drum-led section moved to the front), `b_swap` (two non-adjacent middle
sections swapped), `c_remove` (one middle section removed).

## Results

| Track | Order | Changed joins | Abrupt: v1 (old scorer) | v1 audio, new scorer | v2 |
|---|---|---|---|---|---|
| 46 v4 | a_drums_first | 2 | 0 | 0 | 0 |
| 46 v4 | b_swap | 4 | 1 | 1 | 0 |
| 46 v4 | c_remove | 1 | 0 | 1 | 0 |
| 46 v6 | a_drums_first | 2 | 0 | 0 | 0 |
| 46 v6 | b_swap | 4 | 0 | 0 | 0 |
| 46 v6 | c_remove | 1 | 0 | 0 | 0 |
| Night Circuit | a_drums_first | 2 | 0 | 0 | 0 |
| Night Circuit | b_swap | 4 | 0 | 0 | 0 |
| Night Circuit | c_remove | 1 | 0 | 0 | 0 |
| Paraglide | a_drums_first | 2 | 1 | 1 | 1 |
| Paraglide | b_swap | 4 | 3 | 4 | 2 |
| Paraglide | c_remove | 1 | 0 | 0 | 1 |

- The new scorer finds more in the old audio than the old scorer did (7 vs 5 flags): it now measures the
  overlap beat the old one skipped.
- The identity order (the song as it is) flags nothing on any track, on either renderer.
- `limited_ms` is 0.0 on every v2 render: a plain splice never exceeds the source peak, so the limiter did
  not touch a sample.

## `NORM_CHROMA_DIST`

Kept at **0.5**. Across the 69 joins the originals already have, `chroma_dist` has median 0.33, 90th
percentile 0.67, maximum 0.92 — and none of them flag, because a join is only abrupt relative to the song's
own roughest boundary. Of the four joins v2 flags, three are driven by the brightness jump
(`centroid_oct` 0.9–1.8) with a low key term (0.12–0.34); only Paraglide `a_drums_first` bar 17 has a high
key term (0.84), and it also has a 12.7 dB level jump. So in this set the key term never flags a join on its
own, and there is no evidence for moving it; the owner's ears on the Paraglide files are the real test.

## Worth listening to first

1. `paraglide_b_swap` v1 vs v2 — the most flags on both; the low-end doubling of v1 should be most audible.
2. `46-v4_b_swap` v1 vs v2 — v1 flags one join, v2 none.
3. `paraglide_c_remove` v1 vs v2 — the one case where v2 flags a join that v1 did not (bar 113, a brightness jump).
