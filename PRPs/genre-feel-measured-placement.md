name: "Genre feel — measured placement against real trance tracks"
description: |
  Measure six "feel" values on the plain mix (pump depth, four-on-the-floor, off-beat hats, stereo width,
  left/right correlation, energy contrast) and say, in plain words with the number, where the track sits
  among 196 measured trance tracks. No score, no target, no automatic change. Trance only until another
  genre has a measured profile; other genres see nothing. Port of
  C:\Users\badmin\projects\TranceGen\server\hum2trance\profile\ (extractors + place/band_of + profile builder).

Status: DRAFT, written 2026-12-02. Not approved for build.

---

## Goal

A producer uploads a trance mix (no stems, no .als). The report's Track Info tab gains a **Genre feel** card:

> **Pump** 3 dB — "Your pump is about 3 dB. Nine in ten trance tracks we measured pump harder (most sit
> between 6 and 10 dB)."

Six rows like that, each with the measured value, a five-zone strip showing where it falls, and one
sentence. The same facts reach the coach and the specialists, and the two furthest-out values (at most) appear
as information-only findings. Nothing is graded and nothing in the mix is changed.

## Why

- The report already says how loud, how wide and how bright the mix is. It says nothing about the things
  that make a genre feel like itself: how hard it pumps, how steady the kick is, how present the off-beat hats are.
- A measured profile of 196 trance tracks already sits in the repo
  (`data/reference_library/profiles/trance_profile.json`), but **the code that measures those features on a
  user's track was never brought into SPECTR**, so 21 of its 24 features are unused, and the three that are
  used are compared with stand-ins (see "What the research found").
- It honours the standing rules: additive, audio-file first, numbers shown and the producer decides, no new score.

## What the research found (read before building — several briefed facts needed correcting)

1. **Confirmed:** TranceGen's `profile/data/trance_profile.json` is byte-identical (`cmp`) to SPECTR's
   `data/reference_library/profiles/trance_profile.json` (196 tracks, 24 features, created 2026-02-19).
   Percentiles as briefed: pump depth p10/p50/p90 = 4.51 / 7.80 / 11.25 dB; four-on-the-floor strength
   p10/p50 = 0.448 / 0.787; phase correlation p10/p50 = 0.565 / 0.766; `acid_303_score` p10/p90 = 0.438 / 0.553.
2. **Confirmed:** SPECTR has none of the extractors. A grep of `components/analysis/src` and
   `components/worker/app` for `four_on_floor|offbeat_hihat|acid_303|pumping|supersaw|energy_progression`
   finds only a text note in `phase3_genre_specific.py` and the unrelated `missing_sidechain` rule.
3. **What reads the profile today:** only `genre_profile_loader.load_profile` → `phase6_gap._analyze_with_profile`,
   and only three features: `tempo` (from `phase1.bpm`), `phase_correlation` (from whole-track
   `phase1.stereo_correlation`) and `stereo_width` (from the stand-in `1 − |correlation|`). The profile's own
   `stereo_width` is a side/mid RMS ratio ÷ 1.5 and its `phase_correlation` is the mean of 2048-sample window
   correlations, so two of the three comparisons are not like for like.
4. **New finding — phase 6 never actually loads the profile.** `_PROFILES_DIR = Path("data/reference_library/profiles")`
   is relative to the working directory. The worker runs from `components/worker`, and the prod image
   (`components/worker/Dockerfile`) copies only `worker/app`, `worker/prompts`, `shared/`, `analysis/`. All 33
   phase-6 results under `data/output/analysis_results/` read `{"genre": "trance", "percentile": 50.0, "gaps": {}}`.
   This PRP does **not** fix phase 6 (fixing it would surface the mismatched comparisons in item 3); it is
   listed under Owner decisions. It does mean the new profile file must be **packaged inside `audio_analysis`**.
5. **The corpus is lossy audio.** `track_metadata[].filename` are 11-character ids ending `.m4a`. Top-end
   features are suspect, and this PRP ships a slim copy of the statistics **without** `track_metadata`.
6. **"Reference-profiles batch tooling" does not build this kind of profile.** `PRPs/archive/2026-06-26_reference-profiles-backend.md`
   aggregates a user's reference *set* (mean ± std of phase-1 metrics) in the BFF. The tool that builds a
   percentile profile from a folder is TranceGen's `build_profile_from_folder`, ported here as a CLI.
7. **Genre is mostly a tempo guess.** `phase2_genre.classify` returns `trance` at confidence 0.70 for any
   130–150 BPM track unless the user gave a hint or a correction (confidence 1.0). The card says so when it is a guess.
8. **The pump detector ignores the track's tempo.** `extract_all_trance_features` never passes `expected_bpm`,
   so peak spacing always assumes 138 BPM. The profile was built that way; the port must keep it to stay comparable.
9. **Measured runtimes** (one 558 s FLAC, dev box, worker venv, librosa already warm): pump 0.5 s; tempo 8 s;
   four-on-the-floor 15.3 s, of which `np.correlate(…, mode='full')` is 12.5 s; hats 10 s; stereo width 1.8 s;
   windowed correlation 6.4 s; energy curve 11.5 s. Dropped: acid (`librosa.pyin`, about half a minute per
   minute of audio per the source README) and detune detection (~7 s).

## What (user-visible behaviour)

### Features: ported, kept hidden, dropped

| Shown as | Profile feature | p10 / p25 / p50 / p75 / p90 | Why kept |
|---|---|---|---|
| **Pump** (dB) | `pumping_modulation_depth_db` | 4.51 / 5.96 / 7.80 / 9.58 / 11.25 | Wide spread, 0.5 s, has a unit producers know |
| **Four-on-the-floor** (0–1) | `four_on_floor_strength` | 0.448 / 0.635 / 0.787 / 0.843 / 0.868 | Kick-band (<150 Hz) onset autocorrelation at the beat; low values are informative |
| **Off-beat hats** (0–1) | `offbeat_hihat_strength` | 0.365 / 0.498 / 0.595 / 0.727 / 0.798 | A ratio (off-beat ÷ on-beat onsets above 5 kHz), so the lossy source matters less. Marked `rough` |
| **Stereo width** (0–1) | `stereo_width` | 0.127 / 0.177 / 0.233 / 0.283 / 0.355 | SPECTR's `phase1.stereo_width` is `std(L−R)` (level dependent): not equivalent |
| **Left/right match** (−1..1) | `phase_correlation` | 0.565 / 0.678 / 0.766 / 0.844 / 0.920 | Windowed mean; SPECTR's is whole-track (0.714 vs 0.672 on the test track) |
| **Energy contrast** (0–1) | `energy_range` | 0.686 / 0.734 / 0.788 / 0.836 / 0.872 | Gap between fullest and emptiest moments. Marked `rough` (25 % of it is spectral centroid) |

- **Measured, stored, not shown:** `pumping_regularity`. Its source doc says "< 0.1 = very consistent", yet the
  lowest of 196 professional tracks is 0.164 (p10 0.219, p90 0.352), so it does not mean what it claims.
  Free to compute (same function); kept under `extra` for a later look.
- **Dropped, with reasons:** `acid_*` (five features; 303 score spans 0.44–0.55 across the corpus, glide score
  median 0.83 — it fires on everything; slow) · `supersaw_score`, detune, voices (peak-counting on a time-averaged
  full-mix spectrum; a designed score) · `spectral_brightness` (top end from lossy audio) · `tempo`,
  `tempo_stability` (p10–p90 0.985–0.994, no spread), `tempo_score` (SPECTR measures tempo itself) ·
  `pumping_score`, `four_on_floor_score`, `offbeat_hihat_score` (p10 is 0.0), `energy_progression` (saturates:
  p90 0.96, max 1.0), `energy_std`, `avg_energy`, `pumping_modulation_depth_linear` (same fact as dB) ·
  **`trance_score`** (owner rule: no new scores). The scorer's weights survive only as the tie-break order for
  outliers: pump, energy contrast, four-on-the-floor, stereo width, left/right match, off-beat hats.

### The card (Track Info tab, after Streaming readiness, before Structure)

Header: **Genre feel** · meta "Measured on your mix · compared with 196 trance tracks".
Each row: label, value, a strip of five zones (below p10 · p10–p25 · usual · p75–p90 · above p90) with a
marker, and one sentence built as `{subject}{tail}`:

| Measure | Subject | "more" phrase | "less" phrase |
|---|---|---|---|
| Pump | `Your pump is about {v} dB` (0 decimals) | pump harder | pump less |
| Four-on-the-floor | `Your kick pattern reads {v} on our four-on-the-floor measure (0 to 1)` | have a steadier four-on-the-floor kick | have a looser kick pattern |
| Off-beat hats | `Your off-beat hats read {v} (0 to 1)` | have stronger off-beat hats | have quieter off-beat hats |
| Stereo width | `Your stereo width reads {v} (0 is mono, 1 is very wide)` | are wider | are narrower |
| Left/right match | `Your left and right channels match at {v} (1 is identical)` | are closer to mono | are more spread between left and right |
| Energy contrast | `Your energy contrast reads {v} (0 to 1)` | have a bigger gap between their fullest and emptiest moments | stay more even from start to end |

| Band | Tail |
|---|---|
| below p10 | `. Nine in ten trance tracks we measured {more} (most sit between {p25} and {p75}).` |
| p10–p25 | `, on the low side. Three in four trance tracks we measured {more}.` |
| usual (p25–p75) | `, in the usual range for trance ({p25} to {p75}).` |
| p75–p90 | `, on the high side. Three in four trance tracks we measured {less}.` |
| above p90 | `. Nine in ten trance tracks we measured {less} (most sit between {p25} and {p75}).` |

Footer, always: "These are observations, not targets. A track can sit outside the usual range on purpose."
Under the pump row, small: "This is how far the level dips between beats. It can't tell a sidechain from a
loud kick over a quiet bed." When any shown row is `rough`: "The reference tracks were measured from
compressed audio, so the hat and energy readings are rougher than the others."

### States

| State | What the user sees |
|---|---|
| Genre is not trance (house, techno, dnb, other) | **No card, no finding, no coach mention.** Nothing is measured. |
| Trance, user gave the genre (hint or correction; `phase2.confidence >= 1.0`) | Full card; up to two information-only findings. |
| Trance guessed from tempo (`confidence < 1.0`) | Full card plus the line "We guessed trance from the tempo. If that is wrong, change the genre at the top of the report." **No findings** (never grade on a guess). |
| Mono file | Card without Stereo width and Left/right match (absent data is not graded). |
| Time budget ran out, or one measurement failed | Rows that were measured, plus "Some measurements were skipped for this track." |
| Shorter than 30 s, longer than 15 min, undecodable, flag off, or analysis made before this shipped | No card. |
| Anonymous (not signed in) report | No card: `AnonReportProjection` does not carry it. It is there after sign-up. |
| Genre corrected later (existing genre chip) | To trance: measured during that re-run, card appears. Away from trance: cleared, card disappears. |

### Findings, coach, specialists

- **Findings:** at most two per analysis, the furthest outside p10–p90, only when the genre is user-stated.
  `severity="minor"`, `kind="observation"`, `fixable=False`, `suspected=False`. Headline e.g. "Light pump for
  trance (3 dB)"; summary is the row's sentence. Four-on-the-floor and Energy contrast only report on the low side.
- **Existing rule `missing_sidechain`:** a measured pump at or above the profile's p10 vetoes it (see Task 6).
- **Coach and specialists:** the block is attached to the analysis they already receive, under `genre_feel`,
  with its own `how_to_read` text. No prompt file changes, so no prompt-version churn.

### Success Criteria

- [ ] `measure_genre_feel` on a synthetic 138 BPM track pumped by 6 dB reads pump depth within 1 dB.
- [ ] Ported extractors reproduce the source values on three real tracks to 1e-6 (one-off parity script) and the
      frozen synthetic values stay fixed in CI.
- [ ] A 9-minute track finishes the step in ≤ 35 s on the dev box; the step stops at 45 s and keeps what it has.
- [ ] `run_pipeline` output and its golden snapshots are untouched (`pytest components/analysis/tests/integration`).
- [ ] Trance analysis → `analyses.genre_feel` holds `status: ok` with six measures; house/techno/dnb/other → `NULL`.
- [ ] A failure anywhere in the step never fails or delays-by-retry the analysis; the column stays `NULL`.
- [ ] `GET /api/jobs/{id}/results` returns `genreFeel`; the anon results endpoints do not.
- [ ] Card renders every state above; no card when `genreFeel` is null.
- [ ] Rule engine: ≤ 2 `feel_*` observations, none on a guessed genre; `missing_sidechain` vetoed by a measured pump ≥ p10.
- [ ] Coach bundle and specialist input contain `genre_feel` when present, and an evidence chip citing
      `genre_feel.measures.pump_depth_db.value` resolves.
- [ ] `./scripts/test-changed.ps1 -Full` green.
- [ ] **By ear and eye (owner):** see "Check against real audio".

## Owner decisions needed

1. **Where it runs.** ASSUMED: a step inside `analyze_audio_job`, after `run_pipeline` returns and before the
   analysis row is written; not a pipeline phase and not a separate actor. Cost: about 3 s per minute of audio
   (≈ 20 s on a 6-minute track), trance only. The alternative (separate actor, card fills in later) adds no
   wait but needs a pending state, a give-up hook, a second poll, and a forced rule-engine refresh that
   replaces finding ids after the user is already reading them; on the one-thread batch pool it would also
   queue behind the next analysis.
2. **Rollout.** ASSUMED: feature flag `genre_feel_enabled`, seeded `'false'`; the owner flips it after the
   ear check (`UPDATE feature_flags SET value='true' WHERE name='genre_feel_enabled'`, ≤ 60 s).
3. **Findings on the Findings tab.** ASSUMED: yes, at most two, minor, user-stated genre only. Say "card only" to drop Task 6b.
4. **Energy contrast.** ASSUMED: kept, marked rough. It is the slowest measure (11.5 s of the 558 s test) and
   the hardest to explain; dropping it brings the step to about 2 s per minute of audio.
5. **Pump regularity.** ASSUMED: stored, not shown.
6. **The word "sidechain".** ASSUMED: the card says "pump", never "sidechain pump", because the measurement
   cannot tell the two apart.
7. **Phase 6 never loads the genre profile** (finding 4). ASSUMED: left alone here; raise a separate small PRP
   that either retires the phase-6 genre gap or feeds it from `genre_feel` so width and correlation are like for like.
8. **Corpus provenance.** ASSUMED: acceptable to say "196 trance tracks we measured" while the corpus is
   compressed audio, with the on-card note above. A lossless corpus rebuilt with Task 3's CLI removes the caveat.

## All Needed Context

### Documentation & References

```yaml
# Source to port (outside this repo — copy and adapt, never import)
- file: C:\Users\badmin\projects\TranceGen\server\hum2trance\profile\extractors\pumping_detector.py
  why: extract_pumping_features (RMS frame 2048 / hop 512, expected_bpm=138.0, min peak distance = half a beat,
       depth = mean((peak − previous trough)/peak), dB = −20·log10(1 − depth + 1e-10), regularity = CV of
       inter-peak intervals) and _find_peaks. Port whole. Do NOT port compute_pumping_score.
- file: C:\Users\badmin\projects\TranceGen\server\hum2trance\profile\extractors\rhythm_analyzer.py
  why: detect_trance_tempo (prior (138, 140), ±10 BPM window, octave fold, 100–180 kept, else centre 139),
       detect_four_on_floor (4th-order Butterworth low-pass 150 Hz via filtfilt, onset autocorrelation at the
       beat lag ± beat//8, ×0.7 when the half-beat lag > 0.9 × strength), detect_offbeat_hihats (high-pass
       5000 Hz, off-beat ÷ on-beat onset mean, clipped 0–1). Port; drop tempo_score and the two *_score products.
- file: C:\Users\badmin\projects\TranceGen\server\hum2trance\profile\extractors\supersaw_analyzer.py
  why: ONLY _compute_stereo_width (mean of clip(side_rms/mid_rms, 0, 2) ÷ 1.5, clipped 0–1; mid=(L+R)/2,
       side=(L−R)/2) and _compute_phase_correlation (mean of np.corrcoef over 2048/512 frames, NaN frames
       skipped). Leave _detect_detuning and compute_supersaw_score behind.
- file: C:\Users\badmin\projects\TranceGen\server\hum2trance\profile\extractors\energy_curves.py
  why: extract_energy_curves (4 s moving average; RMS 0.40, centroid 0.25, onset 0.20, bass ratio <250 Hz 0.15,
       each min–max normalised) → energy_range = max − min. Leave detect_drops, detect_buildup_sections and
       compute_energy_progression_score behind.
- file: C:\Users\badmin\projects\TranceGen\server\hum2trance\profile\__init__.py
  why: band_of (value < p10 → below; < p25; <= p75 usual; <= p90; else above — p10 and p90 themselves are
       inside), _distance (distance outside p10–p90 in units of that span), build_profile /
       build_profile_from_folder (np.percentile [10,25,50,75,90] + mean/std/min/max).
- file: C:\Users\badmin\projects\TranceGen\server\tests\test_profile.py
  why: pumped_track() synthetic fixture and the "within one dB" test; the band and outlier tests. Port these.
- file: C:\Users\badmin\projects\TranceGen\server\hum2trance\profile\extractors\README.md
  why: Provenance (AbletonAIAnalysis commit e26c3a2; profile from this repo's commit 05e24f1).

# SPECTR patterns to mirror
- file: components/analysis/src/audio_analysis/arrange/            # package beside the pipeline, not a phase
  why: Layout precedent: pure DSP modules, own tests under components/analysis/tests/arrange/, synth.py fixtures.
- file: components/analysis/src/audio_analysis/arrange/audio_io.py
  why: load_44k(path) → (channels, samples) float32 at 44.1 kHz; raises ValueError when undecodable. Use it.
- file: components/worker/app/tasks_dramatiq.py
  why: analyze_audio_job. Insert the step right after `_render_and_store_images` (line ~482, inside the try,
       before `finally: object_store.cleanup_all(fetched)` deletes the fetched source). Phase C insert at ~545.
- file: components/worker/app/rerun_phase_actor.py
  why: Genre-correction cascade (lines ~181–200) and the existing `run_rule_engine_for_analysis(aid, force=True)`
       at ~264. Re-measure or clear genre_feel inside Phase B, before the fetched file is cleaned up (~228).
- file: components/worker/app/verdict_lib/degraded.py
  why: run_rule_engine_for_analysis — after `flatten(...)` (line ~131) attach the column.
- file: components/worker/app/verdict_lib/rule_engine.py
  why: @single registry, _problem(), missing_sidechain (287–315), untreated_low_end (318–345), RULE_ENGINE_VERSION.
- file: components/worker/app/coach_actor.py (≈554) and components/worker/app/verdict_actor.py (≈237)
  why: The two other `flatten(...)` call sites that get the attach.
- file: components/worker/app/feature_flags.py
  why: get_flags() — 60 s cache, fail-open (empty dict when the DB is down, as in worker tests).
- file: schemas/contract_extras.json + components/worker/tests/test_schema_contract_lints.py
  why: Rule evidence paths are linted against the final_json contract; genre_feel paths go in the extras file.
- file: components/bff/src/Spectr.Data/Entities/Analysis.cs, components/shared/aimusic_shared/models.py (class Analysis ≈263)
  why: EF entity is canonical; the SQLAlchemy mirror must match.
- file: components/bff/src/Spectr.Bff/Endpoints/JobEndpoints.cs (GetResults ≈370–425), DTOs/JobDtos.cs (JobResultsDto)
  why: Where genreFeel is added to the authenticated results.
- file: components/bff/src/Spectr.Bff/Services/DemoSnapshot.cs, Services/DemoSeeder.cs (≈205), Endpoints/AdminEndpoints.DemoSnapshot.cs (≈504)
  why: The demo snapshot copies analysis columns explicitly; a new column is lost unless added to all three.
- file: components/frontend-spectr-v2/src/features/results/StructureCard.tsx + structure-card-helpers.ts
  why: Card pattern: pure helpers decide state, the component only renders; global `.card`/`.card-hd` classes.
- file: components/frontend-spectr-v2/src/features/results/TrackInfoTab.tsx (≈96–106) and ReportView.tsx (≈104–131, ≈675)
  why: Mount point and where results props are picked. TrackInfoTab is 806 lines: add one prop and one line only.
```

### Overlap with existing PRPs

- `PRPs/archive/2026-06-26_reference-profiles-backend.md` — user reference *sets* (mean ± std of phase-1
  metrics) into phase 6. Different data, different surface; untouched. Its "one profile shape" rule is respected:
  the packaged file keeps the `feature_statistics` shape.
- `PRPs/surface-latent-analysis-datapoints.md` — lifts values the pipeline already computes (incl. a phase-6
  `gap_vector`). Nothing there measures pump, kick pattern or hats. No overlap.
- `PRPs/detection-engine-spec.md` — asks for "profile-relative coaching … surfaced as intent-aware observations,
  never as rules to conform to". This PRP is one concrete slice of that layer and follows its wording stance.
- `PRPs/detection-prescription-inventory.md` / `PRPs/identify-solve-architecture.md` — name `phase6.gaps` as an
  untapped signal. Finding 4 above shows those gaps are empty in practice; relevant to anyone building on them.
- `PRPs/analysis-data-contract.md` — documents `JobResultsDto`; add the `genreFeel` field there (Task 9).

### Current tree (relevant parts)

```
components/analysis/src/audio_analysis/{arrange/, phases/, genre_profile_loader.py, pipeline.py}
components/worker/app/{tasks_dramatiq.py, rerun_phase_actor.py, coach_actor.py, verdict_actor.py, feature_flags.py}
components/worker/app/verdict_lib/{rule_engine.py, degraded.py, config/}
components/bff/src/Spectr.Data/Entities/Analysis.cs
components/frontend-spectr-v2/src/features/results/{TrackInfoTab.tsx, StructureCard.tsx, ReportView.tsx}
data/reference_library/profiles/trance_profile.json        # stays as it is
```

### Desired tree (new files)

```
components/analysis/src/audio_analysis/genre_feel/
  __init__.py            # exports measure_genre_feel, place, load_profile, has_profile, GENRE_FEEL_VERSION
  pump.py                # ported pumping detector
  rhythm.py              # ported tempo / four-on-the-floor / off-beat hats (shared onset + beat frames)
  stereo.py              # ported width + windowed correlation (chunked)
  energy.py              # ported energy curve → energy_range
  profile.py             # packaged profile loading, band_of, distance, wording, place()
  measure.py             # orchestration, time budget, mono/short/long guards
  build_profile.py       # CLI: python -m audio_analysis.genre_feel.build_profile <folder> --genre <g> --out <file>
  data/trance_feel_profile.json   # slim: six shown features + pumping_regularity, params, provenance; no track list
components/analysis/tests/genre_feel/{__init__.py, synth.py, test_pump.py, test_rhythm.py, test_stereo.py,
                                      test_energy.py, test_profile.py, test_measure.py, test_build_profile.py}
components/worker/app/genre_feel.py                 # measure_for_job(), attach(); never raises
components/worker/tests/test_genre_feel_step.py
components/worker/tests/verdict_pipeline/test_rules_genre_feel.py
components/bff/src/Spectr.Data/Migrations/<ts>_AddAnalysisGenreFeel.cs
components/bff/tests/Spectr.Bff.Tests/GenreFeelResultsTests.cs
components/frontend-spectr-v2/src/features/results/{GenreFeelCard.tsx, GenreFeelCard.module.css,
                                                    genre-feel.ts, genre-feel.test.ts, GenreFeelCard.test.tsx}
```

### Known Gotchas

```python
# COMPARABILITY IS THE WHOLE FEATURE. A value is only placeable if it is measured exactly as the corpus was.
#  - Feed 44.1 kHz audio (load_44k). Frame sizes are fixed (2048/512), so a 48 kHz read shifts every number.
#  - Keep expected_bpm=138.0 in the pump detector even though the track's tempo is known (finding 8).
#  - Keep the tempo prior (138, 140) and the octave-fold rules for trance. They live in the profile's "params".
#  - Do not "improve" a formula. Any numeric change needs a rebuilt profile.
# Three changes ARE allowed, because they were checked to give identical numbers on real audio:
#  1. four-on-the-floor: replace np.correlate(onset, onset, 'full') (12.5 s, O(n²)) with direct dot products at
#     the needed lags only (0, beat±tol, beat//2): strength[L] = dot(x[:n-L], x[L:]) / (dot(x, x) + 1e-10).
#     Measured max abs difference vs the original: 0.0. Keep the per-8-bar section correlations as they are.
#  2. hats: reuse the beat frames from detect_trance_tempo's second beat_track call (same inputs, same output)
#     and skip the hihat-band spectral centroid (its result, hihat_brightness, is not used).
#  3. windowed correlation: vectorise per chunk of frames. Unchunked framing of a 9-minute track allocates
#     about 1.5 GB (frames × 2048 × float64 × 2); process ≤ 4096 frames at a time. Difference measured: 0.0.
# librosa's first call in a cold process costs 16–20 s (numba). The worker is warm after run_pipeline; tests are not.
# numpy<2.0 is pinned in components/analysis/pyproject.toml. scipy.signal.filtfilt returns float64: a mono copy
#   of a 9-minute track is ~200 MB per filtered band. Delete each band signal when its measure is done.

# WHERE THE DATA LIVES
# analyses.final_json is REBUILT from scratch by finalize_result() on every structure job and phase re-run
#   (structure_actor.py:213, rerun_phase_actor.py:235 assign the whole document). A key added to final_json
#   would vanish minutes later. That is why genre_feel is its own column.
# The packaged profile is read with Path(__file__).parent / "data" — never a CWD-relative path (finding 4).
#   hatch builds the wheel from packages = ["src/audio_analysis"]; confirm the .json lands in the wheel
#   (unzip -l) and in the worker image, because nothing else in audio_analysis ships a data file today.
# SQLAlchemy JSONB: assign a new dict to row.genre_feel (reassign, never mutate in place).
# Worker test stubs omit new columns: read with getattr(analysis, "genre_feel", None).
# EF: Analysis.GenreFeel is `string?` with TypeName="jsonb" (same as FinalJson). Parse defensively in the
#   endpoint (corrupt JSON → omit, never 500), as GetResults already does for AlsProjectJson.
# DemoSnapshotAnalysis is a positional record: add `JsonElement? GenreFeel = null` LAST so old snapshots load.

# RULES
# The rule engine runs once at Phase C2. The column must be written in Phase C, before C2. A later write
#   would need run_rule_engine_for_analysis(force=True), which deletes and re-creates finding ids.
# Structure detection is off in prod, so phase1.structure.beats is empty and missing_sidechain cannot fire
#   there today. The measured pump may only VETO it. Never let the swap make it fire in new cases: "below
#   p10" is true of one professional track in ten.
# schema-contract lint (test_schema_contract_lints.py) walks every @single's source for metric paths. New
#   paths must be declared in schemas/contract_extras.json, then `python -m app.tools.build_schema_contract`.
# Bump RULE_ENGINE_VERSION; grep the worker tests for the old string before changing it.
# TimeLimitExceeded is a BaseException. The step catches Exception only, so the 60-minute actor limit still works.
```

## Implementation Blueprint

### Data models

```python
# analyses.genre_feel  jsonb NULL   (NULL = not measured: other genre, flag off, old row, skipped, failed)
{
  "version": 1,                       # GENRE_FEEL_VERSION
  "status": "ok" | "partial",         # partial = at least one measure, not all
  "genre": "trance",
  "genre_confirmed": true,            # phase2.confidence >= 1.0
  "profile": {"name": "trance_feel_profile", "tracks": 196, "built": "2026-02-19", "source_quality": "lossy"},
  "seconds": 372.1, "tempo_bpm": 139.7, "took_s": 18.4,
  "measures": {                       # dict (not list) so evidence paths resolve by key
    "pump_depth_db": {
      "label": "Pump", "unit": "dB", "value": 3.1,
      "p10": 4.51, "p25": 5.96, "p50": 7.80, "p75": 9.58, "p90": 11.25,
      "band": "below_p10",            # below_p10 | p10_p25 | usual | p75_p90 | above_p90
      "outlier": true,                # band is below_p10 or above_p90
      "finding": true,                # one of the (max 2) ranked outliers, right side, confirmed genre
      "rough": false,
      "text": "Your pump is about 3 dB. Nine in ten trance tracks we measured pump harder (most sit between 6 and 10 dB)."
    }
    # four_on_floor, offbeat_hats, stereo_width, phase_correlation, energy_contrast
  },
  "extra": {"pump_regularity": 0.279},
  "how_to_read": "Measured on the user's mix and placed among 196 measured trance tracks. Observations, "
                 "not targets: describe where a value sits and what it means; never tell the user to hit "
                 "the median. The pump value is the level dip between beats and may be a sidechain or just "
                 "a loud kick. If genre_confirmed is false the genre was guessed from tempo; say so."
}
```

```json
// audio_analysis/genre_feel/data/trance_feel_profile.json
{ "name": "trance_feel_profile", "genre": "trance", "version": "1.0", "track_count": 196,
  "created_date": "2026-02-19", "source_quality": "lossy",
  "source": "feature_statistics copied from data/reference_library/profiles/trance_profile.json (commit 05e24f1)",
  "params": {"tempo_prior": [138.0, 140.0], "pump_expected_bpm": 138.0, "sr": 44100},
  "feature_statistics": { "pumping_modulation_depth_db": {"mean":…, "std":…, "min":…, "max":…,
                          "p10":…, "p25":…, "p50":…, "p75":…, "p90":…}, … 7 features … } }
```

```csharp
// Analysis.cs
[Column("genre_feel", TypeName = "jsonb")] public string? GenreFeel { get; set; }
// JobDtos.cs — append to JobResultsDto
JsonElement? GenreFeel = null
```

```ts
// genre-feel.ts
export type FeelBand = 'below_p10' | 'p10_p25' | 'usual' | 'p75_p90' | 'above_p90';
export interface FeelMeasure { label: string; unit: string; value: number; p10: number; p25: number;
  p50: number; p75: number; p90: number; band: FeelBand; outlier: boolean; finding: boolean; rough: boolean; text: string; }
export interface GenreFeel { version: number; status: 'ok' | 'partial'; genre: string; genre_confirmed: boolean;
  profile: { name: string; tracks: number; built: string; source_quality: string };
  measures: Record<string, FeelMeasure>; }
```

### Tasks, in order

```yaml
Task 1 — Port the extractors (analysis package):
  CREATE audio_analysis/genre_feel/{pump,rhythm,stereo,energy}.py from the four source files.
    - Functions take arrays (mono or (2, n)) and sr; no file loading, no path branch.
    - rhythm.py exposes rhythm(mono, sr, tempo_prior) -> {tempo, four_on_floor_strength, offbeat_hihat_strength}
      computing the full-band onset envelope once and the tempo-primed beat frames once.
    - Parametrise tempo_prior and pump expected_bpm; defaults equal the source constants.
    - Apply ONLY the three numeric-identical changes listed in Gotchas.
  WRITE a throwaway parity script (scratch, not committed) that loads the TranceGen extractors by path and
    asserts abs(port − source) < 1e-6 for all seven features on three real tracks
    (start with data/audio/upload/5e0f112a-5661-43e7-bba8-44c7798d779c/source.flac). Paste its output in the PR.
  CREATE tests/genre_feel/synth.py (pumped_track from the source tests; a 138 BPM click + off-beat noise-burst
    track; stereo helpers) and the four test files. Freeze the port's values on the synthetic tracks as constants.

Task 2 — Profile and placement:
  CREATE data/trance_feel_profile.json by script from the repo's trance_profile.json (7 features, no track list).
  CREATE profile.py: has_profile(genre), load_profile(genre) (lru_cache, Path(__file__).parent/"data"),
    band_of, distance, sentence(), place(features, profile, genre_confirmed) -> measures dict.
  Tests: band edges (p10 and p90 are inside), wording for all five bands on one measure, ranking and the
    two-finding cap, low-side-only measures, non-finite and missing values skipped.

Task 3 — Orchestration and the profile builder:
  CREATE measure.py: measure_genre_feel(path, genre, genre_confirmed, budget_s=45.0) -> dict | None.
  CREATE build_profile.py (port of build_profile / build_profile_from_folder + argparse; refuses < 30 tracks;
    warns when a file is lossy; writes the same JSON shape with "params").
  Tests: mono input, 10 s input (None), unknown genre (None), an extractor raising (partial), budget exhausted
    (partial), builder round trip on five synthetic files with the minimum lowered by argument.

Task 4 — Schema: EF column, flag seed, shared mirror:
  MODIFY Analysis.cs (+GenreFeel); `dotnet ef migrations add AddAnalysisGenreFeel --project src/Spectr.Data
    --startup-project src/Spectr.Bff`; append to Up():
    INSERT INTO feature_flags (name, value) VALUES ('genre_feel_enabled','false') ON CONFLICT DO NOTHING;
    (copy the exact column list from the most recent flag-seeding migration).
  MODIFY aimusic_shared/models.py class Analysis: genre_feel: Mapped[Any | None] = mapped_column("genre_feel", JSONB, nullable=True)

Task 5 — Worker step:
  CREATE app/genre_feel.py: enabled(), measure_for_job(file_abs, result_dict) -> dict | None, attach(flattened, value).
  MODIFY tasks_dramatiq.py: call measure_for_job after _render_and_store_images; pass genre_feel=… in the
    Analysis(...) insert. Keep the edit to ~6 lines (the file is 895 lines).
  MODIFY rerun_phase_actor.py: when `cascade`, compute measure_for_job(file_abs, merged) inside Phase B and
    assign row.genre_feel (None clears) in the same write tx as final_json, before the existing force refresh.
  MODIFY degraded.py, coach_actor.py, verdict_actor.py: attach(flattened, getattr(analysis, "genre_feel", None)).
  Tests (test_genre_feel_step.py): flag off → None; house → None, extractor never called; ok → dict passed to
    the insert; measure raising → None and the job still completes; cascade to trance sets it, away clears it;
    coach bundle carries it; an evidence path into it resolves.

Task 6 — Rule engine:
  a. missing_sidechain: after its existing guards, veto on a measured pump >= p10; when it still fires and a
     pump value exists, add it as a second Evidence. No other behaviour change.
  b. Register six `feel_<key>` singles from one factory (categories: pump → dynamics; four_on_floor, offbeat_hats
     → overall; stereo_width → stereo_field; phase_correlation → stereo_phase; energy_contrast → section_contrast).
     Each fires only when measures[key]["finding"] is true.
  c. schemas/contract_extras.json: add "genre_feel.measures" to dynamic_prefixes and "genre_feel" to
     bare_top_level_allowed if the lint asks for it; regenerate the contract; bump RULE_ENGINE_VERSION.
  Tests: veto; no veto when genre_feel is absent (byte-identical verdict to today); two findings max; none
    when genre_confirmed is false; validator accepts the evidence path.

Task 7 — BFF:
  MODIFY JobEndpoints.GetResults: select a.GenreFeel, parse defensively, pass to JobResultsDto.
  MODIFY DemoSnapshot.cs / DemoSeeder.cs / AdminEndpoints.DemoSnapshot.cs: carry GenreFeel (optional).
  MODIFY AccountEndpoints data export (≈176): add genreFeel beside finalJson.
  No new endpoint, so nothing for GuestGuard and GuestGuardInventoryTests stays unchanged.
  Tests (GenreFeelResultsTests.cs): results return it; null when absent; corrupt JSON omitted; anon results
    endpoints never include it. Extend DemoSeederTests for a snapshot with and without the field.

Task 8 — Frontend:
  MODIFY api/types.ts: JobResultsDto += genreFeel?: GenreFeel | null.
  CREATE genre-feel.ts (ordered keys, visibleMeasures, markerPercent, showGuessLine, showRoughNote),
    GenreFeelCard.tsx (+ module.css), tests.
  MODIFY ReportView.tsx to pass results.genreFeel to TrackInfoTab; TrackInfoTab.tsx: one prop, one mount line
    between <StreamingReadiness/> and <StructureCard/>.

Task 9 — Docs:
  CLAUDE.md (analysis + worker sections: the package, the column, the flag), docs/runbook.md ("Turning genre
  feel on" + "Building a profile for another genre"), PRPs/analysis-data-contract.md (genreFeel),
  components/worker/app/verdict_lib/config/genre-ref-values.md (one paragraph: which numbers are now measured).
  Move this PRP to PRPs/archive/ on completion.
```

### Pseudocode for the tricky parts

```python
# measure.py
ORDER = ("pump", "stereo_width", "rhythm", "phase_correlation", "energy")   # cheap first; budget cuts the tail
MIN_S, MAX_S = 30.0, 900.0

def measure_genre_feel(path, genre, genre_confirmed, budget_s=45.0):
    if not has_profile(genre): return None                      # house/techno/dnb/other: nothing, not a guess
    prof = load_profile(genre)
    y = load_44k(str(path))                                     # ValueError → caller treats as None
    seconds = y.shape[1] / 44100
    if not (MIN_S <= seconds <= MAX_S): return None
    stereo = y.shape[0] >= 2 and not np.allclose(y[0], y[1])    # dual-mono counts as mono: no width rows
    mono = y.mean(axis=0) if y.shape[0] > 1 else y[0]
    feats, t0 = {}, time.monotonic()
    for step in ORDER:
        if time.monotonic() - t0 > budget_s: break              # numpy can't be interrupted: check between steps
        if step in ("stereo_width", "phase_correlation") and not stereo: continue
        try: feats.update(RUN[step](mono, y, prof["params"]))   # each returns {profile_feature: float}
        except Exception: log.warning("genre feel: %s failed", step, exc_info=True)
    measures = place(feats, prof, genre_confirmed)
    if not measures: return None
    return {"version": 1, "status": "ok" if len(measures) == expected(stereo) else "partial", ...}

# profile.py
def rank_findings(measures, genre_confirmed):
    if not genre_confirmed: return []
    out = [k for k, m in measures.items() if m["outlier"] and side_allowed(k, m["band"])]
    out.sort(key=lambda k: (-distance(measures[k]), WEIGHT_ORDER.index(k)))   # scorer weights: tie-break only
    return out[:2]

# worker app/genre_feel.py
def measure_for_job(file_abs, result_dict):
    try:
        if get_flags().get("genre_feel_enabled", "false").lower() != "true" or not file_abs: return None
        p2 = flatten(result_dict).get("phase2") or {}
        genre, conf = p2.get("genre"), float(p2.get("confidence") or 0.0)
        if not genre: return None
        return measure_genre_feel(file_abs, genre, genre_confirmed=conf >= 1.0)
    except Exception:                                            # never fail a finished analysis over this
        logger.warning("genre feel step failed", exc_info=True); return None

def attach(flattened, value):
    if isinstance(value, dict) and value.get("status") in ("ok", "partial"): flattened["genre_feel"] = value

# rule_engine.py — the veto
pump = ((a.get("genre_feel") or {}).get("measures") or {}).get("pump_depth_db")
if isinstance(pump, dict) and isinstance(pump.get("value"), (int, float)) and pump["value"] >= pump["p10"]:
    return None   # a measured beat-rate level dip exists; the 0.4 s loudness stand-in cannot overrule it
```

```ts
// genre-feel.ts — marker position: five equal zones, linear inside each, clamped at the ends
const ZONES: [keyof FeelMeasure, keyof FeelMeasure][] = [['p10','p10'],['p10','p25'],['p25','p75'],['p75','p90'],['p90','p90']];
// below_p10 → 10 % (centre of zone 0); above_p90 → 90 %; otherwise 20·zone + 20·(value − lo)/(hi − lo)
```

### Which `suspected` rules the measured percentiles can replace (concrete answer)

| Rule (`suspected=True`) | Placeholder today | Can this profile replace it? |
|---|---|---|
| `missing_sidechain` | momentary-LUFS σ ≤ 1.5 LU and `low_energy` ≥ 0.2 | **Partly, in this PRP:** pump ≥ p10 (4.51 dB) vetoes it. The `low_energy` gate stays a placeholder, so it stays `suspected`. |
| `untreated_low_end` (composite) | fires only with `missing_sidechain` | Inherits the veto. |
| `over_widened` | ceilings 0.45 / 0.40 / 0.25 on `phase1.stereo_width` = `std(L−R)` (rises with level) | **Candidate, not in this PRP.** `genre_feel.stereo_width` > p90 (0.355) is a measured line, but one professional track in ten crosses it; needs a decision on the line (p90, or the corpus maximum 0.475). |
| `bpm_genre_match` | `genre-profiles.json` bpm 136–142 (modern trance) | **No.** The profile's tempo (min 100.4, max 170.5, p10–p90 121–146) includes beat-tracker misreads. |
| `over_compression`, `unstable_loudness`, `weak_transients`, `thin_low_end`, `mud_buildup`, `harsh_upper_mid`, `dull_no_air`, `sub_rumble`, `no_tonal_center` | LRA, crest, band, onset placeholders | **No.** The profile holds no LUFS, LRA, crest, band or transient features. These need a corpus measured with SPECTR's own phase 1; `build_profile.py` is the shape of that tool, but it is a separate PRP. |
| `project_clutter` | .als heuristic | No (not an audio feature). |

### Integration Points

```yaml
DATABASE:
  - migration AddAnalysisGenreFeel: analyses.genre_feel jsonb NULL; feature_flags row genre_feel_enabled='false'
  - no index, no new table, no stored files (nothing to add to version/song/account deletion: the column
    goes with its row; the account data export gains the field)
WORKER:
  - step inside analyze_audio_job (queues unchanged, no new actor, tests/test_actor_queues.py untouched)
  - cost: CPU only, ~3 s per minute of audio, trance only; no LLM spend; runs for guests and anon uploads too
BFF:
  - GET /api/jobs/{jobId}/results += genreFeel. No new route. Guests read their own results as today.
FRONTEND:
  - Track Info tab card; no new route, no new query (it rides the existing results query)
CONFIG:
  - feature flag genre_feel_enabled (worker read, 60 s cache). No env var.
```

## Validation Loop

### Level 1 — per change (dev loop)

```powershell
./scripts/test-changed.ps1                      # after each task
./scripts/test-changed.ps1 -Only worker,frontend
ruff check components/analysis/src/audio_analysis/genre_feel components/worker/app/genre_feel.py
mypy components/worker/app/ --ignore-missing-imports
```

### Level 2 — unit tests (expected use · edge · failure for each new unit)

```bash
pytest -q components/analysis/tests/genre_feel/
#  pump:    6 dB synthetic pump reads within 1 dB · constant tone reads ~0 with 0 cycles · 3-sample input returns zeros
#  rhythm:  click track at 138 → strength > 0.6 · half-time click folds to 138 · white noise → strength < 0.3
#  stereo:  L=R → width 0, correlation 1 · L=−R → correlation −1 · silent frames (NaN) skipped, not counted
#  energy:  loud/quiet halves → range > 0.6 · flat noise → low range · shorter than the 4 s window does not raise
#  profile: a value exactly at p10 lands in p10_p25 (not an outlier), just under it in below_p10 · two-finding cap · NaN skipped
#  measure: stereo trance → 6 measures "ok" · mono → 4 measures "ok" · "house" → None · 10 s → None · budget 0 → None
#  build:   5 files → profile with p10..p90 for every feature · folder with no audio → clear error · 3 files → refused
pytest -q components/analysis/tests/integration/           # goldens unchanged
pytest -q components/worker/tests/test_genre_feel_step.py components/worker/tests/verdict_pipeline/test_rules_genre_feel.py
pytest -q components/worker/tests/test_schema_contract_lints.py components/worker/tests/test_coach_context.py
pytest -q components/shared/tests/
cd components/bff && dotnet build && dotnet test --filter "FullyQualifiedName~GenreFeelResultsTests|FullyQualifiedName~DemoSeederTests"
cd components/frontend-spectr-v2 && npx tsc -b && npx vitest run src/features/results/genre-feel.test.ts src/features/results/GenreFeelCard.test.tsx && npm run lint
```

### Level 3 — live pass

```powershell
./scripts/start-spectr.ps1          # per docs/STARTUP.md; restart the BFF so the migration is applied
# psql: UPDATE feature_flags SET value='true' WHERE name='genre_feel_enabled';   (wait 60 s)
# Upload data/audio/upload/5e0f112a-5661-43e7-bba8-44c7798d779c/source.flac with genre "Trance".
# Expect in the run log (data/logs/worker/runs/<date>/): one "genre feel" line with took_s ≤ 35.
# Expect on Track Info: six rows. Reference readings from the unmodified source code on this file:
#   pump 5.19 dB (low side) · four-on-the-floor 0.556 (low side) · hats 0.595 (usual) · width 0.284 (high side)
#   · left/right 0.672 (low side) · energy 0.704 (low side). The port must match to two decimals.
# Upload the same file with genre "House": no card, analyses.genre_feel IS NULL.
# Correct the house upload's genre to trance with the chip: card appears after the re-run.
```

### Check against real audio (by ear and eye — required before "done")

- Three of the owner's own trance projects where the sidechain amount is known: one with no ducking, one
  moderate, one heavy. The pump reading must rank them in that order. It will not equal the compressor's gain
  reduction (it reads the whole mix); if the order is wrong, stop and do not flip the flag.
- One track with a broken-beat or half-time kick: four-on-the-floor should read on the low side.
- One mono bounce: no width rows, no error.
- Read every sentence on the card aloud once. Any that sounds like an instruction gets reworded.

## Final validation checklist

- [ ] `./scripts/test-changed.ps1 -Full` green (report exactly what ran).
- [ ] Parity script output attached: seven features × three tracks, max difference < 1e-6.
- [ ] `pytest components/analysis/tests/integration` shows no golden change.
- [ ] Wheel and worker image contain `audio_analysis/genre_feel/data/trance_feel_profile.json`.
- [ ] Step time on the 558 s test file recorded in the PR (target ≤ 35 s, budget 45 s).
- [ ] Flag off → no behaviour change anywhere (rule engine output identical on the existing fixtures).
- [ ] House / techno / dnb / other uploads: column NULL, no card, no finding, nothing in the coach bundle.
- [ ] No string on screen says "score", "grade", "should" or "fix".
- [ ] Demo snapshot round trip keeps `genreFeel`; an old snapshot without it still seeds.
- [ ] CLAUDE.md, runbook and data-contract doc updated; owner ear check done; flag still `'false'` in the migration.

## Out of scope (on purpose)

- Profiles for house, techno, dnb: no corpus exists. `build_profile.py` is the tool; collecting lossless
  tracks and choosing each genre's tempo prior is its own piece of work.
- Fixing or retiring phase 6's genre gap (finding 4), and replacing `over_widened`'s threshold.
- A phase-1 corpus (LUFS, LRA, crest, bands) to replace the other `suspected` thresholds.
- "Your own sound" profiles built from a user's finished mixes (the source project has it; not ported).
- Showing the card on the anonymous report, on Compare, or on the Listen page.
- Backfilling analyses made before the flag was on (re-analysing a version produces it).
- Per-section readings (pump in the drop vs the breakdown) and any time-series chart.
- Acid, supersaw, brightness and every composite score from the source.

## Anti-patterns to avoid

- Don't add this to `run_pipeline`, to a phase, or to `final_json` (the goldens, and the wholesale rewrites).
- Don't read the profile through a working-directory path.
- Don't tune a ported formula, pass the real tempo to the pump detector, or resample to anything but 44.1 kHz.
- Don't show a composite, a percentage "match", or the word "sidechain" as a measured fact.
- Don't place a non-trance track against the trance profile "as a rough guide".
- Don't let the step raise, retry, or hold a DB transaction; don't add a spinner for it.
- Don't let the measured pump make `missing_sidechain` fire where it did not fire before.
- Don't edit prompt files to explain the block; the block explains itself.
- Don't commit the corpus track list into the packaged profile.

---

**One-pass confidence: 7/10.** The DSP port is small and its three speed-ups were measured to be numerically
identical; every integration point has a named line and an existing pattern. Risk sits in three places: the
schema-contract lint's handling of factory-registered rules, confirming hatch ships the packaged JSON into the
worker image, and the ear check, which no test can stand in for.
