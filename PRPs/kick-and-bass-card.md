name: "Kick and bass card: how the two sit together, measured from stems"
description: |
  When an upload includes a kick stem and a bass stem, measure four things and show them as a small card of
  numbers in the Stems tab, plus low-severity "observation" findings: kick tail length, kick tail pitch
  against the key, kick level against bass level in the low band, and how far the bass drops under each
  kick. A second, optional part adds a short drum review (kick click, hats, snare/clap, doubled layers).
  Port of C:\claude-workspace\TranceFinisher\tools\stems_check.py and
  C:\Users\badmin\projects\TranceGen\server\hum2trance\qa\drums.py (review_stems), reconciled.
  Every line is a measurement with a "check by ear" note. Nothing here changes the mix or offers a fix.

Status: DRAFT, written 2026-12-02. Not approved for build.

---

## Goal

A producer who uploaded stems opens the report's **Stems** tab and sees a card titled **Kick and bass**
with four measured lines, the 90 seconds they were measured over, and the files they were measured from.
Where a number sits outside a usual range, a low-severity finding marked **Unverified** appears on the
Findings board with the same number and a "check by ear" sentence. A plain mix upload is unchanged in
every way.

## Why

- The kick and bass relationship is the first thing a dance producer checks and the hardest to judge from
  a mix alone. With stems it can be measured directly instead of inferred. Today the only kick/bass rule
  is `missing_sidechain`, which guesses from full-band loudness and says so in its own docstring.
- Both source projects already measure this on the owner's real songs, and both recorded the same warning:
  **retuning a kick and EQing "by the numbers" made a real mix worse** (TranceFinisher `CLAUDE.md` rule 7;
  TranceGen `docs/prps/12-drum-review-and-device-setup.md`), and lowering a bass low cut from 36 to 25 Hz
  closed a measured sub gap but **sounded worse and was rejected** (TranceFinisher `songs/51/log.md`,
  2026-11-25). So this feature reports and never prescribes.
- It honours the standing rules: additive only, no new score or grade, stems stay a bonus tier, numbers
  shown and the producer decides.

## What (user-visible behaviour)

### The card (Stems tab, first thing above the stem list)

Title **Kick and bass**. One state at a time:

| State | When | What is shown |
|---|---|---|
| Hidden | No stems, stems failed, or an analysis made before this feature (`phase4.stems.kick_bass` absent) | Nothing. The Stems tab looks as it does today. |
| No kick, drums bus present | `status = "no_kick_stem"`, `drums_bus = true` | "Your drums came in as one stem, so the kick can't be measured on its own. Upload the kick as a separate stem to see these numbers." |
| No kick at all | `status = "no_kick_stem"`, `drums_bus = false` | "There is no kick stem in this upload, so there is nothing to measure here." |
| Kick unreadable | `status = "no_hits"` | "The kick stem is too quiet or too short to measure." |
| Measuring failed | `status = "failed"` | "The kick and bass couldn't be measured on this upload. The rest of the stem analysis is unaffected." |
| Measured | `status = "ok"` | The lines below. |

Measured state, top line (small, muted):
"Measured over the busiest 90 seconds (2:10 to 3:40), 206 kick hits. Kick: `Kick.flac`. Bass:
`Bass.flac`, `Sub.flac`." (file names come from the stem list the tab already loads; if they can't be
matched the names are left out).

Then four rows, each a label, the number, and one plain sentence:

1. **Kick tail** `185 ms`
   - Kick spacing matches the tempo: "Time for the kick to fall 20 dB. The kick lands every 435 ms
     (138 a minute), so the tail takes up 43% of the gap. About half or less is common."
   - Kick spacing does not match the tempo read (broken pattern, or tempo unsure): "Time for the kick to
     fall 20 dB. The kick lands about every 652 ms in this section."
   - Tail never falls 20 dB before the next hit: number shows "longer than the gap" and the sentence
     "The kick has not fallen 20 dB by the time the next one lands."
2. **Kick tail pitch** `49.1 Hz · G1 +3 cents`
   - Key usable: "The track reads as A. The kick settles 3 cents above G, which is 197 cents below the
     root (A) and 303 cents above the fifth (E)." Always followed by: "Check by ear before retuning.
     Tuning a kick to the number has made mixes worse."
   - Key not usable: "The key read isn't sure enough to compare the kick against. Check by ear."
   - Pitch unreadable (tail too short, or hits disagree by more than 25 cents): number shows "—" and
     "The kick's tail is too short or too uneven to read a pitch from."
3. **Kick against bass, 35 to 120 Hz** `kick +2.9 dB`
   - "The kick is 2.9 dB over the bass in the low band." / "…under the bass…". No bass stem: the row
     reads "No bass stem in this upload, so the kick-against-bass numbers are left out." (rows 3 and 4
     collapse into that one line).
4. **Bass under the kick** `6.8 dB`
   - "The bass is 6.8 dB quieter right after each kick than it is between kicks."
   - Bass silent on the kick: number "—", "The bass isn't playing when the kick hits, so there is nothing
     to duck. That is a pattern choice, not a problem."
   - Too few hits with bass under them: "—", "The bass doesn't play under enough kicks to measure this."

Footer, always: "These are measurements, not instructions. Nothing here changes your mix."

A row whose finding fired shows a small **See finding** link that opens it on the Findings board
(`onShowFinding`, already passed to `StemsTab`).

### The findings (Findings board, all `Minor`, all badged `Measured` + `Unverified`)

Fired only outside the usual ranges in "Thresholds" below. Each has no fix; the board already prints
"No one-click fix — this is an observation." for `fixable = false`.

| Slug | Headline | Summary |
|---|---|---|
| `kick_tail_long` | "Kick tail runs 310 ms, 71% of the gap between kicks" | "The kick takes 310 ms to fall 20 dB and the next one lands 435 ms later. About half the gap or less is common. A long tail can blur into the bass; listen to the low end with the bass muted, then unmuted, before changing anything." |
| `kick_tail_off_key` | "Kick settles 42 cents from the root and fifth" | "The kick's tail sits at 51.2 Hz. That is 42 cents below A (the root) and 58 cents above E (the fifth). Check by ear before retuning: tuning a kick to the number has made mixes worse." |
| `kick_bass_low_balance` | "Bass is 8.6 dB over the kick in 35 to 120 Hz" | "In the low band the kick is 8.6 dB under the bass. Many mixes have the kick level with the bass or a little over it. Compare against a track you trust at matched volume before moving a fader." |
| `bass_duck_depth` | "Bass barely moves under the kick (1.1 dB)" / "Bass drops 14.5 dB under the kick" | "The bass is 1.1 dB quieter right after each kick than between kicks. Between 2 and 12 dB is usual. Listen for whether the kick and bass blur together before adding a ducker." (deep case: "…That is deep. Listen for the bass pumping more than you want.") |

### Success Criteria

- [ ] `phase4.stems.kick_bass` is present whenever the stems block is `status == "ok"`; absent otherwise.
      Mix-only output is byte-identical (`phase4_no_stems.json` golden untouched).
- [ ] Synthetic checks: tail pitch of a 58 Hz sweep kick within 10 cents; bass ducked by 6.0 dB reads
      6.0 ± 1.0; kick tail of a known exponential decay within 15 ms; kick vs bass of two equal sines
      within 0.5 dB.
- [ ] Drums-only upload → `status = "no_kick_stem"`, `drums_bus = true`, no rule fires.
- [ ] A measuring error never fails the stems block or phase 4 (`status = "failed"`, rest intact).
- [ ] Four rules registered, each `data_tier="stems"`, `kind="observation"`, `fixable=False`,
      `suspected=True`, `severity="minor"`; each returns `None` on absent inputs; each passes
      `validate_verdict`.
- [ ] `test_schema_contract_lints.py` green with **no** new baseline entries.
- [ ] Card renders every state in the table above; old analyses show no card.
- [ ] `./scripts/test-changed.ps1 -Full` green.
- [ ] By ear/eye: run on `D:/OneDrive/Music/Projects/51_2_p` and compare with
      `python tools/stems_check.py` (see Validation level 4). The owner reads the card on one of his own
      songs and agrees the sentences are true.

## Decisions taken (ASSUMED, reversible)

| # | Decision |
|---|---|
| D1 | **Inside phase 4's stems block**, as a new key `phase4.stems.kick_bass`, not a separate actor. Reasons: the rule engine reads only `final_json`; the Stems tab already receives `phase4.stems` verbatim; per-phase re-run covers it; no table, endpoint, storage key or queue is needed. Cost is about 1 to 3 s on top of a ~48 s stems phase. The Arrange-prep "beside the pipeline" precedent is for work that stores files and has its own lifecycle; this has neither. |
| D2 | **Goldens:** only `phase4_with_stems.json` changes, by one added key. Regenerate with `UPDATE_SNAPSHOTS=1`, and the reviewer confirms the diff is the added key only. `phase4_no_stems.json` and `phase5_with_stems.json` must not change. `ANALYSIS_SCHEMA_VERSION` goes `2.2.0` → `2.3.0` (its comment says it is bumped when the field set changes). |
| D3 | **Tempo-free measuring.** The beat length comes from the kick's own hits (median gap), not from `phase1.bpm`. `phase1.bpm` is used only to label the gap as "a beat". This removes the half/double-time problem from the measurements (see "Tempo and key"). |
| D4 | **One implementation per metric** (table below). numpy only, no new dependency. |
| D5 | **Thresholds: speak only where both source projects would agree something is unusual.** All four rules ship `suspected=True`. |
| D6 | `fixable=False`, `fix=None`. Not routed to a solver, never in the Fix Rack, never toggleable in Listen (the Listen chain processes the mix, not stems). |
| D7 | New rules live in a new module `verdict_lib/rules_kick_bass.py` (the engine file is already 1,334 lines), registered through the existing `@single` decorator. |
| D8 | Part B (drum review) is specified here but is a separate milestone. Build Part A, let the owner read it on real songs, then decide. |

## Port: what each source does and which one to keep

Real constants, read from the code on 2026-12-02.

| Metric | TranceFinisher `stems_check.py` | TranceGen `qa/drums.py` | Keep | Why |
|---|---|---|---|---|
| Window | Loudest 90 s of the **mix**, 10 s steps (`--dur 90`) | First block where a drum stem is above the silence floor | 90 s where kick and bass are both busiest (new, see Task 2) | The mix's loudest stretch can be a breakdown-free drop without bass; TranceGen's "first block" is often the intro. |
| Hit detection | Hilbert envelope, 64-sample smooth, `find_peaks(height=0.5·max, distance=0.3 s)`, first 80 | `onsets()`: 5 ms RMS frames (`FRAME_S`), ≥ `ONSET_FLOOR 0.25` of loudest, ≥ `MIN_GAP_S 0.1` apart, walked back to 10% of the peak | TranceGen `onsets()` | Finds the start of the hit, not the peak; 0.3 s spacing drops fast kick patterns; numpy only. |
| Tail length | **Average** envelope of the hits over 400 ms, first sample below −20 dB | `decay_ms()`: per hit, peak → below 10% (−20 dB), **median**, `MAX_HITS 16` | TranceGen, up to 32 hits spread across the window | TranceFinisher's `np.argmax(db < -20)` returns **0 ms** when the tail never falls within 400 ms; the per-hit median returns "no value" instead. |
| Tail pitch | Average waveform of the 60 to 250 ms tail, 2^18 FFT, peak in **30 to 150 Hz**, no interpolation, prints "Tune by ear only." | `kick_tail_pitch()`: per hit, tail starts after the envelope falls to 35% (at least 100 ms in), ends at 3% / next hit / 600 ms; 2^18 FFT (`N_FFT_TAIL`), parabolic interpolation, **25 to 200 Hz**, median + `spread_cents` | TranceGen method, TranceFinisher band (30 to 150 Hz) | Per-hit median gives a spread to gate on; the adaptive start skips the pitch sweep. The narrower band keeps the third harmonic of a ≤ 50 Hz kick (which reads as the fifth) out of the search. |
| Kick vs bass | 4th-order Butterworth **35 to 120 Hz**, RMS level difference; text: "trance usually wants the kick level with or above the bass" (the README's "about 3 dB" is the result on one finished song, not a constant in code) | FFT band power **40 to 120 Hz** (`LOW_BAND`), flagged beyond ±6 dB (`KICK_BASS_DB`) | FFT band power, **35 to 120 Hz** | A kick tuned to D#1 (38.9 Hz) or E1 (41.2 Hz) sits on or under a 40 Hz edge. FFT band power has no filter ringing and needs no scipy. |
| Bass ducking | Bass 35 to 120 Hz Hilbert envelope; "on" = mean 4.5 to 50 ms after the kick peak, "off" = mean **45 to 70% through the beat**; one ratio of the means; "−6 to −12 dB is normal"; needs `--bpm` | `sidechain_db()`: 30 ms sliding RMS (`SIDECHAIN_WIN_S`), level 100 to 20 ms **before** the hit vs the **minimum** in the 120 ms after; per-hit, median, ≥ 4 hits; healthy 2 to 10 dB | Hybrid: TranceGen's envelope, per-hit median and "minimum in the first 120 ms"; TranceFinisher's reference window (45 to 70% of the gap) | With an off-beat bass (the trance default) the stretch just before a kick is often silence, so TranceGen's reference is empty; mid-gap is where the bass plays. The gap comes from the kick hits, so no BPM is needed. |

### Thresholds (reconciled)

| Rule | Fires when | Sources | Why this line |
|---|---|---|---|
| `kick_tail_long` | tail > 60% of the gap, only when the gap matches the tempo | TranceFinisher: "aim for about half a beat"; finished song measured 185 ms at 138 BPM (43%). TranceGen: no threshold | "About half" plus a margin for the different envelope. Short tails are never flagged. |
| `kick_tail_off_key` | > 30 cents from **both** root and fifth, key usable, pitch spread ≤ 25 cents | TranceGen `OFF_KEY_CENTS = 30.0`. TranceFinisher refuses to judge | Only source. The spread gate is new. |
| `kick_bass_low_balance` | beyond ±6 dB | TranceGen ±6. TranceFinisher's good result (+3) is inside; its two logged problem states (−7.9, −8.6 dB) are outside | The two agree at ±6. |
| `bass_duck_depth` | < 2 dB or > 12 dB | TranceGen healthy 2 to 10; TranceFinisher normal 6 to 12 | The measures differ, so only the union's edges are safe: under 2 both call too little, over 12 both call heavy. Between 2 and 12 nothing is said. |

These numbers come from two songs' worth of experience. They go in `genre-profiles.json` (same values in
all three profiles for now) so they can be tuned without code, and every rule is `suspected=True`.

## Tempo and key

- **Half/double-time BPM.** `phase1.bpm` can be an octave off (`octave_fold` in
  `phase3_genre_specific.py` and the `tempo_octave_error` rule exist because of it). The measurements do
  not use it. Phase 4 computes `kick.spacing_ms` (median gap between hits) and, when `phase1.bpm` is
  available, `tempo_match`: `"same"` if `60000/spacing_ms` is within 3% of `bpm`, `"double"`/`"half"` if
  within 3% of `bpm×2` / `bpm÷2`, else `"none"`. The card's "(138 a minute)" is always the kick's own
  rate. `kick_tail_long` fires only when `tempo_match != "none"`. If the track really has a half-time
  kick, the gap is two beats and the rule is more lenient, never stricter: the error falls toward silence.
- **Key.** `phase1.key_estimate.key` is the loudest pitch class in the chroma, not a full key fit
  (`phase1_universal._key_estimate` docstring). Root = that pitch class, fifth = root + 7 semitones; mode
  is not needed. The key is **usable** only when `key_estimate.confidence >= 0.5` **and** the top two
  `profile_corrs` differ by more than 0.05 (the same two numbers the `modal_ambiguity` rule uses, so the
  two never disagree). Not usable → the card shows the note and says the key isn't sure enough; no
  finding.
- `PRPs/chords-progression-and-camelot.md` (in flight, another session) may add a better key read. If it
  lands first, read the root from there; the contract here is only "a root pitch class and a usable flag".

## All Needed Context

```yaml
# Code being ported (outside this repo: copy the method, do not import)
- file: C:\claude-workspace\TranceFinisher\tools\stems_check.py        # 64 lines; lines 45-61 are the kick/bass part
- file: C:\claude-workspace\TranceFinisher\tools\audiolib.py           # load(): sf.read with start/frames = cheap windowed read
- file: C:\Users\badmin\projects\TranceGen\server\hum2trance\qa\drums.py
  why: envelope, sliding_rms, onsets, kick_tail_pitch, decay_ms, click_db, sidechain_db, coinciding,
       _band_power. Lines 23-44 are the constants. review_stems (270-376) shows how findings are worded.
- file: C:\Users\badmin\projects\TranceGen\server\tests\test_drum_review.py
  why: Synthetic generators to copy into the test: hits(), ducked_bass(depth_db), and the accuracy bars
       (pitch within 10 cents; sidechain within 1 dB).

# This repo
- file: components/analysis/src/audio_analysis/phases/phase4_stems.py
  why: analyze() / _coerce_groups() / _analyze_user_stems(): where the new key is attached. Both return
       paths (grouped and per_stem) need it.
- file: components/analysis/src/audio_analysis/stems/types.py          # StemRole: kick, bass, drums, snare, hats, ...
- file: components/analysis/src/audio_analysis/stems/classify.py       # _pick_loudest_window: coarse-block window pattern to mirror
- file: components/analysis/src/audio_analysis/stems/analyzer.py       # _sum_group: how a role's files are summed; finite-number guards
- file: components/analysis/src/audio_analysis/stems/role_detector.py  # KEYWORD_PATTERNS: what lands in kick/snare/hats/bass
- file: components/analysis/src/audio_analysis/pipeline.py             # run_single_phase: phase 4 call site (line ~96)
- file: components/analysis/tests/stems/conftest.py                    # synth_stem_files: kick 60 Hz/120 BPM, bass 110 Hz, hats, vox, 4 s
- file: components/analysis/tests/integration/test_phase_snapshots.py  # the goldens and UPDATE_SNAPSHOTS
- file: components/analysis/tests/integration/test_performance.py      # stems phase-4 time budget; must stay green
- file: components/worker/app/verdict_lib/rule_engine.py
  why: @single, _problem, _phase, _stems_block, stem_clash/stem_balance (lines 1127-1220) = the pattern.
       modal_ambiguity (255) and missing_sidechain (284) are the neighbours this touches.
- file: components/worker/app/verdict_lib/genre_config.py              # G.ppath(genre, "dotted.path", default)
- file: components/worker/app/verdict_lib/config/genre-profiles.json   # add kick_bass block per profile
- file: components/worker/app/verdict_lib/config/rule-bindings.json    # add documentation bindings
- file: components/worker/app/verdict_lib/validator.py                 # lines 133-142: every Evidence.metric must resolve, value within 10%
- file: components/worker/app/tools/inspector/rule_introspect.py       # AST extractor: needs `x = _phase(a, "phase4")` + literal metric strings
- file: components/worker/app/tools/build_schema_contract.py           # regenerates schemas/final_json.contract.json
- file: components/worker/tests/verdict_pipeline/test_rules_stem_midi.py  # test pattern for stems-tier rules
- file: components/worker/app/solve_lib/router.py                      # route(): fixable False → no solver
- file: components/frontend-spectr-v2/src/features/results/StemsTab.tsx       # host; 443 lines
- file: components/frontend-spectr-v2/src/features/results/stems-model.ts      # narrowing-parser pattern over unknown jsonb
- file: components/frontend-spectr-v2/src/features/results/redesign-v3-tabs.css # `.rdx .st-*` rules (line ~1211)
- file: PRPs/stem-classification-research-2026-06-17.md
  why: Real exports contain a "Sidechain" trigger track and bus duplicates. See Gotchas.
- file: PRPs/archive/2026-07-27_stems-analysis-performance.md           # memory/time rules for the stems path
```

### Current tree (relevant parts)

```
components/analysis/src/audio_analysis/stems/{__init__,analyzer,classify,matcher,reference_comparator,role_detector,types}.py
components/analysis/src/audio_analysis/phases/phase4_stems.py
components/analysis/tests/stems/, tests/phases/test_phase4_with_stems.py, tests/integration/golden/phase4_with_stems.json
components/worker/app/verdict_lib/{rule_engine.py, genre_config.py, config/*.json}
components/worker/tests/verdict_pipeline/test_rules_stem_midi.py
components/frontend-spectr-v2/src/features/results/{StemsTab.tsx, stems-model.ts, redesign-v3-tabs.css}
schemas/{final_json.contract.json, contract_extras.json, samples/phase4_with_stems.data.json}
```

### Desired tree (new files)

```
components/analysis/src/audio_analysis/stems/kick_bass.py        # measure_kick_bass(groups, phase1) -> dict (Part A)
components/analysis/src/audio_analysis/stems/drum_review.py      # measure_drum_review(...) -> dict (Part B)
components/analysis/tests/stems/test_kick_bass.py
components/analysis/tests/stems/test_drum_review.py              # Part B
components/worker/app/verdict_lib/rules_kick_bass.py             # the @single rules
components/worker/tests/verdict_pipeline/test_rules_kick_bass.py
components/frontend-spectr-v2/src/features/results/KickBassCard.tsx
components/frontend-spectr-v2/src/features/results/kick-bass-model.ts
components/frontend-spectr-v2/src/features/results/__tests__/kick-bass-model.test.ts
components/frontend-spectr-v2/src/features/results/__tests__/KickBassCard.test.tsx
```

No BFF change, no EF migration, no new endpoint, no new storage key, no new queue or actor. Guests: no new
route to open or close; a guest's stems analysis gets the block like anyone's, at about 1 to 3 s of CPU.

### Gotchas

```python
# 1. NEVER NaN/Inf in the block. jsonb rejects them (see analyzer.py's lufs guard). Every number is
#    round()ed and passed through a finite check; anything non-finite becomes None.
# 2. Rule evidence must resolve. validator.py re-reads Evidence.metric from the analysis and compares the
#    value within 10%. Pass the stored number itself, and use LITERAL metric strings (no f-strings): the
#    schema lint's AST extractor only sees literals and `p4 = _phase(a, "phase4")` assignments.
# 3. The contract must learn the new paths BEFORE the lint passes: refresh
#    schemas/samples/phase4_with_stems.data.json from the regenerated golden (diff the two first: they are
#    near copies, not identical), run `python -m app.tools.build_schema_contract`, and add any path that is
#    None-only or an empty list in the sample to contract_extras.json `manual_leaves`. Do NOT add baseline
#    entries.
# 4. Test doubles of phase4_stems.analyze exist (test_pipeline.py, test_rerun.py, test_phase_done_cb.py,
#    test_deferred_structure.py). Pass the new `phase1_result=` kwarg ONLY when stem_paths is truthy, the
#    same way run_single_phase only passes partial_cb when someone listens.
# 5. On-disk stem names are UUIDs (`audio/stems/{versionId}/{stemId}{ext}`), not the export names. The
#    block stores each file's path stem as its id; the frontend maps id -> originalFilename through the
#    stem list it already loads (useStemProposals). Rule text never names a file.
# 6. A role can hold several files (stem_paths is {role: [paths]}, legacy {role: "path"}; use
#    phase4_stems._coerce_groups). Sum a role's files inside the window, as _sum_group does. Works the same
#    in grouped and per_stem mode: this module reads paths by role and ignores the mode.
# 7. Real exports are messy (stem-classification-research PRP): a "Sidechain" ghost-kick trigger track can
#    be classified kick or bass and is not in the audible mix. We cannot detect that here. Mitigation:
#    the card lists the files it measured from, so the producer sees a wrong one.
# 8. Stems are assumed to start at the same moment (a normal "export all tracks"). If kick and bass files
#    differ in length by more than 1 s, set `aligned: false` and leave the two bass numbers None with the
#    card line "The kick and bass stems are different lengths, so they can't be lined up."
# 9. Sample rates: measure at the kick file's rate; resample the bass window to it if they differ
#    (librosa.resample, as analyzer._load). Do not load whole files: read the chosen window with
#    sf.read(start=, frames=). The window search reads coarse blocks only (sf.blocks).
# 10. An off-beat bass is silent on the kick. A raw ratio then reads as 40+ dB of "ducking". If the bass
#     in the after-kick window is more than 24 dB under its mid-gap level, report bass_on_kick = False and
#     bass_duck_db = None.
# 11. The rule idempotency guard (degraded.py, keyed on source == "rule_engine") means rules run once per
#     analysis. Analyses made before this ships never get these findings, and a phase-4 re-run does not
#     re-fire rules. That is existing behaviour; do not change it here.
# 12. Results-page CSS: `.rdx *` resets margin/padding on CSS-module classes inside ReportView. Style the
#     card with `.rdx .kb-*` rules in redesign-v3-tabs.css, like `.rdx .st-*`. No module CSS file.
# 13. Use the worker venv (SPECTR_PYTHON = C:\Users\badmin\.venvs\spectr-worker) for pytest: the global
#     Python has numpy 2.x, which breaks librosa/numba.
# 14. Do not cite the new paths in specialist prompts (StemBalance.md etc.) in this PRP. An LLM handed
#     "kick is 42 cents off" will tell people to retune.
```

## Implementation Blueprint

### Data model: `phase4.stems.kick_bass` (fixed keys, no runtime-named keys)

```jsonc
{
  "status": "ok",                 // ok | no_kick_stem | no_hits | failed
  "drums_bus": false,             // a `drums` role was uploaded
  "window": { "start_s": 130.0, "duration_s": 90.0 },
  "files": { "kick": ["<stem id>"], "bass": ["<stem id>", "<stem id>"] },
  "aligned": true,
  "kick": {
    "hits": 206,
    "spacing_ms": 434.8,          // median gap between hits; null under 4 hits
    "rate_per_min": 138.0,
    "tempo_match": "same",        // same | double | half | none | null (no phase1 bpm)
    "tail_ms": 185.0,             // null = never fell 20 dB before the next hit
    "tail_share": 0.43,           // tail_ms / spacing_ms; null if either is null
    "pitch_hz": 49.1,             // null = unreadable
    "pitch_hits": 30,
    "pitch_spread_cents": 4.2,
    "note": "G1", "note_cents": 3.0
  },
  "key": { "root": "A", "fifth": "E", "confidence": 0.71, "usable": true },   // null without phase1
  "cents_vs_root": -197.0, "cents_vs_fifth": 303.0,
  "off_key_cents": 197.0,         // min(|root|, |fifth|); null unless key.usable and pitch readable
  "low_band_hz": [35.0, 120.0],
  "kick_vs_bass_low_db": 2.9,     // null without bass
  "bass_on_kick": true,
  "bass_duck_db": 6.8,            // positive = quieter after the kick; null if not measurable
  "bass_duck_hits": 198
}
```

On `no_kick_stem` / `no_hits` / `failed` only `status`, `drums_bus` and `files` are present.

### Tasks, in order

```yaml
Task 1 — measures (analysis):
CREATE components/analysis/src/audio_analysis/stems/kick_bass.py:
  - Module constants, each with a comment naming its source (TF = TranceFinisher, TG = TranceGen):
      WINDOW_S = 90.0 (TF)            FRAME_S = 0.005 (TG)         MIN_GAP_S = 0.1 (TG)
      ONSET_FLOOR = 0.25 (TG)         MAX_HITS = 32               DUCK_MAX_HITS = 64 (TG)
      TAIL_DROP = 0.1  # -20 dB (both) PITCH_BAND_HZ = (30.0, 150.0) (TF)   N_FFT_TAIL = 1 << 18 (both)
      PITCH_MAX_SPREAD_CENTS = 25.0 (new)   LOW_BAND_HZ = (35.0, 120.0) (TF)
      DUCK_WIN_S = 0.03 (TG)          DUCK_AFTER_S = 0.12 (TG)     DUCK_REF = (0.45, 0.70) (TF)
      BASS_ABSENT_DB = 24.0 (new)     MIN_HITS = 4 (TG)            TEMPO_TOL = 0.03 (new)
      KEY_MIN_CONF = 0.5, KEY_MIN_MARGIN = 0.05 (rule_engine.modal_ambiguity)
  - Port from TG drums.py, unchanged in method: envelope, sliding_rms, onsets, _band_power, decay_ms,
    kick_tail_pitch (band and hit selection changed as above), cents.
  - Public: measure_kick_bass(groups: dict[StemRole, list[Path]], phase1: dict | None) -> dict
  - Never raises: the caller wraps it too, but return {"status": "failed", ...} on any exception here.

Task 2 — window choice (in kick_bass.py):
  - Coarse scan: 1 s blocks, mean-square, mono, via sf.blocks for each kick file and each bass file; sum
    per role. A block is "busy" for a role when within 20 dB of that role's loudest block.
  - Score every 90 s start (1 s steps) = count of blocks busy for BOTH roles; ties -> higher kick energy.
    No bass role: score on kick alone. Track shorter than 90 s: use all of it.

Task 3 — wire into phase 4:
MODIFY components/analysis/src/audio_analysis/phases/phase4_stems.py:
  - analyze(..., phase1_result: dict | None = None); pass through to _analyze_user_stems.
  - After the stems dict is built with status "ok" (BOTH the per_stem return and the grouped return):
      stems["kick_bass"] = _kick_bass(groups, phase1_result)   # try/except -> {"status": "failed"}
  - Do not add the key when the stems block itself failed.
MODIFY components/analysis/src/audio_analysis/pipeline.py (run_single_phase, phase 4 branch):
  - if stem_paths: pass phase1_result=phase_data.get(1, {}); else call exactly as today (Gotcha 4).
MODIFY components/analysis/src/audio_analysis/schemas.py: ANALYSIS_SCHEMA_VERSION "2.3.0" + comment line.

Task 4 — analysis tests + golden:
CREATE components/analysis/tests/stems/test_kick_bass.py (generators copied from TG test_drum_review.py)
  - expected: 58 Hz sweep kick -> pitch within 10 cents, hits >= 8; ducked_bass(6.0) -> 6.0 +/- 1.0;
    equal-level 50 Hz kick/bass -> kick_vs_bass within 0.5 dB; key A + 55 Hz*2^(20/1200) -> +20 cents.
  - edge: off-beat bass -> bass_on_kick False, bass_duck_db None; phase1 bpm 69 with a 138/min kick ->
    tempo_match "double"; low key confidence -> key.usable False, off_key_cents None; drums role only ->
    no_kick_stem + drums_bus True; kick that never decays -> tail_ms None (not 0).
  - failure: unreadable kick file -> status "failed", no exception; silent kick -> "no_hits";
    every number in every result is finite or None (walk the dict).
EXTEND components/analysis/tests/phases/test_phase4_with_stems.py: kick_bass present with stems, absent
  without, present in stem_mode="per_stem".
RUN  $env:UPDATE_SNAPSHOTS=1; pytest components/analysis/tests/integration/test_phase_snapshots.py
  then `git diff components/analysis/tests/integration/golden/`: exactly one file, one added key.

Task 5 — contract:
  - Refresh schemas/samples/phase4_with_stems.data.json (Gotcha 3); `cd components/worker;
    python -m app.tools.build_schema_contract`; add manual_leaves for paths the 4 s synthetic fixture
    leaves None (likely kick.pitch_hz, off_key_cents, cents_vs_root, cents_vs_fifth).

Task 6 — thresholds config:
MODIFY components/worker/app/verdict_lib/config/genre-profiles.json: in classic_trance, modern_trance,
  techno add
    "kick_bass": { "tail_share_note_above": 0.6, "off_key_cents": 30, "kick_vs_bass_db_usual": [-6, 6],
                   "bass_duck_db_usual": [2, 12], "provenance": "interpolation",
                   "_note": "From two songs' experience in two sibling tools. Rules ship suspected." }
MODIFY rule-bindings.json: bindings S3_kick_tail_long, S4_kick_tail_off_key, S5_kick_bass_low_balance,
  S6_bass_duck_depth in the existing style, each "suspected": true.
  Check test_genre_config.py for assertions on profile key sets.

Task 7 — rules:
CREATE components/worker/app/verdict_lib/rules_kick_bass.py (pseudocode below); import it at the BOTTOM of
  rule_engine.py (`from app.verdict_lib import rules_kick_bass  # noqa: E402,F401`), after _stems_block.
CREATE components/worker/tests/verdict_pipeline/test_rules_kick_bass.py, mirroring test_rules_stem_midi.py:
  per rule: fires with the right fields + validate_verdict(v, a).ok; does not fire inside the usual range;
  returns None with stems absent, status != ok, kick_bass absent, or the one number None. Plus: every new
  rule has severity "minor", fixable False, suspected True, data_tier "stems"; solve_lib.router.route(v)
  is None; a different genre profile value changes the firing line (monkeypatch G.ppath).
RUN components/worker/tests/test_schema_contract_lints.py and tests/inspector.

Task 8 — frontend:
CREATE kick-bass-model.ts: parseKickBass(stemsRaw: unknown): KickBassView | null (narrowing, like
  stems-model.ts) and kickBassRows(view): { label, value, sentence, findingSlug? }[]: ALL wording lives
  here so it is unit-tested as strings. formatClock(seconds) for "2:10".
CREATE KickBassCard.tsx: props { stemsRaw, versionId, verdicts, onShowFinding }; file names via
  useStemProposals(versionId) matching `stem.id` to `files.kick/bass` ids; finding link by
  `v.problemId` containing `.<slug>.`.
MODIFY StemsTab.tsx: render <KickBassCard> as the first child of `.stems-stack` (and in the
  no-entries branch nothing changes). MODIFY redesign-v3-tabs.css: `.rdx .kb-*`.
CREATE tests: one per state in the table; the string "Check by ear" is present whenever a pitch is shown;
  absent block -> renders nothing; a malformed block (strings where numbers belong) -> renders nothing.

Task 9 — docs: CLAUDE.md "Stems integration" section gets a short paragraph; PRPs/analysis-data-contract.md
  gets the new block under phase 4.
```

### Pseudocode for the tricky parts

```python
# Task 1: bass ducking (hybrid)
def bass_duck(bass, sr, kick_ons, spacing_s):
    env = sliding_rms(bass, sr, DUCK_WIN_S)                 # one value per FRAME_S
    f = lambda s: int(s / FRAME_S)
    depths, absent = [], 0
    for on in evenly_spaced(kick_ons, DUCK_MAX_HITS):
        i = on // int(FRAME_S * sr)
        after = env[i : i + f(min(DUCK_AFTER_S, 0.4 * spacing_s))]
        ref = env[i + f(DUCK_REF[0] * spacing_s) : i + f(DUCK_REF[1] * spacing_s)]
        if not len(after) or not len(ref) or ref.mean() <= 1e-4:   # bass not playing between kicks
            continue
        d = 20 * log10(ref.mean() / max(after.min(), 1e-9))
        if d > BASS_ABSENT_DB: absent += 1; continue
        depths.append(d)
    if absent > len(depths):                 return {"bass_on_kick": False, "bass_duck_db": None}
    if len(depths) < MIN_HITS:               return {"bass_on_kick": True,  "bass_duck_db": None}
    return {"bass_on_kick": True, "bass_duck_db": round(median(depths), 1), "bass_duck_hits": len(depths)}

# Task 1: tempo match and key
def tempo_match(rate_per_min, bpm):
    if not bpm or bpm <= 0: return None
    for name, f in (("same", 1.0), ("double", 2.0), ("half", 0.5)):
        if abs(rate_per_min - bpm * f) <= TEMPO_TOL * bpm * f: return name
    return "none"

def key_block(phase1):
    ke = (phase1 or {}).get("key_estimate") or {}
    corrs = sorted(ke.get("profile_corrs") or [], reverse=True)
    if ke.get("key") not in KEY_NAMES or len(corrs) < 2: return None
    usable = (ke.get("confidence") or 0.0) >= KEY_MIN_CONF and (corrs[0] - corrs[1]) > KEY_MIN_MARGIN
    ...

# Task 7: one rule (the other three follow the same shape)
@single("bass_duck_depth", tier="S")
def bass_duck_depth(a):
    stems = _stems_block(a)                      # None unless phase4.stems.status == "ok"
    p4 = _phase(a, "phase4")                     # for the AST path extractor
    kb = (stems or {}).get("kick_bass") or {}
    depth = kb.get("bass_duck_db")
    if kb.get("status") != "ok" or depth is None:
        return None                              # never grade absent data
    genre = _phase(a, "phase2").get("genre")
    lo, hi = G.ppath(genre, "kick_bass.bass_duck_db_usual", [2.0, 12.0])
    if lo <= depth <= hi:
        return None
    return _problem(
        track_id=_track_id(a), slug="bass_duck_depth", severity="minor", category="low_end",
        kind="observation", data_tier="stems", fixable=False, suspected=True, confidence=0.6,
        headline=..., summary=...,               # wording table above; always ends with the listen line
        evidence=[Evidence(metric="phase4.stems.kick_bass.bass_duck_db", value=float(depth),
                           expected_range=(float(lo), float(hi)), label=f"{depth:.1f} dB",
                           stems=["kick", "bass"])],
        why_it_matters="How far the bass moves out of the kick's way shapes how clear the low end "
                       "sounds. This is a measurement to listen against, not a target to hit.",
    )
# Categories (must be in the Category literal): kick_tail_long -> "low_end";
# kick_tail_off_key -> "harmonic"; kick_bass_low_balance -> "low_end"; bass_duck_depth -> "low_end".
```

### Integration points

```yaml
PIPELINE:   phase 4 only; signature gains an optional kwarg. rerun_single_phase already passes phase_data.
RULES:      4 new @single (Part A). No composite, no suppression.
SOLVE/FIX RACK: fixable=False -> router.route() returns None -> fix stays None -> nothing reaches the Fix
            Rack or the Listen chain. Asserted in Task 7's tests.
DATABASE:   none. Uses the existing verdicts columns (kind, data_tier, fixable, suspected).
BFF:        none. final_json and VerdictDto pass through as they are.
FRONTEND:   one card in StemsTab; findings appear on the board by themselves.
STORAGE:    none.
```

## Part B (optional milestone): drum review

Same shape, separate block `phase4.stems.drum_review`, separate module `stems/drum_review.py`, built only
after Part A has been read on real songs. Everything is measured in Part A's window.

| Number | How (TranceGen constant) | Finding fires when | Card sentence |
|---|---|---|---|
| Kick click vs body | 1 to 3 kHz (`CLICK_BAND`) against 20 to 200 Hz (`BODY_BAND`) over each hit's first 30 ms, median | outside −30 to 0 dB (`CLICK_LOW_DB`, `CLICK_HIGH_DB`) | "In the first 30 ms the kick's click sits 34 dB under its body. A kick with little click can be hard to hear on small speakers; check on a phone." |
| Hats level | hats role RMS minus the louder of kick and bass RMS | above −6 dB (`HAT_HOT_DB`) | "The hats play 3 dB under the kick and bass. Hats usually sit at least 6 dB under them." |
| Hats brightness | share of energy above 10 kHz (`HAT_AIR_HZ`) | above 60% | "62% of the hats' energy is above 10 kHz, which is very bright. Listen at low volume for harshness." |
| Snare/clap body vs crack | per file in the `snare` role: 150 to 400 Hz against 2 to 6 kHz | beyond ±12 dB (`BODY_CRACK_DB`) | "One snare or clap layer has 14 dB more body than crack." |
| Doubled layer | per pair of files in the `snare` role: share of hits within 15 ms (`COINCIDE_S`) ≥ 0.8 (`DUP_ONSETS`) and spectral cosine 100 Hz to 12 kHz ≥ 0.6 (`DUP_COSINE`) | both true | "Two snare or clap layers hit together 94% of the time and sound alike (0.81). They may be one sound twice; solo each to hear what the second adds." |

Notes for Part B: SPECTR's `snare` role includes claps and rims, and `hats` includes crash and ride
(`role_detector.KEYWORD_PATTERNS`), so the wording says "snare or clap" and "hats and cymbals".
Per-file rows are a list (`snare_layers[]`, `duplicate_layers[]`) with scalar summaries beside them
(`snare_worst_body_vs_crack_db`, `duplicate_layer_count`, `duplicate_top_shared`, `duplicate_top_cosine`)
so rules can cite literal paths. `analysis.spectral_cosine` / `avg_spectrum` must be ported with it (read
`hum2trance/qa/analysis.py`). Cap pairs at 28 (8 files). Rules: `kick_click_balance` ("clarity"),
`hats_level_high`, `hats_very_bright`, `snare_body_crack_balance` ("frequency_balance"),
`duplicate_drum_layer` ("density"); same minor / observation / stems / not fixable / suspected settings.
Tests copy TranceGen's `test_a_duplicate_clap_layer_is_found_on_synthetic_stems`.

## Validation Loop

```powershell
# Level 1 — lint and types
ruff check components/analysis/src/ components/worker/
mypy components/worker/app/ --ignore-missing-imports
cd components/frontend-spectr-v2; npx tsc -b; npm run lint

# Level 2 — unit tests (worker venv, see Gotcha 13)
pytest -q components/analysis/tests/stems/test_kick_bass.py
pytest -q components/analysis/tests/phases/test_phase4_with_stems.py components/analysis/tests/integration/
pytest -q components/analysis/tests/test_pipeline.py components/analysis/tests/test_rerun.py
pytest -q components/worker/tests/verdict_pipeline/test_rules_kick_bass.py components/worker/tests/verdict_pipeline/test_rules_stem_midi.py
pytest -q components/worker/tests/test_schema_contract_lints.py components/worker/tests/inspector components/worker/tests/verdict_pipeline/test_genre_config.py
cd components/frontend-spectr-v2; npx vitest run src/features/results/__tests__/kick-bass-model.test.ts src/features/results/__tests__/KickBassCard.test.tsx src/features/results/__tests__/stems-model.test.ts

# Level 3 — dev loop, then the checkpoint
./scripts/test-changed.ps1
./scripts/test-changed.ps1 -Full

# Level 4 — real audio (read in place, outside the repo; nothing is written there)
python C:\claude-workspace\TranceFinisher\tools\stems_check.py "D:/OneDrive/Music/Projects/51_2_p" --bpm 138
python -c "from pathlib import Path; from audio_analysis.stems.kick_bass import measure_kick_bass; from audio_analysis.stems.types import StemRole as R; d=Path('D:/OneDrive/Music/Projects/51_2_p'); print(measure_kick_bass({R.KICK:[d/'51_2_p Kick.flac'], R.BASS:[d/'51_2_p Bass.flac']}, {'bpm':138.0}))"
```

Level 4 expectations (file names: check the folder; Live names stems "<set> <track>.flac"): tail length
within 25 ms of the tool's, pitch within 10 cents, kick vs bass within 1 dB when both use the same 90 s.
The ducking numbers will differ because the measure differs: write both down in the PR description. Then
upload the same stems through the app (`./scripts/start-spectr.ps1`, unified upload with stems) and read
the card. Songs to try: `51_2_p` (finished state) and the stems of `51_2_10` or `51_2_12`, where the log
recorded the kick 7.9 and 8.6 dB under the bass: `kick_bass_low_balance` should fire there and not on the
finished one.

## Final checklist

- [ ] Mix-only golden unchanged; with-stems golden changed by the added key only
- [ ] No NaN/Inf anywhere in the block (test walks the dict)
- [ ] Schema-contract lint green, baseline file untouched
- [ ] All four rules: minor, observation, stems, not fixable, suspected; None on absent data
- [ ] No rule text or card text tells the user to change something; each has a listen line
- [ ] Card hidden for old analyses and mix-only uploads
- [ ] `test_performance.py` stems budget still green
- [ ] CLAUDE.md and analysis-data-contract.md updated
- [ ] Level 4 done and the owner has read the card on his own song

## Owner decisions needed

1. **Does stems-measured ducking silence the mix-only guess?** `missing_sidechain` (audio-only, already
   `suspected`) can say "no sidechain pumping" on the same track where the stems measure 7 dB of ducking.
   ASSUMED: add one guard to `missing_sidechain`: return `None` when
   `phase4.stems.kick_bass.bass_duck_db` is a number ≥ 2. Measured beats guessed; mix-only uploads are
   unaffected. (This is the only change to an existing rule.)
2. **Fire lines.** ASSUMED: the reconciled table above (tail > 60% of the gap; 30 cents; ±6 dB; under 2
   or over 12 dB), identical for all three genre profiles until there is a measured set of stems.
3. **Part B.** ASSUMED: not built in the first pass; Part A ships, the owner reads it on two or three
   songs, then decides.
4. **Card position.** ASSUMED: top of the Stems tab. (Alternative: Track Info, beside the Structure card.)
5. **Severity word.** The engine has no "info" level; the lowest is `minor`. ASSUMED: `minor` +
   `observation` + the existing "Unverified" badge is calm enough. If not, a display-only "Note" label for
   `kind = observation` findings is a separate small change.

## Out of scope

- Any fix, solver, Fix Rack entry or Listen-chain move for these findings. No "suggested device" (TranceGen's
  `setup_suggestions` and device retune are deliberately not ported).
- Measuring the kick from a mixed `drums` bus or from the mix (no separation, no Demucs).
- TranceGen's project half (`review_project`: stray hits, unused pads): needs the .als, a different tier.
- TranceFinisher's per-stem table (level vs mix, 250 Hz to 5 kHz crowding, side vs middle): the Stems tab
  already shows per-stem level, bands and width.
- Reading the root from the bass stem (a better key source with stems; worth its own small PRP).
- Detecting ghost/sidechain trigger tracks or bus duplicates in the upload (stem-classification research).
- Changing specialist prompts, Triage routing, the coach's context, or the rule idempotency guard.
- Backfilling old analyses.

## Overlap with existing plans

- `PRPs/detection-engine-spec.md`, `PRPs/detection-prescription-inventory.md`: no kick-tail, kick-pitch or
  measured-ducking rule is specified; the inventory lists sidechain only as a kind of advice.
- `PRPs/identify-solve-architecture.md` names "kick/bass masking = EQ carve + sidechain" as the canonical
  multi-solver **fix**. This PRP is the opposite end: measurement only. If that solver is ever built it
  can read `phase4.stems.kick_bass` as evidence, but the "check by ear" stance stays.
- `PRPs/stem-classification-research-2026-06-17.md`: warns that real exports are messy and argues for
  derived stems. Nothing here depends on that decision; Gotcha 7 carries its warning.
- `PRPs/archive/2026-04-26_stems-ableton-integration.md`, `2026-06-16_stems-bulk-upload.md`,
  `2026-07-27_stems-analysis-performance.md`: define the stems block, roles and time/memory rules this
  builds on; none measures the kick.
- `PRPs/analysis-data-contract.md`: documents `phase4.stems`; Task 9 adds the new block there.
- Existing rules: `stem_clash` can already report kick × bass overlap in a band (a different measure,
  left alone); `missing_sidechain` see decision 1.

## Anti-patterns

- Don't word anything as an order ("retune", "lower", "add a sidechain"). Number, plain meaning, listen line.
- Don't compute a "kick and bass score". No grade, no percentage of goodness.
- Don't take the beat from `phase1.bpm` for the measurements.
- Don't report 0, a default, or a guess where a number couldn't be measured: `None`, and the card says why.
- Don't set `fixable=True` or add a ROUTE_TABLE entry to make the finding "more useful".
- Don't add baseline entries to silence the schema lint; regenerate the contract.
- Don't load whole stems into memory for this; read the window.
- Don't grow `rule_engine.py` or `StemsTab.tsx`; new module, new component.

---

**One-pass confidence: 7/10.** The measures are ported from working, tested code and the wiring follows
three existing patterns (stems block, `@single` stems rules, Stems tab parsers). Risk sits in the
hybrid ducking measure and the window choice, which are new and need the real-stems check, in the
contract/golden refresh order (Tasks 4 to 5), and in thresholds that only two songs back.
