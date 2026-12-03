name: "Stem checks on the timeline — where in the song each stem problem happens"
description: |
  With stems uploaded, measure the stems block by block (16 bars) on the song's own bar grid and show the
  result as a "stems" strip under the song timeline: one cell per block, hover for the numbers, click to
  hear those bars. Five checks: a part buried under the focus part, a part that plays almost the whole
  song, a block crowded between 250 Hz and 5 kHz, the focus part covered by a louder part, and two parts
  that sound alike and play together. Port of C:\Users\badmin\projects\TranceGen\server\hum2trance\qa\
  {run,analysis}.py, plus the 250 Hz-5 kHz band from C:\claude-workspace\TranceFinisher\tools\
  {stems_check,mix_check}.py. Runs beside the pipeline as its own worker step after the Arrange prep.

Status: DRAFT, written 2026-12-02. Not approved for build.

---

## Goal

A version with confirmed stems and a ready song map gets a `stem_timelines` row holding a compact per-block
table. The Arrange stage shows it as a **stems** row under ORIGINAL, on the same bar scale; the report's
Stems tab shows the same strip in a "Where it happens" card. Each cell says what was measured in those 16
bars; clicking plays the mix from the first bar of the block. Nothing is graded, nothing is changed.

## Why

- SPECTR's stem analysis today is whole-track only. `phase4.stems` gives one set of numbers per role bus (or
  per stem), and one clash list for the whole song. It cannot say "the pad is buried in bars 65-80 and fine
  everywhere else", which is the thing a producer acts on.
- The time axis already exists: the Arrange prep measures tempo, downbeat and bar count for every versioned
  analysis. This PRP joins the two.
- The checks are already written and tested in another of the owner's projects; this is a port with the
  thresholds kept, not new science.
- Product rules: additive (no existing field, screen or measurement changes), stems stay a bonus tier (a
  mix-only version shows exactly what it shows today), no score, every statement is an observation with a
  number.

## What exists today, and what is new

| Already in SPECTR (do not duplicate) | New here |
|---|---|
| `audio_analysis.stems.analyzer`: per role bus (`analyze_grouped`) or per stem (`analyze_per_stem`): level, LUFS, width, 7-band energy, one full-track spectrum each. | The same kind of numbers **per 16-bar block**, always per stem file (never per role bus). |
| Whole-track clash: `sqrt(ratio_a[band] * ratio_b[band])` per band, tiers 0.3/0.5/0.7 (`CLASH_THRESHOLDS`); per-stem mode keeps the loudest stems so pairs <= `MAX_CLASH_PAIRS = 600`. Rule `stem_clash` reads it. | Pair likeness **per block** (spectral cosine, 150 Hz-5 kHz) and in how many blocks the two play together. The whole-track clash list, its rule and its UI stay as they are. |
| `balance_flags` (role level vs a genre range) and rule `stem_balance`. | "Buried": level against the block's **focus part**, not against a genre range. |
| Phase 5 per-stem reference deltas. | Nothing. Not touched. |
| Stems perf work (2026-07-27): one FFT per signal, float32, one bus at a time. | Same discipline: block-sized reads from open file handles, never a whole stem in memory. |

## What (user-visible behaviour)

### The strip

- Row label: `stems`. One cell per 16-bar block, positioned on the stage's bar scale (cell `k` covers bars
  `16k+1` to `16k+16` as shown; the last cell may be shorter).
- Two tones only, like the Structure card: a quiet cell (nothing stands out) and an amber cell (at least
  one check has something to say). No red, no count badge, no grade. An amber cell shows up to four small
  marks, one per check that spoke: `B` buried, `C` crowded, `M` covered, `A` alike.
- Header, right side: **Measured against:** a small menu. First entry "The loudest part in each block"
  (default), then every melodic stem by file name. Choosing a stem re-measures (a few seconds to a few
  minutes) and the strip shows the busy line meanwhile.
- Hover (Radix tooltip, the stage already has a `Tooltip.Provider`) and keyboard focus show the block's
  lines. Exact wording, with real numbers:
  - Heading: `Bars 33-48 · measured against Lead Pluck`
  - Buried: `Pad Wide sits 14 dB under Lead Pluck here.`
  - Covered: `31% of Lead Pluck's 400 Hz-4 kHz energy is under Saw Stack here.`
  - Crowded: `6 parts are within 12 dB of the loudest between 250 Hz and 5 kHz: Lead Pluck, Saw Stack, …`
  - Alike: `Saw Stack and Pad Wide sound alike here (0.83 of 1) and play together in 70% of their blocks,
    most in mid 600 Hz-2 kHz.`
  - Quiet cell: `Bars 33-48 · nothing stands out. Measured against Lead Pluck.`
  - No focus: `Bars 1-16 · no melodic part is playing.`
- Click (or Enter/Space) plays the mix from the block's first bar. `aria-label` = the heading plus the
  lines.
- Under the strip, at most three lines for the song-wide check, each with its own tick row (a tick per
  block where the part is clearly audible):
  `Pad Wide is clearly audible in 19 of 22 blocks (86%). It never gets a rest.`
- One muted line when stems were left out of the comparison:
  `Left out as drums, bass or FX: Kick, Hats, Sub, Riser.` (roles come from the confirmed stem roles).

### States (one calm line each, in the strip's place)

| State | Line |
|---|---|
| No stems on the version | Arrange: the existing lanes line stays as is; no strip. Report: the Stems tab is already disabled. |
| Stems, map not ready or checks queued/running | `Measuring your stems bar by bar…` |
| Ready, fewer than two melodic stems | The strip with quiet cells, plus `Only one melodic stem here, so there is nothing to compare it with.` |
| Ready, weak grid (`song.kick_agreement < 0.5`) | The strip, plus `The bar grid is uncertain for this song, so block edges may be a little off.` |
| Stems shifted against the mix | `These stems don't line up with the mix (they look about 8 beats late), so nothing is shown. Export the stems from the same start point as the mix.` |
| Stems don't match the mix | `These stems don't seem to belong to this mix, so nothing is shown.` |
| Song map failed / too short | `No bar grid was found for this mix, so the stems can't be placed on a timeline.` |
| Failed | `Couldn't measure the stems this time.` + **Try again** (owner, not guest) |
| Different lengths (note under a ready strip) | `3 stems are a different length from the mix. If they don't start where the mix starts, their cells are wrong: Vox Chop, Riser, FX 2.` |

### Success Criteria

- [ ] `measure_timeline` on synthetic stems reproduces the ported behaviours (tests below) with the ported
      constants unchanged.
- [ ] Peak extra memory is bounded by one block of every stem, not by song length (asserted in a test by
      checking the largest array ever requested from the reader).
- [ ] A shifted stem set and an unrelated stem set produce `alignment.status` `shifted` / `no_match` and
      **no cells**.
- [ ] The stored `result` for 100 stems x 28 blocks is under 200 KB (test).
- [ ] Actor: ready row after prep + stems; skipped when the signature is unchanged; failed row on give-up.
- [ ] BFF: `GET` and `POST /api/versions/{id}/stem-checks`, owner-scoped, POST closed to guests.
- [ ] Strip renders every state above; click calls the player with the right second.
- [ ] `run_pipeline` goldens are byte-identical (nothing in the pipeline changed).
- [ ] `./scripts/test-changed.ps1 -Full` green.
- [ ] **By ear:** on one real stem export of the owner's (see Validation level 4), every amber cell is
      opened and the owner agrees the line describes something audible, or the threshold is logged for
      tuning. Tests cannot prove this.

## Decisions taken (ASSUMED, reversible)

| # | Decision |
|---|---|
| D1 | **Beside the pipeline, not a phase.** It needs the bar grid, which is made after the analysis by `prepare_arrangement`. Precedent: the Arrange prep itself. Goldens untouched. |
| D2 | **Trigger:** when `prepare_arrangement` stores a READY map and the version has `stem_paths`, it enqueues `measure_stem_timeline(version_id)`. Stems confirm already dispatches an analysis, which already enqueues the prep, so the chain is confirm -> analysis -> prep -> checks with no new BFF dispatch. A grid nudge re-runs the prep and therefore the checks. |
| D3 | **Queue `analysis-paid`** (batch pool, one thread), next to `classify_stems` and `run_reference_analyzer`. Not `arrange`: a 100-stem run takes minutes and would hold up "Rendering the proposal…", which a person is waiting on. Not `ai`/`coach`: DSP is banned there by `test_actor_queues.py`. |
| D4 | **Always per stem file**, whatever `stem_analysis_mode` is. Names are the uploaded file names (`original_filename` without extension), ids are the `stem_paths_raw` ids. |
| D5 | **Blocks are fixed 16 bars from bar 0 of the measured grid** (`t = downbeat_s + bar * bar_s`), not section-shaped. Audio before the downbeat is ignored. |
| D6 | **Focus part.** If the user picked one in "Measured against", that stem is the focus in every block where it plays. Otherwise the focus of a block is the melodic stem with the most energy between 400 Hz and 4 kHz in that block. A role named "lead" never makes a stem the focus: in the default upload flow roles are the classifier's guess (`buildAutoConfirmPayload` confirms `detectedRole` unseen). |
| D7 | **Roles only decide who is left out.** drums/kick/snare/hats -> drums, fx -> fx, bass -> bass; vocals/lead/pad/other -> melodic. Drums and FX are out of every check; bass is in the alike check only (as in the source: `synth` = not drums/fx, `melodic` excludes bass). Left-out stems are named on screen so a wrong guess is visible. |
| D8 | **Cells use the per-block number against the ported threshold; the song-wide findings use the ported rules unchanged** (see the constants table). |
| D9 | **Misalignment is reported, never corrected.** No cells when the stems are shifted or don't match. |
| D10 | **Storage:** new table `stem_timelines`, one row per version, `ON DELETE CASCADE` from `song_versions`. No files are stored, so no storage keys and nothing to add to version/song/account deletion. |
| D11 | **No verdict rows in this PRP.** The coach gets the findings through its context instead (task 9). Reasons in "Rule engine". |
| D12 | **Free.** No LLM, no credits. Guests: the automatic chain runs for a guest's own upload like the prep does (CPU only, bounded by the existing guest stem caps); the POST (re-measure / pick focus) stays closed to guests. |

## Owner decisions needed

1. Queue. `ASSUMED: analysis-paid` (D3). The alternative is `arrange`, simpler to reason about but it
   blocks renders for minutes on big stem sets.
2. Crowding threshold. The source uses a per-section-type budget (intro 3, groove 4, breakdown 3, drop 5,
   final drop 7); SPECTR's section kinds are guesses. `ASSUMED: one number, more than 5 parts within 12 dB
   in 250 Hz-5 kHz`, kept in config and treated as a placeholder until the by-ear pass.
3. Verdict rows / Findings board. `ASSUMED: not now` (D11); coach context only.
4. Doubled notes. The source's second clash trigger needs MIDI. `ASSUMED: left out` until stems can be
   tied to .als tracks.
5. Where the strip shows. `ASSUMED: both` the Arrange stage and the report's Stems tab (Arrange is behind
   `arrange_enabled`; the report is not).

## Out of scope

- Part lanes, muting or soloing stems, any change to the proposal or the render.
- Correcting a measured shift automatically; per-stem shift detection (only the whole set is checked).
- Doubled-note and half-step-rub checks (need MIDI: `qa/notes.py`), the drum review (`qa/drums.py`),
  tonal balance per section, loudness, reference comparison (SPECTR has its own).
- Kick tail, kick pitch and bass ducking from `stems_check.py`.
- New rule-engine Problems / verdict rows; new specialists; any LLM call.
- Changing `phase4.stems`, `stem_clash`, `stem_balance`, the Stems tab's existing cards.
- Section-shaped blocks; block sizes other than 16.

## All Needed Context

### Documentation & References

```yaml
# Code being ported (outside this repo: copy, do not import)
- file: C:\Users\badmin\projects\TranceGen\server\hum2trance\qa\run.py
  why: analyze() lines 91-261 is the algorithm: pass 1 levels + avg spectrum per block, focus per block,
       buried, audible/overplayed/crowding, pass 2 masking, pair clash. _read() (76-84) is the streaming
       reader. Drop everything from "rubs against the bass" (263) down.
- file: C:\Users\badmin\projects\TranceGen\server\hum2trance\qa\analysis.py
  why: Port rms_db, power_db, avg_spectrum, band_power, stft_power, masked_energy, spectral_cosine and
       their constants. Do NOT port Loudness/true_peak/band_levels/slope_deviation.
- file: C:\Users\badmin\projects\TranceGen\server\hum2trance\qa\bands.py
  why: pair_bands()/words(). Its band maths is a copy of SPECTR's own analyzer.py, so reuse SPECTR's
       _band_ratios_from_spec/_clash_overlap/BAND_EDGES_HZ instead of porting it back.
- file: C:\Users\badmin\projects\TranceGen\server\tests\test_qa.py
  why: Tests to port: lines 91, 99, 144, 158 (drop the doubling assertion), 180, 202, 236, 245.
- file: C:\Users\badmin\projects\TranceGen\web\src\ui\Timeline.tsx
  why: Lines 414-427: the health lane. Note it draws one flag per finding (top 5), not a cell per block.
- file: C:\claude-workspace\TranceFinisher\tools\stems_check.py   # line 34: butter(4, [250, 5000]) band level per stem
- file: C:\claude-workspace\TranceFinisher\tools\mix_check.py     # lines 40-48: full + 250 Hz-5 kHz level per 16-bar block

# This repo
- file: components/analysis/src/audio_analysis/stems/analyzer.py    # what exists; helpers to reuse; MAX_CLASH_PAIRS
- file: components/analysis/src/audio_analysis/stems/types.py       # StemRole, FreqBand, BAND_EDGES_HZ
- file: components/analysis/src/audio_analysis/stems/__init__.py    # public surface: add measure_timeline here
- file: components/analysis/src/audio_analysis/arrange/songmap.py   # song map: song.tempo/downbeat_s/bars/bar_s/kick_agreement
- file: components/analysis/src/audio_analysis/arrange/audio_io.py  # load_44k (mix, any format), SR
- file: components/analysis/tests/stems/conftest.py + tests/arrange/synth.py   # synthetic audio fixtures
- file: components/worker/app/arrange_actor.py
  why: Actor pattern to mirror (short tx -> DSP with no tx -> short tx), _store_prep (the trigger goes
       here), object_store.resolve_local / cleanup_local.
- file: components/worker/app/tasks_dramatiq.py
  why: Lines ~376-440: resolving up to 100 stem keys on a thread pool, temp files into `fetched`,
       validate_source per stem. Line ~702: classify_stems actor on analysis-paid reading stem_paths_raw.
- file: components/worker/app/arrange_lib/persist.py                # json_safe, utc_now, idempotent mark_* helpers
- file: components/worker/app/runlog/hooks.py                       # @on_give_up("classify_stems") as the model
- file: components/worker/app/dramatiq_app.py                       # actor module imports (~line 77)
- file: components/worker/tests/test_actor_queues.py                # add the actor -> analysis-paid
- file: components/worker/tests/arrange/{conftest.py,test_prepare_actor.py}   # fake-package actor tests
- file: components/worker/app/coach_lib/context.py                  # build_context_bundle (task 9); has uncommitted edits, read first
- file: components/bff/src/Spectr.Bff/Endpoints/ArrangeEndpoints.cs # GetMap / Prepare / EnsurePrepAsync: endpoint + enqueue-failure pattern
- file: components/bff/src/Spectr.Bff/Endpoints/VersionEndpoints.cs # StemRawEntry (729), ReadRaw, OwnedVersion, ClassifyStems enqueue (1055)
- file: components/bff/src/Spectr.Bff/Services/{ArrangeAccess.cs,ArrangeProjection.cs,DramatiqQueues.cs}
- file: components/bff/src/Spectr.Data/Entities/ArrangePrep.cs + ArrangeModelConfig.cs + Migrations/20261124223643_AddArrange.cs
- file: components/shared/aimusic_shared/models_arrange.py + shared/tests/test_arrange_orm.py   # mirror pattern
- file: components/bff/tests/Spectr.Bff.Tests/{ArrangeMapTests.cs,ArrangeTestKit.cs,GuestGuardInventoryTests.cs}
- file: components/frontend-spectr-v2/src/features/arrange/ArrangeStage.tsx   # rows, playOriginalBar, lanes line (~L215)
- file: components/frontend-spectr-v2/src/features/arrange/{EnergyStrip.tsx,BarRuler.tsx,positionMap.ts,api.ts,types.ts}
- file: components/frontend-spectr-v2/src/features/results/StemsTab.tsx       # mount point; per-stem <audio> with getAccessToken (L332-360)
- file: components/frontend-spectr-v2/src/features/results/StructureCard.tsx  # a CSS-module card that works inside the report
- file: PRPs/archive/2026-11-25_arrange-m1-m3.md                    # song map contract, wire conventions
- file: PRPs/archive/2026-07-27_stems-analysis-performance.md       # the memory/FFT pathologies not to reintroduce
```

### Ported constants (verified in the source; keep the values)

| Name | Value | Source | Meaning |
|---|---|---|---|
| `BLOCK_BARS` | 16 | `rules.py:22` | block size |
| `SILENCE_DB` | -60.0 | `run.py:22` | block RMS at or under this = not playing |
| `BURIED_DB` | 12.0 | `run.py:23` | more than this under the focus part |
| `AUDIBLE_DB` | 12.0 | `run.py:24` | within this of the loudest = clearly audible |
| `OVERPLAYED` | 0.7 | `run.py:25` | share of blocks clearly audible |
| `MASKING` | 0.2 | `run.py:26` | share of the focus part's 400 Hz-4 kHz energy under a louder part |
| `CLASH` | 0.6 | `run.py:28` | spectral cosine x share of blocks shared |
| `MASK_LO, MASK_HI` | 400, 4000 Hz | `analysis.py:14` | lead band |
| `CLASH_LO, CLASH_HI` | 150, 5000 Hz | `analysis.py:15` | likeness band |
| `N_FFT` | 4096 | `analysis.py:16` | long-term spectrum (non-overlapping Hann frames, mean magnitude) |
| `STFT_N, STFT_HOP` | 2048, 1024 | `analysis.py:17` | masking frames |
| `CROWD_LO, CROWD_HI` | 250, 5000 Hz | `stems_check.py:34`, `mix_check.py:43` | crowding band (source filters with a 4th-order Butterworth; here the band is summed from the block spectrum) |
| `CROWD_PARTS` | 5 | **new**, placeholder | more parts than this within `AUDIBLE_DB` in the crowding band |
| `MASK_SKIP_DB` | 24.0 | **new** | skip the masking STFT for a stem this far under the focus (cost only) |
| `DOUBLING` | 0.5 | `run.py:29` | **not ported** (MIDI) |

### Desired tree (new files)

```
components/analysis/src/audio_analysis/stems/
  timeline_measures.py     pure functions ported from qa/analysis.py + crowd band level + constants
  timeline.py              measure_timeline(): reader, blocks, focus, checks, alignment, result dict
components/analysis/tests/stems/
  test_timeline_measures.py, test_timeline.py, test_timeline_alignment.py
components/worker/app/
  stem_timeline_actor.py   measure_stem_timeline actor + enqueue helper
  stem_timeline_lib.py     load inputs, signature, store/mark helpers
components/worker/tests/test_stem_timeline_actor.py
components/shared/aimusic_shared/models_stem_timeline.py  (+ shared/tests/test_stem_timeline_orm.py)
components/bff/src/Spectr.Data/Entities/StemTimeline.cs   (+ config, migration AddStemTimelines)
components/bff/src/Spectr.Bff/Endpoints/StemTimelineEndpoints.cs
components/bff/src/Spectr.Bff/DTOs/StemTimelineDtos.cs
components/bff/tests/Spectr.Bff.Tests/StemTimelineTests.cs
components/frontend-spectr-v2/src/features/stem-timeline/
  types.ts, api.ts, stem-timeline-helpers.ts, StemHealthStrip.tsx, StemHealthStrip.module.css,
  StemTimelineCard.tsx (report), useBlockAudition.ts (report), __tests__/…
```
Modified: `stems/__init__.py`, `arrange_actor.py` (one call in `_store_prep`'s caller), `dramatiq_app.py`,
`runlog/hooks.py`, `test_actor_queues.py`, `coach_lib/context.py` + `coach_actor.py` (task 9),
`AppDbContext`, `Program.cs` (map endpoints), `ArrangeStage.tsx`, `StemsTab.tsx`, `CLAUDE.md`, `README.md`.

### Gotchas

```python
# CRITICAL: never sf.read() a whole stem. Keep one sf.SoundFile handle per stem and read block-sized
#   slices (16 bars is ~28 s, ~5 MB mono float32). 100 handles open at once is fine. The stems-perf PRP
#   exists because whole-file work per stem took 6-11 minutes.
# CRITICAL: sample positions are per file: lo = int(t0 * file_sr). Stems may be 44.1 or 48 kHz. After the
#   read, if file_sr != 44100, resample THAT BLOCK with scipy.signal.resample_poly so every spectrum
#   shares one frequency axis (cosine across mixed rates is otherwise meaningless).
# CRITICAL: always_2d=True then mean(axis=1), dtype="float32". Past the end of a file = zeros (_read).
# CRITICAL: the mix may be MP3; the grid was measured on converters.to_wav output. Only use the mix for
#   the alignment envelope (arrange.audio_io.load_44k), never assume it is sample-exact against stems.
# CRITICAL: json. Silent blocks give FLOOR_DB (-120), never -inf/NaN; run the result through
#   persist.json_safe before the jsonb write (Postgres rejects NaN tokens).
# GOTCHA: TimeLimitExceeded is a BaseException. The actor's `except Exception` will not see it, so the
#   pending row needs an @on_give_up hook or the strip says "Measuring…" forever.
# GOTCHA: in S3 mode resolve_local downloads every stem to temp. Collect every handle in `fetched` and
#   clean up in `finally`, exactly as analyze_audio_job does; close SoundFile handles first (Windows).
# GOTCHA: stem_paths_raw entries removed by a re-stage: build the stem list from stem_paths (confirmed
#   keys) joined to stem_paths_raw by path for id/name/role; a key with no raw entry gets its file stem
#   as the name and role "other".
# GOTCHA (EF): a write-path lookup must not use AsNoTracking anywhere in the join (CLAUDE.md, stems).
# GOTCHA (EF): no partial index needed here; the unique index on song_version_id is plain.
# GOTCHA (frontend): the report's `.rdx *` reset zeroes margin/padding of CSS-module components inside
#   ReportView. StructureCard.module.css is the working example; check the card in a real browser.
# GOTCHA (frontend): the audio URL carries the access token (?t=). Build it at click time from
#   getAccessToken(), as StemsTab does, so a silent refresh never leaves a dead src.
# GOTCHA (frontend): ArrangeStage.tsx and useAbPlayer.ts have uncommitted work from other sessions.
#   Add one row; do not reformat or reorder.
# GOTCHA: bars are 0-indexed in data and shown 1-indexed. A block [16, 32) reads "Bars 17-32".
```

## Implementation Blueprint

### Data model

```
stem_timelines
  id uuid pk
  song_version_id uuid not null unique  -> song_versions(id) on delete cascade
  status text not null default 'pending'     -- pending | processing | ready | failed
  error text null                            -- one of the fixed sentences in "States"
  checks_version int not null default 0      -- timeline.CHECKS_VERSION that produced `result`
  focus_stem_id text null                    -- the user's "Measured against" pick; null = measured per block
  signature text null                        -- sha1 of (CHECKS_VERSION, tempo, downbeat_s, bars, sorted stem keys+roles, focus)
  result jsonb null
  created_at, updated_at timestamptz
```
EF entity is canonical (`StemTimeline.cs`, snake_case, config next to `ArrangeModelConfig`); mirror in
`aimusic_shared/models_stem_timeline.py` (same rule as `models_arrange.py`: never a column EF lacks).

`result` (snake_case, passed to the browser verbatim like `songMap`). Stems are referred to by index into
`stems` to keep it small:

```jsonc
{
  "checks_version": 1, "block_bars": 16,
  "grid": {"tempo": 138.0, "downbeat_s": 0.21, "bars": 352, "bar_s": 1.739},
  "blocks": [[0,16],[16,32]],
  "stems": [{"id": "<stem id>", "name": "Lead Pluck", "role": "lead", "kind": "melodic",   // melodic|bass|drums|fx
             "seconds": 612.4, "length": "same"}],                                         // same|shorter|longer
  "alignment": {"status": "ok", "lag_beats": 0, "corr": 0.93},   // ok|shifted|no_match|unchecked
  "focus": {"source": "measured", "by_block": [0, 0, null, 3]},  // source: user|measured
  "levels_db": [[-18.2, null, -21.0]],        // per stem, per block; null = not playing; 1 decimal
  "mid_db":    [[-22.4, null, -25.1]],        // 250 Hz-5 kHz, same shape
  "cells": [{"block": 2,
             "buried":  [{"stem": 4, "depth_db": 14.2}],
             "covered": [{"by": 5, "share": 0.31}],
             "crowded": {"parts": 6, "stems": [0,3,4,5,7,9]},
             "alike":   [{"a": 3, "b": 5, "cosine": 0.83}]}],     // only blocks with something to say
  "song": {"overplayed": [{"stem": 4, "share": 0.86, "blocks": [0,1,2]}],
           "pairs": [{"a": 3, "b": 5, "cosine": 0.81, "overlap": 0.7, "score": 0.567,
                      "worst_band": "mid", "shared_blocks": [2,3,4]}]},   // top 20 by score
  "findings": [{"check": "buried", "stems": [4, 0], "bars": [32, 48],
                "text": "Pad Wide sits 14 dB under Lead Pluck in bars 33-48 (5 of 22 blocks over 12 dB).",
                "numbers": {"depth_db": 14.2, "blocks": [2,5,6,9,10]}}],  // top 12, worst first
  "notes": ["length_differs"]
}
```
Size bound: 10 minutes at 174 BPM is 435 bars = 28 blocks. 100 stems: `levels_db` + `mid_db` = 2 x 2,800
numbers (~34 KB); `cells` capped at 8 entries per list per block (~25 KB worst); 20 pairs (~4 KB); 12
findings (~4 KB); stems list (~10 KB). Under 100 KB in the worst case; the test asserts under 200 KB. When
alignment is not `ok`, `cells`, `song`, `findings`, `levels_db`, `mid_db` and `focus` are empty.

### Tasks, in order

```yaml
Task 1 — measures (analysis):
  CREATE components/analysis/src/audio_analysis/stems/timeline_measures.py
    - PORT from qa/analysis.py: FLOOR_DB, power_db, rms_db, avg_spectrum, band_power, stft_power,
      masked_energy, spectral_cosine, constants MASK_*/CLASH_*/N_FFT/STFT_*. numpy + scipy only.
    - ADD band_level_db(spectrum, sr, lo, hi) for the 250 Hz-5 kHz level (power_db of band_power).
    - REUSE analyzer._band_ratios_from_spec/_clash_overlap + types.BAND_EDGES_HZ for worst_band
      (pair_bands in qa/bands.py is a copy of these).
  CREATE tests/stems/test_timeline_measures.py (port test_qa.py lines 91-111 + silence case).

Task 2 — measure_timeline (analysis):
  CREATE stems/timeline.py with CHECKS_VERSION = 1, the ported thresholds, and
    measure_timeline(stems: list[StemInput], grid: dict, *, mix_path: str | None,
                     focus_stem_id: str | None = None, on_progress=None) -> dict
    StemInput = (id, name, role, path). Returns the `result` dict above. Raises ValueError only for an
    unusable grid (bars < 1 or bar_s <= 0).
  EXPORT measure_timeline + CHECKS_VERSION from stems/__init__.py (import-light: no librosa needed).
  CREATE tests/stems/test_timeline.py, test_timeline_alignment.py.

Task 3 — table (BFF + shared):
  CREATE StemTimeline.cs + config; DbSet on AppDbContext; `dotnet ef migrations add AddStemTimelines`.
  CREATE aimusic_shared/models_stem_timeline.py + shared/tests/test_stem_timeline_orm.py
    (MIRROR test_arrange_orm.py: table builds on sqlite, columns match).

Task 4 — worker actor:
  CREATE worker/app/stem_timeline_lib.py, stem_timeline_actor.py (actor_name "measure_stem_timeline",
    queue_name "analysis-paid", max_retries=1, time_limit=1_200_000).
  MODIFY arrange_actor.prepare_arrangement: after _store_prep, when error is None, call
    stem_timeline_actor.enqueue_if_stems(vid) inside try/except (best-effort, never fails the prep).
  MODIFY dramatiq_app.py (import the module), runlog/hooks.py (@on_give_up -> mark failed),
    tests/test_actor_queues.py (expected queue + "batch DSP not on ai/coach" list).
  CREATE worker/tests/test_stem_timeline_actor.py (fake audio_analysis.stems, as tests/arrange/conftest.py).

Task 5 — BFF endpoints:
  CREATE StemTimelineEndpoints.cs, group /versions/{versionId:guid}/stem-checks, RequireAuthorization:
    GET  ""  -> 404 when not the owner's version or no row; else StemTimelineDto
               {versionId, status, error, focusStemId, result (verbatim jsonb), updatedAt}.
    POST ""  body {focusStemId?: string|null}
      - 404 not owner; 409 stem_checks_needs_stems when StemPaths is empty; 409 stem_checks_needs_map
        when the prep row is not ready; 400 when focusStemId is not an id in StemPathsRaw.
      - upsert the row (tracked query), status pending, error null, focus_stem_id = body value; enqueue on
        DramatiqQueues.AnalysisPaid; enqueue failure -> status failed + 503 (MIRROR EnsurePrepAsync).
      - 202-style: return the DTO. No .AllowGuest(): GuestGuard closes it; inventory test unchanged.
  Errors through ErrorEnvelope.Build. CREATE StemTimelineTests.cs.

Task 6 — frontend data + helpers:
  CREATE features/stem-timeline/{types.ts,api.ts,stem-timeline-helpers.ts}
    - useStemTimeline(versionId, {autoStart}): GET, 404 -> null, poll 2 s while pending/processing
      (MIRROR useArrangeMap incl. the one-shot auto POST when the row is missing, the version has stems,
      the map is ready and the viewer is the owner and not a guest; this back-fills existing versions).
    - useMeasureStems(versionId): POST {focusStemId}; on success setQueryData (never leave a
      staleTime:Infinity cache behind a client write).
    - helpers (pure): cellAt(result, block), cellLines(result, cell) -> string[] with the exact wording
      above, cellHeading, blockStartBar, overplayedLines, leftOutLine, stateLine(dto, map).

Task 7 — strip component + Arrange mount:
  CREATE StemHealthStrip.tsx (+ module css): props {result, scaleBars, onPlayBar(bar), busyLine?,
    focusStemId, onFocusChange?}. Cells are <button>s absolutely positioned by bar/scaleBars.
  MODIFY ArrangeStage.tsx: when map.song.capability is 'stems' or 'als_stems', render the strip as a row
    directly under <OriginalRow>, onPlayBar={playOriginalBar}. Leave the lanes line as it is.

Task 8 — report mount:
  CREATE StemTimelineCard.tsx ("Where it happens"): useArrangeMap(versionId,{autoPrepare:false}) for
    bars + SectionStrip compact, the strip, and useBlockAudition for click-to-play.
  CREATE useBlockAudition.ts: one <audio> (no Web Audio), src `/api/versions/{id}/audio?t=<token>` built
    at click time; play(seconds) sets currentTime after loadedmetadata; stop(); playing flag.
  MODIFY StemsTab.tsx: mount the card above `fixboard` when versionId is set. Nothing else moves.

Task 9 — coach context:
  MODIFY coach_lib/context.py build_context_bundle: optional `stem_timeline: dict | None`; when given and
    alignment ok, add a "stem_timeline" key: block_bars, focus source, and the top 5 findings as
    {check, parts, bars: "33-48", text}. MODIFY coach_actor.py to load the row by the analysis's version.
  Tests in worker/tests/test_coach_context.py (present / absent / not aligned -> key absent).

Task 10 — docs: CLAUDE.md (BFF key routes, worker actor roster, a short "Stem checks on the timeline"
  section), README.md feature list, docs/runbook.md only if a knob is added.
```

### Pseudocode for the tricky parts

```python
# Task 2 — one pass, block-major. All handles open; one block of each stem in memory at a time.
def measure_timeline(stems, grid, *, mix_path, focus_stem_id=None, on_progress=None):
    bar_s, t0, bars = grid["bar_s"], grid["downbeat_s"], grid["bars"]
    blocks = [(b, min(b + BLOCK_BARS, bars)) for b in range(0, bars, BLOCK_BARS)]
    opened = [_open(s) for s in stems if readable(s)]          # sf.SoundFile; unreadable -> notes, skipped
    try:
        kind = {s: KIND[s.role] for s in opened}               # D7
        synths  = [s for s in opened if kind[s] not in ("drums", "fx")]
        melodic = [s for s in synths if kind[s] == "melodic"]
        beat_env = {s: [] for s in opened}                     # per-beat power, for alignment
        for bi, (a, b) in enumerate(blocks):
            x = {}                                             # block audio, freed at loop end
            for s in opened:
                x[s] = _read_44k(s, t0 + a * bar_s, t0 + b * bar_s)     # per-file sr; resample block if needed
                s.levels.append(rms_db(x[s])); beat_env[s] += _beat_power(x[s], (b - a) * 4)
                if kind[s] in ("melodic", "bass") and s.levels[-1] > SILENCE_DB:
                    spec = avg_spectrum(x[s], SR)
                    s.clash_vec[bi] = _band_slice(spec, CLASH_LO, CLASH_HI).astype(np.float32)  # ~450 bins kept
                    s.lead_pow[bi]  = band_power(spec, SR)                                       # 400-4k
                    s.mid_db[bi]    = band_level_db(spec, SR, CROWD_LO, CROWD_HI)
                    s.band_ratio[bi] = _band_ratios_from_spec(freqs, spec)                       # 7 floats
            f = _focus(bi, melodic, focus_stem_id)             # user pick if playing, else max lead_pow > 0
            _buried(bi, f, melodic)                            # f.level - s.level > BURIED_DB, both playing
            _audible_and_crowded(bi, synths, melodic)          # ported: within AUDIBLE_DB of the loudest synth
                                                               # crowded: melodic within AUDIBLE_DB of the top mid_db
            if f is not None:
                fp = stft_power(x[f], SR)
                for s in melodic:
                    if s is f or not playing(s, bi) or f.levels[bi] - s.levels[bi] > MASK_SKIP_DB: continue
                    m, t = masked_energy(fp, stft_power(x[s], SR))      # one STFT at a time, not kept
                    _add_masking(s, bi, m, t)
            on_progress and on_progress(bi + 1, len(blocks))
        align = _alignment(beat_env, mix_path, grid)           # see below
        if align["status"] in ("shifted", "no_match"):
            return _empty_result(grid, blocks, opened, align)
        pairs = _pairs(synths, blocks)                         # ported: cosine of summed shared-block vectors
                                                               # x overlap; per-block cosine for cells
        return _result(...)                                    # cap lists, round, findings worst first
    finally:
        for s in opened: s.sfh.close()

# cells vs song (D8):
#   buried cell  : this block's depth > BURIED_DB.            song finding: ported (worst block + count)
#   covered cell : this block's m/t > MASKING.                song finding: ported (sum m / sum t > MASKING)
#   crowded cell : melodic parts within AUDIBLE_DB of the top 250-5k level > CROWD_PARTS
#   alike cell   : pair's song score (cosine x overlap) >= CLASH and both play in this block
#   overplayed   : song only, ported (share of blocks clearly audible > OVERPLAYED, melodic only)

# alignment — is the whole stem set where the mix is?
def _alignment(beat_env, mix_path, grid):
    if mix_path is None: return {"status": "unchecked", ...}
    mix = per_beat_power(load_44k(mix_path).mean(axis=0), grid)     # whole mix once (~150 MB), then freed
    summed = sum of beat_env over all stems                          # power sum; fine for an envelope
    a, b = to_db(mix).clip(-60), to_db(summed).clip(-60)
    corr = {lag: pearson(a, shift(b, lag)) for lag in range(-64, 65)}   # beats; +-16 bars
    best = max(corr, key=corr.get)
    if corr[best] < ALIGN_MIN_CORR:                      return no_match      # 0.5, placeholder
    if abs(best) >= 4 and corr[best] - corr[0] >= 0.1:   return shifted(lag_beats=best)
    return ok
# Block measures are 28 s averages, so an offset under a bar does not change a cell; that is why the
# test is at beat resolution and only speaks from one bar up.
# Length note: a stem whose length differs from the mix by more than one bar gets length shorter/longer
# and the "different length" line; it is still measured.

# Task 4 — actor (3-phase, like render_arrangement)
def measure_stem_timeline(version_id):
    job = lib.load(vid)   # short tx: version, stem_paths(+raw), prep (must be READY with a dict song_map),
                          # row get-or-create; compute signature; if row.ready and row.signature == sig and
                          # row.checks_version == CHECKS_VERSION -> return (redelivery / boundary-only prep)
                          # no stems -> delete nothing, return; prep failed -> mark failed with the
                          # "No bar grid…" sentence; else status processing
    fetched = []
    try:
        local = resolve all stem keys on a ThreadPoolExecutor(8) (MIRROR tasks_dramatiq ~L388),
                validate_source each (drop a bad stem, keep going); resolve the mix
        result = st.measure_timeline(inputs, job.grid, mix_path=mix_local, focus_stem_id=job.focus)
    except Exception: lib.mark_failed(vid, "Couldn't measure the stems this time."); return
    finally: cleanup_local each
    lib.store(vid, result, sig)   # short tx; only if the row is still processing AND its focus_stem_id
                                  # still equals job.focus (a newer POST wins: stay pending, like _store_prep)
```

### Runtime and memory (estimates to confirm with the perf test)

- Memory: one block per stem at a time (~5 MB), two STFT power maps at a time (~1.7 MB each as float64),
  kept per stem per block: ~450 float32 + a few scalars. 100 stems x 28 blocks is about 5 MB kept. The mix
  for the alignment check is the largest single allocation (~150 MB for 7 minutes), freed before return.
  This is below what the prep and the analysis already use on a one-thread worker.
- Time is dominated by FLAC decode (every stem is read once end to end) plus one 4096 FFT pass per stem and
  one 2048 STFT per melodic stem per block. Expectation: around 1-3 minutes for 30 stems of a 7-minute
  song, 5-8 minutes for 100. `time_limit` is 20 minutes. If the perf test shows worse, the first lever is
  deriving the long-term spectrum from the masking STFT (one transform instead of two) and the second is
  lowering `MASK_SKIP_DB`; both keep the stored numbers within test tolerance.
- S3 mode downloads every stem to temp disk first, exactly as the analysis job does today.

### Rule engine: not in this PRP

The `verdicts.where` column fits (`ProblemWhere` already has `start_seconds`/`end_seconds`, and
`formatWhere` renders them), so the door is open. It is left for a follow-up because: a verdict row gets a
severity and a priority score, and these thresholds are uncalibrated outside one genre; the rule engine
reads `analyses.final_json`, which this data is deliberately not in; `run_rule_engine_for_analysis(force=
True)` deletes every `rule_engine.*` row, so rows written by another actor would vanish on a re-run; and
the stem checks finish minutes after the Findings board first renders. The coach still gets bar-cited
findings through its context (task 9), with no score attached. Follow-up shape: a writer called by this
actor, `specialist="rule_engine.stem_timeline_<check>"`, `kind="observation"`, `suspected=True`,
`data_tier="stems"`, `where={"start_seconds","end_seconds"}`, re-invoked at the end of a forced re-run.

### Integration Points

```yaml
DATABASE:  migration AddStemTimelines (one table, unique index on song_version_id, FK cascade). No seed.
QUEUE:     actor measure_stem_timeline on analysis-paid (already declared in dramatiq_app; no new pool,
           no start-spectr.ps1 or compose change).
ROUTES:    app.MapStemTimelineEndpoints() next to MapArrangeEndpoints in Program.cs.
DELETION:  rows cascade from song_versions; no stored objects. Demo snapshot: not exported (the strip
           shows nothing for the shared demo unless the owner later asks for it).
FLAGS:     none. Not behind arrange_enabled (the report mount must work without Arrange).
```

## Validation Loop

### Level 1: syntax and style
```bash
ruff check components/analysis/src/ components/worker/ components/shared/
mypy components/worker/app/ --ignore-missing-imports
cd components/bff && dotnet build
cd components/frontend-spectr-v2 && npx tsc -b && npm run lint
```

### Level 2: unit tests (each new unit: expected use, edge, failure)
```bash
pytest -q components/analysis/tests/stems/test_timeline_measures.py components/analysis/tests/stems/test_timeline.py components/analysis/tests/stems/test_timeline_alignment.py
pytest -q components/analysis/tests/test_pipeline.py          # goldens untouched
pytest -q components/shared/tests/test_stem_timeline_orm.py
pytest -q components/worker/tests/test_stem_timeline_actor.py components/worker/tests/test_actor_queues.py components/worker/tests/test_coach_context.py
cd components/bff && dotnet test --filter "FullyQualifiedName~StemTimelineTests|FullyQualifiedName~GuestGuardInventoryTests"
cd components/frontend-spectr-v2 && npx vitest run src/features/stem-timeline
./scripts/test-changed.ps1
```

| Unit | Expected use | Edge | Failure |
|---|---|---|---|
| `timeline_measures` | louder in-band part gives a high masking share; identical sounds cosine 1 | silence gives -120 dB and 0, never NaN | block shorter than one FFT frame is padded, not an error |
| `measure_timeline` | sine 15 dB under the focus is buried in exactly the blocks it plays, 6 dB under is not; untagged: loudest 400 Hz-4 kHz part is the focus per block; user pick overrides | 48 kHz stem among 44.1 kHz; stem shorter than the song; last block shorter than 16 bars; one melodic stem; a drums-role stem is never the focus | unreadable file is skipped and named in `notes`; grid with 0 bars raises ValueError |
| alignment | aligned synthetic set is `ok` | stems delayed 8 beats are `shifted`, lag 8, no cells | unrelated noise stems are `no_match`, no cells; `mix_path=None` is `unchecked` and cells are produced |
| size | 100 stems x 28 blocks result serialises under 200 KB | | |
| reader | the largest slice ever requested is one block (spy on the reader) | | |
| actor | stems + ready prep -> ready row with signature | same signature -> returns without measuring; a POST during the run leaves the row pending | no stems -> no row; prep failed -> failed with the grid sentence; exception -> failed; give-up hook -> failed |
| BFF | owner GET returns the row; POST sets pending and enqueues | POST with `focusStemId: null` clears the pick | other user's version 404; no stems 409; map not ready 409; unknown stem id 400; guest POST blocked; queue down 503 + failed row |
| helpers / strip | each line's exact wording; cell left/width from bars; click calls `onPlayBar(32)` for block 2 | quiet cell, no-focus cell, short last cell, 1-indexed bars | every state line; not-aligned renders the line and no cells |

### Level 3: integration
```bash
./scripts/start-spectr.ps1          # per docs/STARTUP.md; restart the BFF before a live pass
# Upload a mix + stems in the UI, wait for the report, then:
curl -s -H "Authorization: Bearer $T" http://localhost:5000/api/versions/$V/stem-checks | head -c 600
# Expected: {"versionId":"…","status":"ready",…,"result":{"checks_version":1,…}}
# Run log: data/logs/worker/runs/<date>/…measure_stem_timeline….log ends status=ok with the elapsed time.
```

### Level 4: by ear and eye (required before "done")
- A real Live "All Individual Tracks" export of the owner's: `D:/OneDrive/Music/Projects/51_2_p` (the
  folder `stems_check.py` documents) with its mix. Open every amber cell, click, listen, and note agree /
  disagree per line in `output/analysis/<date>_stem-timeline-ear-check/notes.md`.
- Cross-check two cells' 250 Hz-5 kHz levels against `python tools/mix_check.py <mix> --bpm <bpm>` and
  `stems_check.py` in TranceFinisher (same blocks; expect agreement within about 1 dB, the filter differs).
- Re-export the same stems with eight bars of silence in front and confirm the "don't line up" line.
- Record wall time for that set and for the largest stem set in the dev library in the PRP's close-out.

## Final validation checklist
- [ ] `./scripts/test-changed.ps1 -Full` green; pipeline goldens unchanged.
- [ ] All state lines seen in a real browser on both mounts (Arrange stage, report Stems tab).
- [ ] A mix-only version looks exactly as before on both pages.
- [ ] Guest: strip visible when the row exists; no Try again, no focus menu.
- [ ] By-ear pass done and logged; `CROWD_PARTS` and `ALIGN_MIN_CORR` either confirmed or changed.
- [ ] CLAUDE.md and README.md updated; no file over ~500 lines.

## Overlap with other PRPs

- `PRPs/surface-latent-analysis-datapoints.md` item 6 adds whole-track per-stem classifier features inside
  phase 4. Different data, inside the pipeline; no shared code. No conflict.
- `PRPs/arrange-trust-and-hear-the-change.md` and `PRPs/arrange-leave-with-a-plan.md` edit `ArrangeStage`,
  `useAbPlayer`, `EnergyStrip`, `ProposalCard`. This PRP adds one row to `ArrangeStage` and reuses
  `playFrom`; build after them or merge by hand.
- `PRPs/arrange-als-export.md` D10 and `PRPs/archive/2026-11-25_arrange-m1-m3.md` (follow-ups) name a later
  "parts lanes" PRP. This strip is not lanes and keeps the "Part lanes come next" line. The per-section
  part budgets (`rules.py` `BUDGET`) belong to that PRP, which is why crowding here uses one number.
- `PRPs/detection-engine-spec.md`: its "observation, is it intentional?" wording is followed.
- Archive stems plans (2026-04-26 integration, 2026-06-16 bulk upload, 2026-07-27 performance) are all
  whole-track; none has a time axis.

## Anti-patterns to avoid
- Don't add a pipeline phase or write into `final_json`; don't regenerate goldens for this.
- Don't load whole stems, and don't keep every block's STFT.
- Don't infer the focus part from a role or a file name.
- Don't show cells when the alignment check failed; don't "fix" the shift silently.
- Don't use red, grades, scores or imperative wording ("turn down the pad").
- Don't re-dispatch an analysis to change the focus part; POST `/stem-checks` only re-measures.
- Don't change `phase4.stems`, `MAX_CLASH_PAIRS`, `stem_clash` or `stem_balance`.
- Don't put the actor on `ai`, `coach` or `arrange`.

## Confidence

**7 / 10** for a one-pass build. The DSP is a straight port with tests to port alongside, and every layer
has a close pattern to mirror. The risks are the two new, uncalibrated pieces (the alignment test and the
crowding number), real-world run time on 100 stems, and merge friction in `ArrangeStage.tsx`, which other
sessions are editing.
