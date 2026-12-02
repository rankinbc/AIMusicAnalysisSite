name: "SPECTR Arrange — trust pass + Hear the change"
description: |
  Make Arrange proposals sound clean at every join and let the user hear what changed in about 30 seconds.
  Renderer and join-score fixes (render v2), a calmer failed-turn path in the Arranger chat, a beat-aware
  equal-power A/B flip, the Seam Reel ("Hear the changes"), more transport keys, and Ears First (warnings fade
  in only after you've listened). Follows PRPs/archive/2026-11-25_arrange-m1-m3.md (M1–M3, commit 82809b2).

---

## Goal

A producer opens `/arrange/$versionId` on a proposal and:

1. **Hears clean joins.** On a mix, no join doubles the kick or bass, nothing clips at a seam, and the
   abrupt-join "!" fires for the artifacts people actually hear (overlap doubling, key clash).
2. **Hears the change in about 30 seconds.** One button ("Hear the changes · N") plays ±4 bars around every
   changed join, back to back. Flipping to the Original inside a clip plays how the original flowed at that
   spot. The keyboard covers it: Space, A, R, `[` `]`, 1–9.
3. **Listens before reading.** The abrupt ticks and soft rule notes are dimmed, never hidden, until the
   proposal has actually been heard. Then they fade in.
4. **Is never stranded.** A failed Arranger turn shows a card with **Try again** that re-sends the same
   request. A raw one-liner is no longer the only thing in the thread.

## Why

- Brainstorm `_bmad-output/brainstorming/brainstorming-session-2026-12-02-1316.md` (5 voices, 192 ideas;
  local and git-ignored). North star: *"plug in a poorly arranged song and walk away motivated to make the
  next version."* A join that smears or an error that dead-ends ends motivation before any feature can
  help. This PRP is the session's #1 bet (trust sprint) plus #3 (hear the change). The Seam Reel was the
  single idea all five voices reached on their own.
- Three renderer defects were verified in code during the session (see "Verified current behaviour"). They
  affect every non-contiguous join today, and the owner hasn't judged joins by ear yet (an open item from
  the M1–M3 PRP), so fix them before that listening pass.
- Additive only (memory `spectr-coaching-product-philosophy`): no report, Coach, Listen or upload changes.

## What (user-visible behaviour)

- New proposals render as **render v2**: a plain equal-power splice on the downbeat by default (no
  ring-out). Any explicit ring-out keeps only its content above about 200 Hz. A seam that would go over the
  source's own peak is limited back to it. Output is 16-bit FLAC with TPDF dither. Old proposals keep their
  r1 renders (no backfill).
- The join score gains a **key-clash term** (`chroma_dist`). When a ring-out is set, it also measures the
  **overlap beat**.
- **Arranger chat:** the latest failed assistant turn renders as a calm card (its stored text, plus "Your
  request is still here.") with a **Try again** button that re-sends the user message before it, in that
  message's mode. The banner below the thread stays.
- **Top bar:** the key reads `D minor`, not `D min`. The brainstorm's "0 min" defect was a misreading of
  `D min` in the mono font: no length bug exists, so this is only a readability tweak.
- **A/B flip:** an equal-power crossfade, landing **on the next beat** while playing (toggle "on the beat"
  in the transport, default on, remembered in localStorage).
- **Seam Reel:**
  - "Hear the changes · N" on the active proposal card and in the transport.
  - It plays each clip and steps to the next after a 250 ms breath. The transport shows
    `change i / N · bar X` with prev/next and stop.
  - Clicking an abrupt "!" tick starts the reel at that clip.
  - Pressing **A** during a clip flips at the same musical spot and keeps the clip's remaining length.
- **Keys** (ignored while typing in an input): Space play/pause (existing), A flip (existing), **R**
  start/stop the reel, **`[` / `]`** previous/next section (or previous/next clip while the reel runs),
  **1–9** jump to the Nth section of what you're hearing. Tab is never captured.
- **Ears First:**
  - Until about 3 s of the proposal side have actually played, its abrupt ticks are dimmed.
  - The stage status line says "N things to check by ear · they show once you've listened" instead of the
    abrupt line and the soft notes.
  - Hard rule breaks always show.
  - "Heard" is remembered per proposal for the browser session (sessionStorage).

### Success Criteria

- [ ] Default cut lists have `tail_beats: 0`. `render_audio` on a kick+bass source moved out of order shows
      no low-band rise in the beat after the join (≤ 1 dB vs the incoming source beat).
- [ ] With an explicit `tail_beats > 0`, the ring-out adds high-band ambience, and its low band follows the
      no-tail crossfade (≤ 1.5 dB over the incoming source).
- [ ] No rendered sample exceeds `min(1.0, peak(|src|))`. Audio farther than one limiter window from any
      join is bit-identical to the source (before dither).
- [ ] The FLAC is PCM_16, and two renders of the same cut list give identical samples (seeded dither).
- [ ] `RENDER_VERSION == 2`, and new renders are stored as `…/r2.flac`.
- [ ] `score_joins` rows carry `chroma_dist`. A pitch jump the original never had → abrupt; the same pitch →
      `chroma_dist < 0.1`. With a ring-out set, a doubled low band inside the overlap beat raises `raw`.
- [ ] A failed latest turn shows Try again, which re-sends the prior user content and mode as a NEW turn.
      Older failed turns show text only.
- [ ] The flip uses an equal-power curve. With "on the beat" on and playing, the switch lands within ±20 ms
      of a beat of the new side (live check), and the audible gap stays < 100 ms.
- [ ] Seam Reel clips are correct (pure tests), playback steps through them, flipping inside a clip keeps
      the clip's remaining length, and any manual seek, play-from or proposal change stops the reel.
- [ ] R, `[`, `]` and 1–9 work, are ignored in inputs, and Tab is untouched.
- [ ] Ears First: dimmed plus the muted line before listening; full warnings after; hard findings always.
- [ ] Dev loop green for touched components. `./scripts/test-changed.ps1 -Full` green at the end.
- [ ] Live pass done (section "Live verification"), plus the calibration listening set handed to the owner.

## Decisions taken (ASSUMED — reversible, called out so the reviewer can veto)

| # | Decision |
|---|---|
| D1 | `DEFAULT_JOIN.tail_beats = 0.0` (and the `JoinSettings` / `from_dict` defaults). On a mix, "the outgoing source past its end" is the original's NEXT bar, so a pure splice is the honest default. The per-join knob stays (BFF 0–4 validation unchanged). |
| D2 | A tail > 0 is **band-split**: below `TAIL_LOW_CUT_HZ = 200`, the outgoing piece follows the no-tail envelope (fades to 0 across the crossfade); above it, it follows the tail envelope. Bands are complementary (`low = sosfiltfilt(lp)`, `high = x − low`), so the body is reconstructed exactly. |
| D3 | Limiter ceiling = `min(1.0, max|src|)`. Copied audio can never exceed it, so the limiter only acts where joins sum hotter than the master itself. Gain = min-filter (2W+1) then box-filter (W+1) of the required gain, `W = 20 ms`: this guarantees gain ≤ required at every sample, and it is vectorized. |
| D4 | 16-bit FLAC + TPDF dither (±1 LSB triangular, `np.random.default_rng(0x5EED)`), NOT 24-bit: an 8-minute 24-bit FLAC is about 1.5× the size, and the reel and flip matter most on phones. |
| D5 | Join score: add `chroma_dist` (1 − cosine of 12-bin pitch-class profiles, 80–2000 Hz, 0 when either side is quiet) normalised by `NORM_CHROMA_DIST = 0.5` (provisional). When not contiguous and `tail_beats > 0`, `raw = max(raw_overlap(skip=0), raw_after(skip=tail))`, with the baseline computed the same way on the original. Mono and no width term (follow-up). |
| D6 | `RENDER_VERSION` 1 → 2. Old proposals keep serving their latest READY r1 render; no backfill job. Re-renders of old cut lists keep their stored `tail_beats: 1.0`, now band-split. |
| D7 | Flip quantize ON by default; localStorage key `spectr.arrange.flipOnBeat` (a UI preference, not auth data). Only applies while playing; delay ≤ 1 beat + measured lead. |
| D8 | Reel clip = `[atBar − 4, atBar + 4]` bars (`REEL_PRE_BARS` / `REEL_POST_BARS`), clamped to `[0, total_bars + FINAL_RINGOUT_BARS]`. Overlapping clips merge. Adds an **opening** clip (bars 0–8) when `pieces[0].src_bar ≠ 0` and an **ending** clip (last 8 bars + 1 ring-out bar) when the last piece doesn't end at `song.bars`. 250 ms gap between clips (`REEL_GAP_MS`). |
| D9 | Keys: keep Space and A (already shipped in `ArrangeTransport.tsx`); add R, `[` `]`, 1–9. Tab is never captured (accessibility). |
| D10 | Ears First dims, never hides. "Heard" = ≥ 3 s (`HEARD_S`) cumulative playing time with the proposal side audible, for the currently loaded proposal. Stored in sessionStorage `spectr.arrange.heard` (JSON id list, capped at 200). Hard findings are exempt. |
| D11 | Try again = a NEW turn with the previous user message's content and mode, without `answerTo` (the question may be closed). Copy never promises "no charge": worker-side failure refunds are not built (M1–M3 follow-up), and credits are off today. |
| D12 | No DB, EF, BFF or wire-shape changes. `join_scores` jsonb gains one key (`chroma_dist`), passed through verbatim (`ArrangeProjection.ParseOr`); the frontend type gets an optional field. |

## All Needed Context

### Documentation & References

```yaml
# MUST READ — specs and prior work
- file: PRPs/archive/2026-11-25_arrange-m1-m3.md
  why: Data contracts (song map, cut list, join scores), the frozen Python API, gotchas, "Risks & follow-ups",
       "Post-execution tuning". This PRP changes NONE of the frozen shapes except adding join_scores.chroma_dist.
- file: _bmad-output/brainstorming/brainstorming-session-2026-12-02-1316.md
  why: Origin of every item ("Defects found", Themes 1–3, Action plan 1). Local only (git-ignored).

# Analysis (Python) — the renderer and the scorer
- file: components/analysis/src/audio_analysis/arrange/render.py
  why: _envelope (fade/tail shape), _runs (contiguous pieces render as ONE segment — keep), render_audio
       (the summing loop: tail = joins[i].tail_beats; seg = _segment(src, s0-h_in, s1+h_out+tail)),
       render_cut_list (sf.write PCM_16). Limiter goes after the loop, before the edge fades; dither in
       render_cut_list.
- file: components/analysis/src/audio_analysis/arrange/join_defaults.py
  why: DEFAULT_JOIN, RENDER_VERSION, TAIL_BEATS range, NORM_* constants, ABRUPT_EXCESS. Add the new constants here.
- file: components/analysis/src/audio_analysis/arrange/models.py   # JoinSettings (line ~101) defaults + from_dict
- file: components/analysis/src/audio_analysis/arrange/cutlist.py  # join_settings() merge + clamp; build_cut_list
- file: components/analysis/src/audio_analysis/arrange/join_score.py
  why: measure() windows (guard/skip geometry — read the module docstring), _original_raw baseline,
       score_joins (skip = ceil(tail_beats) beats when not contiguous). Add chroma + overlap here.
- file: components/analysis/tests/arrange/{conftest.py,synth.py,test_render.py,test_join_score.py}
  why: fixtures (build_map, sine_source, make_track(layout, sr, bass=...)), SR=22050 for speed, existing
       assertions to keep green (identity reproduces source; continuous-sine no discontinuity; key-set assert
       in test_loud_kick_into_silence_is_abrupt MUST gain "chroma_dist").

# Frontend (React) — the page
- file: components/frontend-spectr-v2/src/features/arrange/useAbPlayer.ts
  why: THE player. switchTo(to, target(lead), startPlaying) is the single flip/seek primitive; crossfade()
       (linear ramp → equal-power); lead EWMA; rAF tick only while playing; proposal src effect (drops back to
       the original when the proposal changes). Stable api via useMemo over refs — keep that invariant.
- file: components/frontend-spectr-v2/src/features/arrange/positionMap.ts
  why: originalBarAt / proposalBarAt / *TimeOfBar / proposalToOriginal / originalToProposal. Proposal render:
       bar 0 at t = PROPOSAL_LEAD_S (0). Original: bar 0 at song.downbeat_s. Put nextBeatDelay here.
- file: components/frontend-spectr-v2/src/features/arrange/ArrangeTransport.tsx
  why: existing keydown handler (Space / A, typingTarget guard, button-focus guard) + section jump. Extend here.
- file: components/frontend-spectr-v2/src/features/arrange/ArrangeStage.tsx      # status line (hard/soft/abrupt) ~L170-190
- file: components/frontend-spectr-v2/src/features/arrange/ProposalRow.tsx       # abrupt "!" ticks (Radix Tooltip)
- file: components/frontend-spectr-v2/src/features/arrange/proposalDiff.ts       # diffProposal → abruptBars
- file: components/frontend-spectr-v2/src/features/arrange/ArrangePage.tsx       # owns ab (useAbPlayer), cursor, renders Stage + Chat
- file: components/frontend-spectr-v2/src/features/arrange/ArrangerChat.tsx      # sendText(), unavailable banner, renderProposal → ProposalCard
- file: components/frontend-spectr-v2/src/features/arrange/ArrangerThread.tsx    # failed-message branch (~L70)
- file: components/frontend-spectr-v2/src/features/arrange/arranger-chat-helpers.ts  # arrangerUnavailable, pure helpers + their test file
- file: components/frontend-spectr-v2/src/features/arrange/ProposalCard.tsx      # actions row Keep / Try another / Undo
- file: components/frontend-spectr-v2/src/features/arrange/ArrangeTopBar.tsx     # facts line (tempo · key · unit)
- file: components/frontend-spectr-v2/src/features/arrange/__tests__/            # fixtures.ts / arrangeFixtures.ts + ArrangePage/ArrangerChat/ProposalCard tests

# Web Audio
- url: https://developer.mozilla.org/en-US/docs/Web/API/AudioParam/setValueCurveAtTime
  why: equal-power curve. Throws NotSupportedError if it overlaps another automation event: call
       cancelScheduledValues(t) first and do NOT setValueAtTime at the same t. Wrap in try/catch → linear fallback.
- url: https://docs.scipy.org/doc/scipy/reference/generated/scipy.ndimage.minimum_filter1d.html  # + uniform_filter1d (limiter)
- url: https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.sosfiltfilt.html        # zero-phase band split
```

### Verified current behaviour (read in code 2026-12-02 — this is why the work exists)

- `render.py` render loop: for a non-last run, `tail = joins[i].tail_beats * beat` and the segment is
  `_segment(src, s0 - h_in, s1 + h_out + tail)`. That is source audio **after** the piece's end, meaning
  the original's next bar, kick and bass included. It is summed at `tail_gain_db` (default −3 dB) under the
  incoming piece. `DEFAULT_JOIN = JoinSettings(crossfade_ms=20, tail_beats=1.0, tail_gain_db=-3.0)`.
- `join_score.score_joins`: `skip = ceil(tail_beats) * beat_n` when not contiguous, so the after-window
  starts AFTER the tail and the doubled beat is never measured. `measure` is mono, with level, centroid and
  low band only (no harmonic term).
- The render sums runs plus the reverse swell with no headroom, then `np.clip(out, -1, 1)`, then
  `sf.write(..., subtype="PCM_16")` from float (no dither).
- The worker's render tests use a **fake `aa`** with `RENDER_VERSION=1` (`worker/tests/arrange/conftest.py`)
  and their own key assertions, so the real bump needs **no worker change**. `arrange_actor` keys renders
  `r{RENDER_VERSION}.flac` and dedupes on `render_version`.
- BFF: `join_scores` is a jsonb string projected with `ParseOr(r.JoinScores, "[]")`. Extra keys pass through.
  `JoinSettingsBody` validates `tailBeats` 0–4 (unchanged).
- Frontend: Space and **A** are already bound in `ArrangeTransport.tsx`. A per-join re-render API exists
  (`api.ts` `/arrange/proposals/{id}/joins`) but **no UI calls it**.
- The top bar shows `{tempo} BPM · {song.key} · {unit}-bar cycle`. Paraglide's key is `D min`, which in the
  mono font reads like "0 min". **There is no length bug.**
- The Arranger's failure text comes from the worker (`arranger_actor.UNAVAILABLE` / `BROKEN` / `NOT_READY`)
  or the BFF (`UnavailableReply` when enqueue fails). The thread renders `m.content` in a quiet box with no
  action. `ArrangerChat` also shows a banner when the last assistant turn failed.

### Desired tree (★ new)

```
components/analysis/src/audio_analysis/arrange/
  join_defaults.py      # DEFAULT_JOIN tail 0; RENDER_VERSION 2; TAIL_LOW_CUT_HZ, LIMIT_WINDOW_MS,
                        #   NORM_CHROMA_DIST, CHROMA_BAND_HZ, DITHER_SEED
  models.py             # JoinSettings tail_beats default 0.0 (+ from_dict)
  render.py             # _split_tail (band split), _limit (min+box), _to_pcm16_tpdf; docstring updated
  join_score.py         # _chroma, chroma term, overlap window
components/analysis/tests/arrange/
  test_render.py        # + no-low-doubling, band-split tail, limiter ceiling/untouched, dither determinism
  test_join_score.py    # + chroma (clash vs same pitch), overlap window, key set incl. chroma_dist
components/frontend-spectr-v2/src/features/arrange/
  seamReel.ts ★         # reelClips(song, cut, joinScores) → ReelClip[]  (pure)
  transportKeys.ts ★    # keyAction(e-like, ctx) → action | null        (pure)
  earsFirst.ts ★        # load/save heard ids (sessionStorage), HEARD_S  (tiny)
  positionMap.ts        # + nextBeatDelay(song, side, t, minLead)
  useAbPlayer.ts        # equal-power curve, beat-quantized lead, reel engine, heard accumulator
  ArrangeTransport.tsx  # keys via transportKeys, reel controls, "on the beat" toggle
  ArrangeStage.tsx      # Ears First status line; pass earsFirst + onTickClick to ProposalRow
  ProposalRow.tsx       # dimmed ticks (data-ears), tick click → reel at clip
  ProposalCard.tsx      # "Hear the changes · N" button (active + ready only)
  ArrangerChat.tsx      # retry wiring, onHearChanges pass-through
  ArrangerThread.tsx    # failed-turn card + Try again (latest failed only)
  arranger-chat-helpers.ts  # + retryRequestFor(session, failedId)
  ArrangeTopBar.tsx     # keyText()
  ArrangePage.tsx       # heard set, reel start callback, wiring
  ArrangeStage.module.css / ArrangerChat.module.css  # dim/fade styles, retry card
  types.ts              # JoinScore.chroma_dist?: number
  __tests__/seamReel.test.ts ★, transportKeys.test.ts ★, positionMap.test.ts (+), arranger-chat-helpers.test.ts (+),
            ArrangerChat.test.tsx (+), ArrangePage.test.tsx (update abrupt test + Ears First), ProposalCard.test.tsx (+)
CLAUDE.md               # Arrange section: one bullet (render v2 defaults, Seam Reel, Ears First)
```

No new top-level folders. Calibration artifacts go to `output/arrange/<YYYY-MM-DD>_render-v2-calibration/`.

### Known Gotchas & Library Quirks

```text
# Python
- numpy<2.0 pinned; run Python via the worker venv: $env:SPECTR_PYTHON='C:\Users\badmin\.venvs\spectr-worker\Scripts\python.exe'
  (global C:\Python313 has numpy 2.5 → numba-backed librosa calls fail — memory worker-venv-numpy2-break).
- _runs(): contiguous pieces render as ONE segment and their join settings are ignored. Never apply tail/
  limiter/split logic per "join" inside a run.
- sosfiltfilt needs len(x) > padlen (3*(2*order... ) — split only a window [end − (2*h_out + tail + PAD)) with
  PAD = 1 beat, and fall back to "no split" if the window is shorter than padlen (tiny test fixtures at 22050 Hz).
- The limiter must run on the FULL summed buffer (after all runs + swells), BEFORE the 5 ms edge fades and the
  final np.clip (keep the clip as a no-op safety).
- Dither: quantize yourself: np.clip(np.round(x*32767 + tpdf), -32768, 32767).astype(np.int16), then
  sf.write(path, pcm.T, SR, format="FLAC", subtype="PCM_16"). soundfile writes int16 data exactly; a float
  write would re-quantize without dither.
- join_score windows: keep the guard/skip beat-phase geometry (module docstring) — the overlap window is
  measure(..., skip=0), the after window is the existing skip. Baseline (_original_raw) must use the SAME
  pair (max of both) or every tailed join reads as excess.
- Chroma on drums: kick fundamentals (40–60 Hz) would dominate — band 80–2000 Hz, and return 0 distance when
  either window is quiet (< QUIET_DB) or has ~no energy in band.

# Frontend
- TS strict + verbatimModuleSyntax: `import type` for type-only imports.
- useAbPlayer's api is a useMemo([]) over refs — new methods (startReel, stopReel, getReel) must also close
  over refs only; React state only for things the UI renders (side, playing). Reel progress goes through the
  existing subscribe/notify store (useSyncExternalStore), not useState-per-tick.
- setValueCurveAtTime: cancelScheduledValues(t) first; never setValueAtTime at the same t (Safari throws
  "overlaps"); try/catch → existing linear path.
- The rAF loop only ticks while playing — reel advancement and the heard accumulator live in that tick.
- The `?t=` token src is set ONCE per resource; the reel must use seeks on the existing elements, never swap src.
- Keyboard: reuse typingTarget(); Space on a focused BUTTON stays native (existing rule); don't capture Tab or
  modified keys (meta/ctrl/alt); `[`/`]` via e.key (layout-safe), digits via e.key '1'..'9'.
- `.rdx *` reset only applies inside the results page (memory rdx-reset-beats-css-modules) — Arrange is its
  own page; normal CSS modules work.
- prefers-reduced-motion: the Ears First fade-in and tick transitions must be instant under it.
```

## Data contracts (changes only)

```jsonc
// join_scores[] (stored on arrange_renders.join_scores, served verbatim) — ONE new key
{ "index": 0, "at_dst_bar": 32, "raw": 0.81, "baseline": 0.12, "excess": 0.69, "abrupt": true,
  "level_db": -1.2, "centroid_oct": 0.08, "low_db": 2.3,
  "chroma_dist": 0.47 }                       // NEW: 0..1, 1 − cosine of pitch-class profiles (before vs after)

// cut_list.joins[] defaults for NEW cut lists
{ "at_dst_bar": 32, "crossfade_ms": 20.0, "tail_beats": 0.0, "tail_gain_db": -3.0, "reverse_swell": false }
```

```ts
// seamReel.ts (frontend, pure)
export type ReelClipKind = 'opening' | 'join' | 'ending';
export interface ReelClip {
  kind: ReelClipKind;
  atBar: number;        // proposal bar of the change (0-indexed); opening → 0, ending → total_bars
  startBar: number;     // clip start, proposal bars
  endBar: number;       // clip end, proposal bars (exclusive)
  joinIndex: number | null;
  abrupt: boolean;      // any merged join flagged abrupt by the render
}
export const REEL_PRE_BARS = 4, REEL_POST_BARS = 4, REEL_EDGE_BARS = 8, REEL_GAP_MS = 250;
export function reelClips(song: Song, cut: CutList, joinScores?: readonly JoinScore[]): ReelClip[];
```

## Implementation Blueprint

Order: **A (analysis)** → **B (chat + top bar)** → **C (flip)** → **D (reel + keys + Ears First)** →
**E (calibration + docs)**. A and B–D are independent (no wire change). Run the dev loop after each task.

### A. Renderer + join score (components/analysis)

**A1 — defaults and constants** (`join_defaults.py`, `models.py`)
```python
RENDER_VERSION = 2
DEFAULT_JOIN = JoinSettings(crossfade_ms=20.0, tail_beats=0.0, tail_gain_db=-3.0, reverse_swell=False)
TAIL_LOW_CUT_HZ = 200.0     # a ring-out keeps only content above this; lows follow the no-tail crossfade
LIMIT_WINDOW_MS = 20.0      # limiter smoothing; the hold window is 2x this
DITHER_SEED = 0x5EED
CHROMA_BAND_HZ = (80.0, 2000.0)
NORM_CHROMA_DIST = 0.5      # provisional — tuned in E1
# models.JoinSettings: tail_beats: float = 0.0 ; from_dict default d.get("tail_beats", 0.0)
```
Update the module docstrings: render.py's header still describes the 1-beat ring-out as the default.

**A2 — band-split tail** (`render.py`)
```python
def _split_tail(seg, sr, start, e_tail, e_cut):
    """seg: (ch, n) piece incl. fade + tail; envelopes differ only from `start` on.
    Returns seg weighted: low band by e_cut (no-tail), high band by e_tail."""
    sos = butter(4, TAIL_LOW_CUT_HZ / (sr/2), btype="low", output="sos")
    w = seg[:, start:]                         # start = h_in + body - h_out - PAD (clamped ≥ 0)
    if w.shape[1] <= 3 * (2 * sos.shape[0] + 1) * 2:   # too short for filtfilt → plain tail
        return seg * e_tail
    low = sosfiltfilt(sos, w, axis=1).astype(np.float32); high = w - low
    out = seg * e_tail                         # body part: e_tail == e_cut there → exact
    out[:, start:] = low * e_cut[start:] + high * e_tail[start:]
    return out
# in render_audio, for a non-last run with tail > 0:
#   e_tail = _envelope(s1-s0, h_in, h_out, tail, gain)
#   e_cut  = np.concatenate([_envelope(s1-s0, h_in, h_out, 0, gain), np.zeros(tail, np.float32)])
#   seg = _split_tail(seg_raw, sr, max(0, h_in + (s1-s0) - h_out - pad), e_tail, e_cut)
# tail == 0 → unchanged path (seg *= _envelope(...)).
```
Keep the last run's ring-out (`FINAL_RINGOUT_BARS`) as it is: nothing plays under it, so it can't double.

**A3 — limiter** (`render.py`)
```python
def _limit(out, ceil, sr):
    peak = np.max(np.abs(out), axis=0)                     # per sample, across channels
    need = np.minimum(1.0, ceil / np.maximum(peak, 1e-12))
    if need.min() >= 1.0: return out, 0                    # nothing over → untouched (bit-identical)
    w = max(1, int(LIMIT_WINDOW_MS / 1000 * sr))
    held = minimum_filter1d(need, size=2 * w + 1, mode="nearest")
    g = uniform_filter1d(held, size=w + 1, mode="nearest")
    g = np.minimum(g, need)                                # float-rounding safety; mathematically already ≤
    return out * g[None, :].astype(np.float32), int(np.count_nonzero(g < 1.0))
# render_audio: ceil = min(1.0, float(np.max(np.abs(src)))) ; out, n_lim = _limit(out, ceil, sr)
# meta["limited_ms"] = round(n_lim / sr * 1000, 1)  (meta only; not persisted)
```

**A4 — dither** (`render.py::render_cut_list`)
```python
def _to_pcm16_tpdf(x):
    rng = np.random.default_rng(jd.DITHER_SEED)
    tpdf = rng.random(x.shape, dtype=np.float32) - rng.random(x.shape, dtype=np.float32)
    return np.clip(np.round(x * 32767.0 + tpdf), -32768, 32767).astype(np.int16)
sf.write(out_path, _to_pcm16_tpdf(rendered).T, SR, format="FLAC", subtype="PCM_16")
```
Score joins on the float `rendered` (as now), not on the PCM.

**A5 — join score** (`join_score.py`)
```python
def _chroma(x, sr):  # 12-bin pitch-class profile in CHROMA_BAND_HZ; None when too quiet / no in-band energy
    spec = |rfft(x * hann)|**2 ; f = rfftfreq
    band = (f >= lo) & (f <= hi) ; if spec[band].sum() <= tiny: return None
    pc = (np.round(12 * np.log2(f[band] / 440.0)) + 9) % 12   # A = 9 when C = 0
    v = np.bincount(pc.astype(int), weights=spec[band], minlength=12) ; return v / ||v||
# measure(): add chroma_dist = 0 if (quiet or None) else 1 - dot(cb, ca)
#            raw = max(..., chroma_dist / jd.NORM_CHROMA_DIST)
#            return dict gains "chroma_dist"
# score_joins(): if not contiguous and js.tail_beats > 0:
#     d = max(measure(..., skip=0), measure(..., skip=skip), key=lambda r: r["raw"])
#     baseline refs use the same max-of-two (_original_raw gets a `tailed: bool`)
# out row: + "chroma_dist": round(d["chroma_dist"], 3)
```
Update the module docstring (window geometry + the new term).

**A6 — tests** (`tests/arrange/`, SR 22050, existing fixtures)
- `test_render.py`:
  - `build_cut_list` default joins have `tail_beats == 0`.
  - **No low doubling:** `make_track([(8,{"kick"}),(8,set()),(8,{"kick","saw"})], sr=SR, bass=True)` with
    `build_map` → order C then A (not contiguous). Low-band (<150 Hz) energy of the rendered beat after the
    join is within 1 dB of the source's incoming beat.
  - **Band-split tail:** the same order with `{0: {"tail_beats": 1, "tail_gain_db": 0}}` → low band
    ≤ +1.5 dB vs incoming, and the high band of the overlap beat is above the incoming-only high band.
  - **Limiter:** source = two loud sines (amp 0.95, different freqs per section) with a 0 dB, 4-beat tail
    at a join (this sums above 0.95). Then `max|out| ≤ max|src| + 1e-6`, and samples more than 3 windows
    away from any join equal the source exactly.
  - **Dither:** render the same cut list twice to FLAC → identical int16 arrays (`sf.read(dtype="int16")`),
    PCM_16, and `|pcm/32767 − float| ≤ 2/32767`.
  - The existing identity-order test must still pass unchanged.
- `test_join_score.py`:
  - Add `"chroma_dist"` to the key-set assert.
  - Same-pitch join → `chroma_dist < 0.1`.
  - Pitch-jump join (sine 220 → 311 Hz, which the original never has adjacent) → `chroma_dist > 0.4` and
    abrupt.
  - Overlap window: synthetic arrays where only `[at, at+beat)` has doubled low → `measure(skip=0)["raw"]`
    is large while `measure(skip=beat)` is ~0, and `score_joins` with `tail_beats=1` takes the larger.
  - NaN safety with silence still holds.

### B. Chat failure card + key text (frontend)

**B1 — helper** (`arranger-chat-helpers.ts`)
```ts
/** The user turn to re-send for a failed assistant turn: the nearest preceding user message. */
export function retryRequestFor(session: ArrangeSessionDto, failedId: string): { content: string; mode: ArrangeMode } | null
// null unless failedId is the LATEST non-cancelled assistant message and status === 'failed'
```
Test: latest failed → prior user content and mode; older failed → null; no preceding user → null;
cancelled-in-between is skipped. Check the real `mode` field name on `ArrangeMessageDto` in `types.ts`
before writing.

**B2 — card** (`ArrangerThread.tsx` failed branch + `ArrangerChat.tsx`)
- The failed branch renders `<div class={box boxQuiet retryCard}>` with `m.content || 'Arranging is
  unavailable right now.'` and a muted line "Your request is still here." When
  `onRetry && retryable(m.id)`, it adds `<button class="btn sm">Try again</button>` (disabled while busy or
  !prepReady).
- `ArrangerChat`: let `sendText(content, answerTo?, wireMode?: ArrangeMode)` take a mode override. Today
  it sends `MODE_WIRE[mode]`, which maps the UI label ('Concise' | 'Normal' | 'Teach'). A retry passes the
  stored wire value (`'concise' | 'qa' | 'teach'`) directly, bypassing `MODE_WIRE`. Retry =
  `sendText(r.content, undefined, r.mode)`. Keep the banner (it says what still works).
- Tests (`ArrangerChat.test.tsx`): fixture session [user "DJ intro", assistant failed] → Try again posts the
  same content and mode. A failed turn followed by a successful one → no button.

**B3 — key text** (`ArrangeTopBar.tsx`)
`keyText(k)`: `"D min" → "D minor"`, `"F# maj" → "F# major"`; any other form passes through unchanged.
Small unit test (export the function).

### C. Flip (frontend)

**C1 — equal-power** (`useAbPlayer.ts::crossfade`)
```ts
const N = 64;
const inC = Float32Array.from({ length: N }, (_, i) => Math.sin((i / (N - 1)) * Math.PI / 2));
const outC = Float32Array.from({ length: N }, (_, i) => Math.cos((i / (N - 1)) * Math.PI / 2));
try { g.gain.cancelScheduledValues(t); g.gain.setValueCurveAtTime(curve, t, d); }
catch { /* existing setValueAtTime + linearRampToValueAtTime */ }
```
Export the curve builder (`equalPowerCurves(n)`) for a unit test: `in²+out² ≈ 1` at every point.

**C2 — next-beat quantize** (`positionMap.ts` + `useAbPlayer.ts::switchTo`)
```ts
export function nextBeatDelay(song: Song, side: 'original' | 'proposal', t: number, minLead: number): number {
  const beat = song.bar_s / 4;
  const origin = side === 'original' ? song.downbeat_s : PROPOSAL_LEAD_S;
  const k = Math.ceil((t + minLead - origin) / beat - 1e-9);
  return Math.max(minLead, origin + k * beat - t);
}
// switchTo: const lead = wasPlaying ? (quantizeRef.current && mapRef.current
//            ? nextBeatDelay(mapRef.current.song, from, a.currentTime, leadRef.current) : leadRef.current) : 0;
// The EWMA update keeps using measured seek+play (unchanged).
```
Args gain `flipOnBeat: boolean`, read through a ref. The transport gets an "on the beat" pill toggle
(`aria-pressed`) that persists to localStorage `spectr.arrange.flipOnBeat` (default true; guard against
storage exceptions). Tests: `nextBeatDelay` for both origins, exactly on a beat, minLead larger than a beat.

### D. Seam Reel, keys, Ears First (frontend)

**D1 — `seamReel.ts` (pure)**
```ts
contiguous(i) = cut.pieces[i+1].src_bar === cut.pieces[i].src_bar + cut.pieces[i].bars
clips = []
if (pieces[0].src_bar !== 0) clips.push({kind:'opening', atBar:0, startBar:0, endBar:min(total, REEL_EDGE_BARS)})
for i in 0..n-2 where !contiguous(i): at = pieces[i+1].dst_bar
    clips.push({kind:'join', atBar:at, startBar:max(0,at-PRE), endBar:min(total+1, at+POST), joinIndex:i,
                abrupt: joinScores.some(j => j.at_dst_bar === at && j.abrupt)})
last = pieces[n-1]; if (last.src_bar + last.bars !== song.bars)
    clips.push({kind:'ending', atBar:total, startBar:max(0,total-REEL_EDGE_BARS), endBar:total+1})
sort by startBar; merge when next.startBar <= prev.endBar (keep the first kind/atBar/joinIndex; abrupt ||=)
```
`total = cut.total_bars`; `+1` = the final ring-out bar. Tests: identity order → []; one moved section →
the expected join clips; adjacent joins (4 bars apart) merge; opening and ending detection; clamping;
abrupt mapping; a single-piece cut list → at most opening/ending.

**D2 — reel engine** (`useAbPlayer.ts`)
```ts
type Reel = { clips: {startS:number; endS:number}[]; index: number; end: number /* on audible side */ };
reelRef = useRef<Reel|null>(null)
playClip(i): side = sideRef.current; c = reel.clips[i]
   start = side==='proposal' ? c.startS : mapAcross('proposal', c.startS)   // null → stopReel()
   reel.index = i; reel.end = start + (c.endS - c.startS)
   switchTo(side, () => start, true)          // internal: does NOT stop the reel
startReel(clipsS, from=0): requires the proposal loaded (loadedCutRef) → reelRef = {...}; playClip(from); notify()
stopReel(): reelRef = null; notify()
rAF tick (while playing): if reel && !flipping && getTime() >= reel.end - 0.01:
   if reel.index+1 < clips.length: elOf(side).pause(); setTimeout(() => reel && playClip(reel.index+1), REEL_GAP_MS)
   else { pause(); stopReel(); }
flip() while reel: inside the target(lead) callback compute dest = mapAcross(from, aT+lead);
   reel.end = dest + (reel.end - (aT + lead))     // keep the remaining clip length on the new side
public playFrom / seek → stopReel() first. proposalUrl effect → stopReel(). 'ended' → stopReel().
getReel(): {index:number; count:number} | null   // read via subscribe (useSyncExternalStore)
```
Clips in seconds come from `ReelClip` via `proposalTimeOfBar(song, startBar/endBar)`, computed in
ArrangePage/Stage from the loaded proposal's cut list and joinScores. Keep the stepping decision as a pure
exported function (`reelStep(reel, t): 'continue' | 'next' | 'end'`) and unit-test it.

**D3 — UI**
- `ProposalCard`: a `changeCount?: number` and `onHearChanges?: () => void` button, "Hear the changes · N",
  shown only when active, ready and N > 0. It sits before Keep in the actions row.
- `ArrangerChat` passes it through from ArrangePage. Only the active card's callback is defined.
- `ArrangeTransport`: when `canFlip`, a "changes · N" button. While the reel runs it shows
  `change i / N · bar X` + ◀ ▶ + ✕. Section jump buttons step clips while the reel runs.
- `ProposalRow`: a tick click (and Enter on the focused tick) calls `onTickClick(bar)`, which starts the
  reel at the clip whose `atBar === bar`.

**D4 — keys** (`transportKeys.ts`, pure, then wire it into ArrangeTransport's existing listener)
```ts
export type KeyAction = {t:'toggle'} | {t:'flip'} | {t:'reel'} | {t:'step'; dir:-1|1} | {t:'section'; n:number};
export function keyAction(k: {key:string; code?:string; meta?:boolean; ctrl?:boolean; alt?:boolean;
                              typing:boolean; onButton:boolean}, ctx: {canFlip:boolean}): KeyAction | null
// Space→toggle (null when onButton); a/A→flip (canFlip); r/R→reel (canFlip); '['→step -1; ']'→step 1;
// '1'..'9'→section n; modified or typing → null; 'Tab' → null always
```
Section n = the nth entry of the transport's existing `starts[]` (playFrom if playing, else seek). Update
the hint copy to "A flips · R hears the changes · [ ] sections". Test every branch of `keyAction`.

**D5 — Ears First**
- `earsFirst.ts`: `loadHeard(): Set<string>`, `markHeard(id)` (sessionStorage `spectr.arrange.heard`,
  capped at 200, try/catch), `HEARD_S = 3`.
- `useAbPlayer`: in the rAF tick, when the proposal side is audible and playing, accumulate dt into
  `heardSRef` (reset in the proposalUrl effect). On crossing `HEARD_S`, call `onProposalHeard` (from Args,
  via a ref).
- `ArrangePage`: keep `heard` state from `loadHeard()`. `onProposalHeard` → markHeard(current.id) + state
  update. `earsFirst = !!current && !heard.has(current.id)`.
- `ArrangeStage`: when earsFirst, replace the abrupt line and the soft notes with one muted line
  `{n} {n===1?'thing':'things'} to check by ear · they show once you've listened`
  (n = abrupt.length + soft.length). Hard findings always render. Render nothing when n = 0.
- `ProposalRow`: ticks get `data-ears={earsFirst ? 'pending' : 'shown'}`. CSS: pending → opacity .3; shown
  → opacity 1 with a 400 ms transition. `@media (prefers-reduced-motion: reduce)` → no transition. Ticks
  stay focusable, and their aria-label is unchanged.
- Tests (`ArrangePage.test.tsx`): update "ready with a proposal… abrupt tick" to assert the tick exists with
  `data-ears="pending"` plus the muted line. Add a test that seeds sessionStorage with the proposal id →
  `data-ears="shown"` plus the "this jump may sound abrupt" line. Clear sessionStorage in `beforeEach`.

### E. Calibration + docs

**E1 — calibration listening set** (owner's ears decide; not a unit test)
- Script `output/arrange/<YYYY-MM-DD>_render-v2-calibration/probe.py`. Run it with the venv python and
  `PYTHONPATH` = `components/analysis/src`.
- For each real master in `data/audio/upload/**` used in the 2026-11-25 tuning pass (Paraglide 8:49, two
  owner trance bounces, Artifact303 "Magnetic Fields"), find the files via the dev DB:
  `select s.title, v.file_path from song_versions v join songs s on s.id=v.song_id`.
  1. Run `prepare_song_map`.
  2. Build 3 canned orders: (a) the first drum-led section moved to the front; (b) two non-adjacent middle
     sections swapped; (c) one middle section removed.
  3. Render each twice: v1 join settings (`tail_beats=1, tail_gain_db=-3`, no limiter; emulate it by
     passing the overrides plus a flag, or check out 82809b2's render.py into the output folder) and v2
     defaults.
  4. Write `<track>_<order>_{v1,v2}.flac` + `scores.json` (join scores side by side + `limited_ms`) +
     `README.md`. The README lists which joins to listen to (bar + m:ss), the abrupt counts v1 → v2, and
     the `chroma_dist` distribution.
- Tune `NORM_CHROMA_DIST` so that no join the original already has (identity order) ever flags, and the
  abrupt counts look plausible. Record the chosen value and why in the README and in the PRP's
  "Post-execution" note.
- Hand the folder to the owner for an A/B by ear. **Do not** claim that joins "sound clean" until the owner
  has listened.

**E2 — docs**
- `CLAUDE.md` → "Arrange" section: one bullet covering render v2 (pure splice default, band-split ring-out,
  source-peak limiter, seeded TPDF 16-bit, `RENDER_VERSION` 2, old r1 renders kept),
  `join_scores.chroma_dist`, Seam Reel / keys / Ears First (sessionStorage), and the Try-again turn.
- Append a "Post-execution" section to this PRP with calibration results, then archive it to
  `PRPs/archive/<date>_arrange-trust-and-hear-the-change.md`.

## Validation Gates

```powershell
# Python (analysis) — use the venv (numpy<2)
$py = 'C:\Users\badmin\.venvs\spectr-worker\Scripts\python.exe'
& $py -m ruff check components/analysis/src/audio_analysis/arrange components/analysis/tests/arrange
& $py -m pytest -q components/analysis/tests/arrange
& $py -m pytest -q components/worker/tests/arrange          # must stay green untouched (fake aa)

# Frontend
cd components/frontend-spectr-v2
npx tsc -b
npm run lint
npx vitest run src/features/arrange

# Dev loop (preferred during work)
$env:SPECTR_PYTHON = $py; ./scripts/test-changed.ps1

# Checkpoint before "done"
$env:SPECTR_PYTHON = $py; ./scripts/test-changed.ps1 -Full
```

### Live verification (CHECKPOINT — required before "done")

1. Start the stack per `docs/STARTUP.md` with `$env:SPECTR_PYTHON` set (`./scripts/start-spectr.ps1`).
   Confirm the **arrange** worker window is consuming (STARTUP.md section 5), and restart the BFF after the
   build.
2. Owner account → Paraglide → Arrange. Send "DJ intro/outro". The new proposal's render row has
   `render_version = 2` and the storage key ends `r2.flac`
   (`select render_version, storage_key from arrange_renders order by created_at desc limit 1`).
3. Before playing: ticks are dimmed and the muted "to check by ear" line shows. Play the proposal for more
   than 3 s: the ticks and lines fade in. Reload: still shown (sessionStorage).
4. "Hear the changes": the clips step with a short breath, and `change i / N` updates. Press **A** mid-clip:
   the original plays the same spot and the clip ends on time. **R** stops. **]** steps. A tick click
   starts at that clip.
5. Flip with "on the beat" on: by ear it lands on the beat, with no gap. Off: immediate, as before.
6. Failed turn: `update arrange_messages set status='failed', content='Arranging is unavailable right now.'
   where id = (select id from arrange_messages where role='assistant' order by created_at desc limit 1);`
   → reload → card + Try again → a new turn is sent with the same text and mode.
7. Key reads `D minor`.
8. Screenshots to `output/arrange/<date>_trust-pass/` (stage before/after Ears First, reel running, retry card).

## Anti-patterns / what not to do

- Don't "fix" doubling by lowering `tail_gain_db`. The lows are the problem, not the level.
- Don't normalise or compress the whole render. The limiter must leave untouched audio bit-identical (the
  ceiling is the source's own peak).
- Don't write float to `sf.write` for the final FLAC (it re-quantizes without dither), and don't use an
  unseeded RNG (it breaks render determinism and caching).
- Don't change the frozen cut-list or song-map shapes, the BFF DTOs or the migrations. `chroma_dist` is
  the only new key.
- Don't backfill or auto re-render old proposals, and don't delete r1 objects (the actor's version logic
  owns that).
- Don't put the reel or heard state in React state that updates per frame. Use the existing
  subscribe/notify store and refs.
- Don't hide warnings (Ears First dims them), and don't dim hard rule breaks.
- Don't capture Tab or modified keys, and don't fire shortcuts while typing.
- Don't promise "no charge" on retry (refunds for worker failures don't exist yet).
- Don't claim the joins "sound clean" from tests. Only the owner's listening pass (E1) settles that.

## Risks & follow-ups (not in this PRP)

- `NORM_CHROMA_DIST` and the 200 Hz split are provisional; E1 tunes them on 4 tracks only.
- MP3 originals: the browser decode vs ffmpeg grid offset (priming/VBR) can shift the flip by tens of ms.
  Follow-up: serve a server-decoded original (Winston #20).
- Next bets from the brainstorm: rules-only proposal engine (fallback + flip on page load + demo +
  guests), Write-This Holes + Next-Version Brief, Did It Land? + v2 slot, seam matrix + solver +
  self-critic, a stereo width term in the scorer, the per-join re-render UI (API exists), worker-side
  failure refunds for Arranger turns.

## Confidence

**8/10** for one-pass success. The DSP changes are small, pure and well-fixtured (synthetic tests pin each
claim). The riskiest piece is the reel engine inside `useAbPlayer` (timing, interplay with flip), which is
why its decisions are pure, tested functions (`reelClips`, `reelStep`, `nextBeatDelay`, `keyAction`) and
the live pass checks the feel. Whether the joins actually sound good is decided by the owner's ears in E1,
not by this PRP.

## Post-execution (2026-12-02)

**Built**: Parts A–E as specified. Deviations and additions:
- The Seam Reel opens on the **proposal** side (the PRP left the side open); later clips stay on whichever
  side the listener flipped to.
- A tailed (ring-out) join reconstructs the beat before the join from low + high bands, so that beat is not
  bit-identical to the source; everywhere else is.
- Pure reel/crossfade helpers live in `abReel.ts` (keeps `useAbPlayer.ts` at ~500 lines); `keyText` lives in
  `sectionKinds.ts`.
- Calibration writes a "joins reel" per render (the bars around each changed join) instead of full-length
  FLACs (80 MB instead of ~1.2 GB). Magnetic Fields skipped: no ready song map in the dev DB.
- Also fixed (owner report, same day): the Arrange picker said every version "needs analysis". The songs
  LIST carried no per-version metrics; it now fills `VersionDto.LatestJobId` and the picker reads it.

**Calibration** (`output/arrange/2026-12-02_render-v2-calibration/README.md`): `NORM_CHROMA_DIST` stays 0.5.
Identity order flags nothing on 4 tracks (69 joins). Abrupt flags over 12 renders: v1 5 (7 with the new
scorer), v2 4. `limited_ms` 0.0 on every v2 render. The owner has not listened yet.

**Live pass** (song "46" v6, not Paraglide): r2 render with `chroma_dist` on all joins; Ears First dims, shows
after 3 s, survives reload; reel plays, flips inside a clip, steps, stops; retry card re-sends same text and
mode; key reads "F# minor". Flip "on the beat" was checked for state only — nobody has judged it by ear.
Screenshots: `output/arrange/2026-12-02_trust-pass/` (no retry-card screenshot).

**Gates run** (2026-12-02): analysis suite 344 passed; worker suite 924 passed; shared 41 passed; worker mypy
gate (`app/verdict_lib/`) clean; frontend `tsc -b`, lint, full vitest (1801 passed) and `npm run build` all
pass. BFF: the full suite (815 passed, 0 failed) was run by the parallel session against the working tree
that already held this PRP's `SongEndpoints.cs` / `DemoSeederTests.cs` changes; this session ran only the
DemoSeeder + SongMetadata classes (12 passed). Known and not from this work: `ruff` reports one unused
variable in the legacy `components/api/tests/test_auth.py`, and the CLAUDE.md two-package mypy command
fails on a duplicate `app` module (CI runs the `verdict_lib` form instead).
