name: "Your sound — compare a new mix with your own best mixes"
description: |
  A producer marks a few of their own analysed versions (across songs) as "sounds like me". SPECTR builds a
  personal target from numbers it already stored for those versions and shows, in the report's Reference tab
  and to the coach, how a new mix differs from them ("about 3 dB lower above 4.7 kHz than your own marked
  mixes"). An earlier version of the same song can be the target too. Part A needs no re-analysis, no audio
  and no pipeline change: it is arithmetic in the BFF over stored `analyses.final_json`. Part B (separate,
  later) adds a finer 14-band tonal measurement to phase 1 so the low end can be split below 190 Hz.
  Idea and maths from TranceGen `hum2trance/profile` (build_profile, place) and TranceFinisher
  `tools/{audiolib,mix_check}.py` (both mixes normalised at a mid band, flag at 2.5 dB).

Status: DRAFT, written 2026-12-02. Not approved for build.

---

## Goal

On any report of a signed-in user, the Reference tab gets a first section, **Compared with your own mixes**:

1. **Your sound**: this mix against the median of the user's marked mixes, per measure, with the lowest and
   highest value among those mixes shown as the spread.
2. **Earlier version**: this mix against one earlier analysed version of the same song (default: the previous
   one), as plain differences.

The existing genre section (phase 6) and uploaded-reference section (phase 5) stay exactly as they are. The
coach receives the same numbers, labelled with the target they belong to, and must name that target when it
uses them.

## Why

- The owner's two other projects logged the same lesson: a generic "balanced" target made mixes sound hollow
  or too dark; matching the owner's own favourite master fixed it. That master was 2-3 dB brighter at
  4-16 kHz and about 2 dB heavier at 20-60 Hz than the generic target. A genre average cannot know that.
  The default reference should be the user's own earlier work.
- SPECTR already stores what is needed. Every analysed version has phase-1 loudness, peak, crest, stereo and
  seven band levels in `analyses.final_json`. Nothing has to be measured again.
- It fits the product rules: additive only, no score or grade, a plain mix upload is enough, numbers are
  shown and the producer decides.

## What (user-visible behaviour)

### Marking a mix

- Song page, version row menu (`VersionRowMenu`): a new item **★ Sounds like me**. On a marked version it
  reads **★ Remove from my sound**. A marked row shows a small ★ next to its label.
- Toasts: "Added to your sound (4 mixes)." / "Removed from your sound." /
  "Analyse this version first." (no analysis) / "Your sound holds 20 mixes. Remove one to add another."
- Library, References mode: a **Your sound** card above the reference grid.
  - **Empty:** "Pick a few of your own finished mixes that sound the way you want. New mixes are then
    compared with them, not only with a genre average. Open a song and choose ★ Sounds like me on a version."
  - **1 or 2 marked:** the list, plus "2 marked. Mark 1 more and your sound becomes a target in your
    reports."
  - **3 or more:** the list ("Song title · v3 · marked 2 Dec" + **Remove**), "5 of 20", and a small table
    **Typical for you**: per measure the median and the range, e.g. "Loudness −8.4 LUFS (−9.1 to −7.9)".
  - A marked version that can no longer be read: "No analysis to read. Re-analyse this version to include
    it." It does not count towards the 3.

### In the report (Reference tab, first section, title "Compared with your own mixes")

| State | What is shown |
|---|---|
| Guest | Section not rendered. |
| Nothing to compare (no marks, no earlier analysed version) | One quiet line: "Mark 3 or more of your own finished mixes as "sounds like me" and new mixes will be compared with them here." + ghost button **This one sounds like me**. No numbers, no chart. |
| 1-2 marks | "You have marked 2 mixes. Mark 1 more and your own sound becomes a target here." |
| Your sound ready | Sub-heading "Your sound · from 5 of your mixes". A headline sentence (below). One row per measure: label, this mix's value, "your usual" (median), the range bar (lowest to highest of the marked mixes, tick at the median, dot for this mix), and the difference. Rows outside the range by a meaningful amount carry the tag "outside your usual range". No "fix" button on these rows. |
| This version is itself marked | "This mix is part of your sound, so it is left out of the comparison (4 others)." If fewer than 3 others: "This mix is one of your 3 marked mixes. Mark one more to compare it with the others." |
| A measure missing in too many marked mixes | Row left out, one line under the rows: "Left out (measured in fewer than 3 of your marked mixes): loudness range." |
| MP3 involved | The "Above 9 kHz" row is left out with: "Left out: above 9 kHz. One or more of these files is an MP3, which cuts the top end." |
| Earlier version available | Sub-heading "Earlier version" + select "Compare with: v2 · Rough master ▾" (all other analysed versions of this song) + rows as plain differences ("1.8 dB higher than v2"). |
| Load failed | "Couldn't load the comparison with your own mixes." + **Try again**. The rest of the tab is unaffected. |

Headline sentence, built from the tonal rows that are outside the usual range (neighbouring bands with the
same sign are merged, the difference is their average rounded to 0.5 dB):
- highs lower: "Compared with your own marked mixes, this one is about 3 dB darker above 4.7 kHz."
- highs higher: "… about 2 dB brighter above 4.7 kHz."
- lows higher / lower: "… about 2 dB heavier below 190 Hz." / "… lighter below 190 Hz."
- mids: "… about 2.5 dB more at 1.3-2.5 kHz." / "… less at 1.3-2.5 kHz."
- nothing outside: "Inside your usual range on every measure."
- earlier-version block uses "Compared with v2, this one is …".

Fixed notes under the rows:
- "Tone is compared after lining both mixes up at 650 Hz-1.3 kHz, so overall loudness does not change it."
- "Loudness is here for information: an unmastered mix reads quieter than your finished masters."
- "These are measurements, not instructions. Listen before changing anything."

Tab visibility: `hasReference` today is "phase 6 has gaps OR phase 5 ran". It becomes "… OR the own-mix
comparison has a ready target". A first upload by a new user therefore looks exactly as it does today.

### Coach

When a signed-in user sends a coach message, the BFF attaches the same comparison to the job. The coach may
then say "compared with your 5 marked mixes, this one is about 3 dB lower above 4.7 kHz" and must cite the
row. It never says "your reference" or "the genre" for these numbers. Without a ready target the coach gets
nothing new and behaves as today.

### Success Criteria

- [ ] Mark / unmark a version (owner only, analysed only, max 20); idempotent; guests get the GuestGuard 403.
- [ ] `GET /api/me/sound` lists marks and, from 3 usable marks, median / lowest / highest per measure.
- [ ] `GET /api/reports/{jobId}/own-sound` returns the two targets with rows; a marked version is left out of
      its own target; a measure with fewer than 3 values is left out; absent data is never compared.
- [ ] A copy of a marked mix with a −3 dB high shelf at 5 kHz, uploaded as a new version, reads about −3 dB
      on "4.7-9 kHz" and "Above 9 kHz" and nothing else is tagged (real-audio check, see Validation).
- [ ] A copy with +2 dB gain changes no tonal row by more than 0.2 dB.
- [ ] The Reference tab renders all states above; genre and reference sections are pixel-unchanged when the
      new section is absent.
- [ ] The coach bundle carries `own_sound` with labelled targets; an evidence path into it resolves.
- [ ] Deleting a version, song or account removes its marks; the data export includes them.
- [ ] No change to `run_pipeline` output in Part A (no analysis test touched).
- [ ] `./scripts/test-changed.ps1 -Full` green.

## What SPECTR does today (read from the code, 2026-12-02)

1. **Uploaded reference (phase 5).** `phase5_reference.compare` decodes the reference, runs phase 1 on it and
   writes `deltas` (`lufs`, `rms`, `stereo_correlation`, `band_<name>`), plain "mix minus reference" with a
   severity. Shown in `ReferenceTab` → `buildReferenceSection`. Needs audio at analysis time.
2. **Reference library.** `reference_tracks` + `run_reference_analyzer` (phase 1 only, metrics stored on the
   row), `reference_sets` + `ReferenceProfileAggregator` (C#: mean and std per metric with std floors,
   fingerprint-cached in `reference_sets.profile_json`).
3. **Genre gap (phase 6).** `phase6_gap._analyze_with_profile` compares exactly three things: `bpm` against
   `tempo`, `stereo_correlation` against `phase_correlation`, and `1 − |correlation|` against `stereo_width`.
   The frontend whitelists the same three (`GENRE_METRIC_WHITELIST`).
4. **The set-profile path into phase 6 is effectively dead.** The aggregator emits `lufs`, `true_peak`,
   `dynamic_range`, `stereo_width`, `stereo_correlation`, `bpm`, `band_*`. Phase 6 looks up `tempo`,
   `phase_correlation`, `stereo_width`. Only `stereo_width` matches, and there the profile holds
   `std(L−R)` while phase 6 feeds it `1 − |correlation|`: two different quantities. No frontend code sends
   `referenceProfile` on the phase-6 re-run, `ReferenceTab` hardcodes "Genre preset", and
   `songs.reference_profile_kind/id` are saved by `SongEndpoints` but read by no dispatch code.
5. **Version to version.** `components/CompareDialog.tsx` is imported nowhere. The live surface is
   `features/song/ComparePanel.tsx` on the song page (metrics from `SongDto`, personal score, notes).
   `GET /api/compare` (`CompareEndpoints`) projects two versions' phase-1 values from `final_json`.

Consequence for this plan: reuse the **profile shape** (`feature_statistics` keyed by feature, `track_count`)
and the **aggregator pattern** (static `Compute`, lazy refresh on drift, pure arithmetic in the BFF). Do
**not** route through phase 6: its gap code maps three unrelated features, a phase-6 re-run decodes the audio
again (`rerun_single_phase` calls `to_wav` for every phase except 7 and 8, and the raw audio may already be
purged), it costs a batch-queue job, and it overwrites the genre gap inside `final_json`, which breaks
"additive only". Item 4 is reported to the owner and left alone here.

## What is stored, and what is not

From phase 1 in `final_json.phases[phase==1].data` (`phase1_universal.analyze`, return dict at the end):

| Used here | Field | Note |
|---|---|---|
| yes | `bands.{sub_bass,bass,low_mid,mid,upper_mid,presence,air}` | Mean dB of 128-mel bins, relative to the track's loudest cell (`power_to_db(ref=np.max)`). Compared as tilt against `low_mid`. |
| yes | `lufs`, `true_peak_db`, `crest_factor`, `loudness_range_lu` | `crest_factor` and `loudness_range_lu` are missing in old analyses; rows are left out, never guessed. |
| yes | `stereo_correlation`, `mono_compatibility` | Level-independent. |
| no | `stereo_width` | It is `std(L − R)`: it grows with level, so a louder master reads "wider". Not a fair comparison. |
| no | `low_energy`, `sub_30_energy`, `rms` | Linear and level-dependent. |
| no | `bpm`, key, transients, spectral centroid | Not part of "how my mixes sound" for this purpose; the bands already cover brightness. |

Real band edges (computed with `librosa.mel_frequencies(n_mels=130, fmin=0, fmax=22050)` for `_BAND_DEFS`;
the names are looser than the maths):

| key | covers | label on screen |
|---|---|---|
| `sub_bass` | 0-186 Hz | Below 190 Hz |
| `bass` | 155-651 Hz | 190-650 Hz |
| `low_mid` | 620-1323 Hz | (anchor, no row) |
| `mid` | 1281-2507 Hz | 1.3-2.5 kHz |
| `upper_mid` | 2428-4752 Hz | 2.5-4.7 kHz |
| `presence` | 4603-9007 Hz | 4.7-9 kHz |
| `air` | 8724-22050 Hz | Above 9 kHz |

So Part A can say "darker above 4.7 kHz" but cannot separate 20-60 Hz from 60-190 Hz. That is what Part B
adds. `low_mid` is the anchor because it is the closest stored band to the source's 630-1000 Hz.

## Decisions taken (ASSUMED — reversible)

| # | Decision |
|---|---|
| D1 | **The mark is a row in a new table `sound_marks`**, one per version, carrying `user_id` (owner-scoped queries without a join, the IDOR rule) and a small snapshot of that version's metrics. Not a flag on `song_versions`: the snapshot means a report view never re-parses 3-20 large `final_json` blobs. |
| D2 | **One "Your sound" per user.** Named or per-genre profiles are out of scope. |
| D3 | **Minimum 3 usable marks, maximum 20.** With 2 the median is just the mean and the range is just the two values; 3 is the first count where one odd mix cannot drag the target. Below 3 nothing is compared and the screen says how many more are needed. |
| D4 | **Median, lowest and highest. No percentiles, no standard deviation.** TranceGen's `build_profile` uses `np.percentile(v, [10, 25, 50, 75, 90])` on any row count; its own test builds p10-p90 from 3 tracks, which is interpolation, not information. The spread is drawn as the lowest-to-highest bar and written as "−12.0 to −10.4". |
| D5 | **Outside your usual range** = the value is below the lowest or above the highest marked mix AND differs from the median by at least the measure's threshold. Thresholds: tonal rows **2.5 dB** (`mix_check.py`: `abs(d[i]) >= 2.5`); `lufs` 1.0 LU, `true_peak_db` 0.5 dB (the std floors in `ReferenceProfileAggregator.ScalarFloors`); `crest_factor` 1.0 dB, `loudness_range_lu` 1.0 LU, `stereo_correlation` 0.10, `mono_compatibility` 0.05 (placeholders until checked on the owner's library). For the earlier-version target (one mix) only the threshold applies. |
| D6 | **Tone is compared as tilt**: `tilt[b] = bands[b] − bands["low_mid"]` for this mix and for each marked mix, then mix tilt minus median tilt. Port of `mix_check.py`: `d = (lev − lev[7]) − (r − r[7])`. |
| D7 | **Computed in the BFF when read.** No worker actor, no queue, no audio, no LLM. Marks refresh themselves lazily (see Task 3). Cost per report view: two small queries, plus one `final_json` parse (the viewed analysis). |
| D8 | **A marked version is left out of its own target** (otherwise it pulls the median towards itself). |
| D9 | **Earlier version:** default is the newest analysed version of the same song with a lower `version_number`. The user's pick is stored in `song_versions.compare_to_version_id` (nullable, same song only) so the screen and the coach always talk about the same one. |
| D10 | **The report shows every comparison it has, as sections, in a fixed order**: your own mixes, your reference, your genre. Nothing is hidden by a mode switch (this matches the tab's existing "laid out by data availability, not a mode toggle" comment). The coach gets a `lead` field: `my_sound` when ready, else `earlier_version`, else absent. |
| D11 | **The coach payload rides the job message** as a 4th optional argument of `coach_reply`, resolved by the BFF at enqueue. Precedent: `ReportPhaseEndpoints` embeds the resolved profile as the 4th positional argument of `rerun_phase`. The worker never reads `sound_marks`, so there is no shared-ORM mirror and one implementation of the maths. Only the normal message path (`CoachConversationEndpoints.PostMessage`) sends it; the opening brief is unchanged. |
| D12 | **Closed to guests.** A guest has one demo song. No `.AllowGuest()` on the new mutating routes; the GET routes answer a guest with the empty state. |
| D13 | **Free.** No credits: no LLM call and no worker time. |
| D14 | **Archived songs do not count** while archived; the mark comes back with a restore. |
| D15 | **Part B is in phase 1, not beside the pipeline.** The audio is already decoded there; raw audio is purged later by retention, so a separate back-fill actor cannot be relied on. |

## Owner decisions needed

1. Minimum count. `ASSUMED: 3 marked mixes before "Your sound" is a target; cap 20.`
2. One profile or one per genre. `ASSUMED: one per user; the list of marked mixes is always visible so the
   user sees what the target is made of.`
3. Should the earlier-version picker exist, or only "previous version"? `ASSUMED: picker exists, stored per
   version (D9).`
4. Should the opening coach brief mention the own-mix comparison? `ASSUMED: no, only normal coach replies.`
5. Build Part B (14 bands in phase 1, schema version bump) now or after Part A has been heard on the owner's
   own library? `ASSUMED: after. Part A ships alone.`
6. The dead set-profile path into phase 6 (finding 4 above): fix, remove, or leave?
   `ASSUMED: leave; not touched by this PRP.`

## Out of scope

- Any change to phase 5, phase 6, the genre profiles, the reference library or `ReferenceProfileAggregator`.
- The rule engine and specialists: no new Problem records or verdicts from own-mix differences.
- Named profiles, per-genre profiles, sharing a profile, importing a folder of masters (TranceGen's
  `build_profile_from_folder`): a master becomes part of "Your sound" by being uploaded and analysed as a
  version like any other mix.
- Applying anything to the mix (Listen rack presets, fix rack moves) from these rows.
- Per-section comparison (drop vs drop), stems and .als data.
- Re-wiring the orphaned `CompareDialog.tsx`.

## All Needed Context

```yaml
# Source of the idea (outside this repo — read, do not import)
- file: C:\Users\badmin\projects\TranceGen\server\hum2trance\profile\__init__.py
  why: build_profile (per-feature stats over rows; keeps only keys numeric in EVERY row), place/band_of
       (value against a profile, outliers as information-only findings, severity capped 0.2-0.45).
       We keep the shape (feature_statistics, track_count) and replace percentiles with median/min/max.
- file: C:\Users\badmin\projects\TranceGen\server\tests\test_profile.py
  why: test_a_profile_of_your_own_mixes_has_the_same_shape — 3 rows, the case that shows percentiles of 3.
- file: C:\claude-workspace\TranceFinisher\tools\audiolib.py
  why: BANDS (14 bands 20 Hz-16 kHz), band_levels (Welch nperseg=16384, power summed per band, 10*log10).
- file: C:\claude-workspace\TranceFinisher\tools\mix_check.py
  why: d = (lev - lev[7]) - (r - r[7]); flag at abs(d) >= 2.5; "Mastering will close gaps up to about 4 dB".

# This repo — patterns to mirror
- file: components/bff/src/Spectr.Bff/Services/ReferenceProfileAggregator.cs
  why: The aggregator pattern: static Compute over rows, a member missing a feature is excluded from that
       feature only, Round to 4 dp. Mirror the style; do not modify.
- file: components/bff/src/Spectr.Bff/Support/FinalJsonMetrics.cs
  why: The single helper that cracks final_json (FindPhaseData, Num). Add the new reader next to it.
- file: components/bff/src/Spectr.Bff/Endpoints/CompareEndpoints.cs
  why: Owner-scoped two-version load + "latest analysis per version" GroupBy query to copy.
- file: components/bff/src/Spectr.Bff/Endpoints/VersionEndpoints.cs   # ~L1606 SetRating/ClearRating, UserOwnsVersion
  why: Upsert-with-race pattern (DbUpdateException → ChangeTracker.Clear → re-read) and route registration.
- file: components/bff/src/Spectr.Bff/Endpoints/ReportPhaseEndpoints.cs
  why: analysis lookup by (JobId, UserId); embedding a JsonNode as a positional dramatiq argument.
- file: components/bff/src/Spectr.Bff/Endpoints/CoachConversationEndpoints.cs   # ~L272 EnqueueAsync(CoachReply, 3 ids)
- file: components/bff/src/Spectr.Data/ArrangeModelConfig.cs
  why: FK with OnDelete(Cascade) from song_versions + HasDefaultValueSql — copy for sound_marks.
- file: components/bff/src/Spectr.Bff/Endpoints/AccountEndpoints.cs   # ~L116 export of ratings/notes
- file: components/worker/app/account_deletion_actor.py              # _DELETE_STATEMENTS, "per-user annotations"
- file: components/bff/tests/Spectr.Bff.Tests/{ReferenceProfileAggregatorTests,CompareNotesTests,
        CoachConversationEndpointsTests,GuestGuardInventoryTests,TestSupport}.cs
- file: components/worker/app/coach_actor.py          # coach_reply signature (~L386), Phase B bundle (~L556)
- file: components/worker/app/coach_lib/context.py    # build_context_bundle, _resolve_path (top-level keys)
- file: components/worker/prompts/coach/CoachGrounded.md   # version 2.2.0 front matter; evidence-path rules
- file: components/worker/tests/{test_coach_context,test_coach_actor}.py
- file: components/frontend-spectr-v2/src/features/results/ReferenceTab.tsx + reference-model.ts
  why: Section/row anatomy (ref-section, ref-gaps, ref-gap, DeltaBar, RefGapRow) and the pure-model split.
- file: components/frontend-spectr-v2/src/features/results/ReportView.tsx   # hasReference (~L130), tab mount (~L671)
- file: components/frontend-spectr-v2/src/features/song/{VersionRowMenu,VersionRow,SongConsole}.tsx
- file: components/frontend-spectr-v2/src/features/references/ReferenceLibrarySection.tsx
- file: components/frontend-spectr-v2/src/api/hooks.ts   # useSetPersonalScore (~L1005): mutation + invalidate ['songs']
- file: components/analysis/src/audio_analysis/phases/phase1_universal.py   # _BAND_DEFS, bands, return dict
- file: PRPs/archive/2026-06-26_reference-profiles-backend.md   # the profile shape + why aggregation lives in the BFF
- file: PRPs/archive/2026-06-27_reference-tab-design.md         # tab vocabulary (range bar, you dot, mean tick)
- file: PRPs/analysis-data-contract.md                          # final_json shape; phase-1 band key names
```

### Overlap with existing PRPs

- `archive/2026-06-26_reference-profiles-backend.md` (shipped): gave us reference sets, the aggregator and
  the phase-6 injected-profile path. This PRP reuses the shape and the pattern, adds a second profile source
  (own versions) and does not use the phase-6 path (see "What SPECTR does today", items 3-4).
- `archive/2026-06-27_reference-tab-design.md` (design): planned a profile-led tab with a band curve and
  ±2σ ranges. Only the two-section version was built. The new section follows its row vocabulary; the band
  curve is not built here.
- `listen-v3-game-plan-comparison.md` (not started; partly archived on the solo fork): its
  `version_comparisons` is about tracking what changed between v(n) and v(n+1) inside the Game Plan. The
  "Earlier version" block here is a read-only measurement view and stores nothing but the pick (D9). If
  that PRP is built later it can read the same service.
- `analysis-data-contract.md`: documents the phase-1 fields used here; Part B must add its new field there.

### Current tree (relevant parts)

```
components/bff/src/Spectr.Bff/{Endpoints,Services,Support,DTOs}/      components/bff/src/Spectr.Data/{Entities,Migrations}/
components/worker/app/{coach_actor.py,coach_lib/context.py,account_deletion_actor.py}   components/worker/prompts/coach/
components/frontend-spectr-v2/src/features/{results,song,references}/   components/frontend-spectr-v2/src/api/
```

### Desired tree (new files)

```
components/bff/src/Spectr.Data/Entities/SoundMark.cs                  # entity
components/bff/src/Spectr.Data/Migrations/<ts>_AddSoundMarks.cs       # table + song_versions.compare_to_version_id
components/bff/src/Spectr.Bff/Support/OwnSoundMetrics.cs              # final_json → metrics snapshot (pure)
components/bff/src/Spectr.Bff/Services/OwnSoundMath.cs                # median/min/max, compare rows, thresholds (pure)
components/bff/src/Spectr.Bff/Services/OwnSoundService.cs             # DB: marks, refresh, targets, coach payload
components/bff/src/Spectr.Bff/Endpoints/OwnSoundEndpoints.cs          # routes
components/bff/src/Spectr.Bff/DTOs/OwnSoundDtos.cs
components/bff/tests/Spectr.Bff.Tests/OwnSound{Metrics,Math,Endpoints,Coach}Tests.cs
components/worker/tests/test_coach_own_sound.py
components/frontend-spectr-v2/src/features/own-sound/{types.ts,api.ts,own-sound-model.ts,OwnSoundSection.tsx,YourSoundCard.tsx}
components/frontend-spectr-v2/src/features/own-sound/__tests__/{own-sound-model.test.ts,OwnSoundSection.test.tsx}
```

### Gotchas

```text
1. `bands` are mean dB relative to the track's own loudest mel cell. Two mixes cannot be compared band to
   band directly; always subtract the anchor band first (D6). After that, a pure gain change cancels.
2. The "air" band runs to 22 kHz. An MP3 has nothing above about 16-19 kHz, and `power_to_db` clamps at
   −80 dB, so an MP3 reads many dB "darker" in that one band for a reason that has nothing to do with the
   mix. Store `lossy` (from the version's file extension: .mp3 .m4a .aac .ogg .opus) in the snapshot and
   leave the air row out whenever the mix or any contributing mark is lossy.
3. `crest_factor`, `loudness_range_lu` and others were added to phase 1 over time. Read every field as
   optional; a missing number is absent, never 0. A feature needs 3 values to exist in the target.
4. EF: a write-path lookup must not contain `AsNoTracking()` anywhere in the query or SaveChanges drops the
   update silently (CLAUDE.md, stems section). The mark refresh mutates rows: load them tracked.
5. `analyses.user_id` is nullable (anonymous reports). Every analysis query filters `a.UserId == userId`.
6. One version can have several `analyses` rows (re-analysis). "Latest" = newest `CreatedAt`, as in
   `SongEndpoints` and `CompareEndpoints`. A per-phase re-run rewrites the same row and cannot change phase 1.
7. GuestGuard is default-deny on mutating routes. Do not add `.AllowGuest()`. `GuestGuardInventoryTests`
   freezes the OPEN set, so new closed routes should need no edit there; run it to confirm.
8. Dramatiq arguments are positional JSON. `coach_reply` gains a 4th parameter with default None so messages
   queued before the deploy (3 args) still run. Deploy the worker before or together with the BFF: an old
   worker given 4 args raises TypeError.
9. `_resolve_path` in coach_lib/context.py only rewrites paths starting with phase/grade/coach_/
   danceability/overall. A path starting `own_sound.` resolves against the bundle's top level as is.
10. The coach prompt is cached across turns; the comparison goes in the per-turn context bundle, not the
    system prompt. Bumping the prompt version may be pinned in tests: grep tests for "2.2.0".
11. The results page has a `.rdx *` reset that zeroes margin and padding of CSS-module components inside
    ReportView. Build the section from the existing global `ref-*` classes and add new global rules next to
    them (grep `.ref-gap` under src/features/results/*.css). Check the result in a real browser.
12. `frontend-spectr-v2` uses `verbatimModuleSyntax`: `import type` for types. No inline styles except the
    computed bar positions (same as `RefGapRow`).
13. Windows: stop the running BFF before `dotnet build` (file lock). BFF tests need Postgres up.
```

## Implementation Blueprint

### Data model

```sql
-- sound_marks: one row per marked version
version_id  uuid  PRIMARY KEY  REFERENCES song_versions(id) ON DELETE CASCADE
user_id     uuid  NOT NULL                       -- index ix_sound_marks_user_id
analysis_id uuid  NULL                           -- the analyses row the snapshot was read from
metrics     jsonb NOT NULL DEFAULT '{}'          -- snapshot, shape below
created_at  timestamptz NOT NULL DEFAULT now()
updated_at  timestamptz NOT NULL DEFAULT now()

-- song_versions: the earlier-version pick (D9)
compare_to_version_id uuid NULL                  -- no FK (repo convention for soft pointers); validated on write,
                                                 -- ignored on read when the target is gone or not same-song
```

`metrics` (snake_case, written only by the BFF):

```jsonc
{ "schema": 1, "lossy": false,
  "lufs": -8.4, "true_peak_db": -0.3, "crest_factor": 9.1, "loudness_range_lu": 4.2,
  "stereo_correlation": 0.41, "mono_compatibility": 0.83,
  "tilt": { "sub_bass": 3.1, "bass": 1.2, "mid": -0.8, "upper_mid": -2.9, "presence": -6.0, "air": -11.1 } }
// any key may be absent. Part B adds "tilt14": { "20_40": …, … } beside "tilt".
```

Deletion: version and song deletion remove marks through the FK cascade; account deletion adds an explicit
statement (Task 7). No files are stored, so there are no storage keys.

Wire contract (camelCase DTO envelopes):

```ts
type OwnSoundRow = { key: string; unit: 'dB' | 'LUFS' | 'LU' | '';        // key: 'tilt_air', 'lufs', …
  value: number; median: number; lowest: number; highest: number; n: number;
  delta: number; outside: boolean };
type OwnSoundTarget = { kind: 'my_sound' | 'earlier_version'; n: number;
  versionId?: string; versionNumber?: number; label?: string | null;        // earlier_version only
  rows: OwnSoundRow[]; leftOut: { key: string; reason: 'too_few' | 'lossy' }[] };
type OwnSoundCompareDto = { marked: number; usable: number; minNeeded: 3; thisVersionMarked: boolean;
  mySound: OwnSoundTarget | null; earlier: OwnSoundTarget | null;
  earlierChoices: { versionId: string; versionNumber: number; label: string | null }[];
  lead: 'my_sound' | 'earlier_version' | null };
type MySoundDto = { marked: number; usable: number; minNeeded: 3; max: 20; ready: boolean;
  marks: { versionId: string; songId: string; songTitle: string; versionNumber: number;
           label: string | null; markedAt: string; usable: boolean }[];
  typical: { key: string; unit: string; median: number; lowest: number; highest: number; n: number }[] };
```

### Tasks (in order)

```yaml
Task 1 — Entity + migration (BFF):
  CREATE Spectr.Data/Entities/SoundMark.cs; ADD DbSet<SoundMark> SoundMarks to AppDbContext.
  MODIFY SongVersion.cs: add CompareToVersionId (Guid?, column compare_to_version_id).
  CONFIGURE in AppDbContext.OnModelCreating (next to VersionUserRating, ~L260): key = VersionId; FK to
    SongVersion with OnDelete(Cascade) (pattern: ArrangeModelConfig); index on UserId; jsonb default.
  RUN: dotnet ef migrations add AddSoundMarks --project src/Spectr.Data --startup-project src/Spectr.Bff
  No worker mirror: the worker never reads these (D11).

Task 2 — Pure code (BFF), tests first:
  CREATE Support/OwnSoundMetrics.cs: Read(finalJson, filePath) -> OwnSoundMetricsSnapshot? (null when phase 1
    has no lufs and no bands). Reuse the FindPhaseData/Num approach of FinalJsonMetrics.
  CREATE Services/OwnSoundMath.cs: Median, Profile(snapshots) -> feature stats, Compare(mix, stats, single),
    Thresholds, the feature list and units. No DB, no HttpContext.

Task 3 — OwnSoundService (scoped; register in Program.cs next to ReferenceProfileAggregator ~L332):
  MarkAsync / UnmarkAsync / GetMineAsync / GetCompareAsync(jobId) / SetCompareToAsync / CoachPayloadAsync.
  RefreshAsync(userId): for the user's marks, one grouped query for the latest analysis id per version;
    where it differs from mark.AnalysisId (or metrics.schema is old) load that one final_json, re-read, save.

Task 4 — Endpoints + DTOs (BFF): OwnSoundEndpoints.cs, mapped where the other groups are mapped.
  PUT    /api/versions/{versionId}/sounds-like-me      (closed to guests)
  DELETE /api/versions/{versionId}/sounds-like-me      (closed to guests)
  PUT    /api/versions/{versionId}/compare-to          body { versionId: guid | null }  (closed to guests)
  GET    /api/me/sound
  GET    /api/reports/{jobId}/own-sound
  MODIFY VersionDto (+ SongEndpoints batch load, next to ratingByVersion): add SoundsLikeMe (bool).

Task 5 — Coach (BFF + worker):
  MODIFY CoachConversationEndpoints.PostMessage: resolve OwnSoundService.CoachPayloadAsync(userId,
    analysisId); pass as 4th element of the args array (null when there is no ready target or for a guest).
    A failure here is caught and logged; the message still enqueues with null.
  MODIFY coach_actor.coach_reply(..., own_sound: dict | None = None) and pass it to build_context_bundle.
  MODIFY coach_lib/context.build_context_bundle(..., own_sound=None): when a dict with non-empty "targets",
    add it under the key "own_sound".
  MODIFY prompts/coach/CoachGrounded.md: new short section + version 2.3.0 with a changelog comment line.

Task 6 — Frontend:
  CREATE features/own-sound/* (types, api hooks, pure model, section, card).
  MODIFY ReferenceTab.tsx: render <OwnSoundSection jobId versionId /> first; ReportView.tsx: pass the ids,
    widen hasReference, skip for guests (user?.isGuest).
  MODIFY VersionRowMenu/VersionRow/SongConsole: the ★ item, the ★ marker, the mutations and toasts.
  MODIFY ReferenceLibrarySection.tsx: mount <YourSoundCard /> above the grid.
  MODIFY api/types.ts: VersionDto.soundsLikeMe.

Task 7 — Deletion + export:
  MODIFY worker/app/account_deletion_actor.py _DELETE_STATEMENTS ("per-user annotations"):
    "DELETE FROM sound_marks WHERE user_id = :uid"   (before the song_versions delete).
  MODIFY AccountEndpoints export: add soundMarks (versionId, createdAt) beside ratings.
  CHECK Services/AccountTeardown.cs for a table list that needs the same line.

Task 8 — Docs: README feature list line; PRPs/analysis-data-contract.md gets a short "read by Your sound"
  note listing the phase-1 fields used; CLAUDE.md BFF key routes gets one line.

Task 9 (Part B, separate commit, only after owner decision 5) — 14-band tonal levels in phase 1:
  ADD to phase1_universal.analyze: `tonal_bands_14` = { "edges_hz": [[20,40],…,[10000,16000]],
    "levels_db": [14 floats] } using scipy.signal.welch(mono, sr, nperseg=16384) and
    10*log10(P[(f>=lo)&(f<hi)].sum() + 1e-30) — the exact audiolib.band_levels maths. One Welch pass on the
    already-loaded mono signal; add the key to the return dict and to schemas.py.
  BUMP ANALYSIS_SCHEMA_VERSION 2.2.0 -> 2.3.0 (tests/test_schema_version.py), add the TS field to
    Phase1Data, document it in analysis-data-contract.md.
  GOLDENS: the three files in tests/integration/golden are phase 4/5 output and do not change. Run
    `pytest -q components/analysis/tests/` and fix only tests that pin the phase-1 key set; if a golden does
    drift, regenerate with UPDATE_SNAPSHOTS=1 and review that the only diff is the added key.
  OwnSoundMetrics: when present, also store "tilt14" (levels minus index 7, the 630-1000 Hz band).
  OwnSoundMath: use the 14 rows when the mix and at least 3 contributing marks have them, else the 7.
    The 14 bands stop at 16 kHz, so the MP3 rule (Gotcha 2) is not needed for them.
  OLD ANALYSES: no back-fill (audio may be purged). They keep contributing through the 7 bands; a version
    gains the 14 bands when the user re-analyses it. The Your sound card says how many marks have the finer
    measurement: "Fine low-end detail available for 2 of 5 mixes. Re-analyse the others to include them."
```

### Pseudocode for the tricky parts

```csharp
// OwnSoundMetrics.Read — never invent a value
var p1 = FindPhaseData(root, 1); if (p1 is null) return null;
var bands = Obj(p1, "bands"); double? anchor = Num(bands, "low_mid");
var tilt = new Dictionary<string,double>();
if (anchor is { } a)
    foreach (var b in new[]{"sub_bass","bass","mid","upper_mid","presence","air"})
        if (Num(bands, b) is { } v && double.IsFinite(v)) tilt[b] = Round4(v - a);
bool lossy = LossyExts.Contains(Path.GetExtension(filePath).ToLowerInvariant());
// scalars: lufs, true_peak_db (fallback peak_dbfs is NOT used: different quantity), crest_factor,
// loudness_range_lu, stereo_correlation, mono_compatibility — each only when a finite number.

// OwnSoundMath.Profile(IReadOnlyList<Snapshot> marks)
foreach feature f in FeatureList:                 // "lufs", …, "tilt_sub_bass", …, "tilt_air"
    var vals = marks.Select(m => m.Get(f)).Where(v => v is not null).ToList();
    if (f == "tilt_air" && marks.Any(m => m.Lossy)) { leftOut.Add(f, "lossy"); continue; }
    if (vals.Count < MinMarks) { if (vals.Count > 0) leftOut.Add(f, "too_few"); continue; }
    stats[f] = (median: Median(vals), lowest: vals.Min(), highest: vals.Max(), n: vals.Count);
// Median: sort; odd → middle; even → mean of the two middle values.

// OwnSoundMath.Compare(mix, stats, single)
foreach (f, st) in stats:
    if (mix.Get(f) is not { } v) continue;                          // absent data is never compared
    if (f == "tilt_air" && mix.Lossy) { leftOut.Add(f, "lossy"); continue; }
    var delta = v - st.median;
    var beyond = single || v < st.lowest || v > st.highest;
    rows.Add(new Row(f, Unit(f), v, st.median, st.lowest, st.highest, st.n, Round2(delta),
                     outside: beyond && Math.Abs(delta) >= Threshold(f)));
// single (earlier version): stats built from one snapshot with MinMarks = 1.

// OwnSoundService.GetCompareAsync(userId, jobId)
analysis = db.Analyses.AsNoTracking().Where(a => a.JobId == jobId && a.UserId == userId)  // 404 if none
if (analysis.VersionId is null) return Empty;                        // ad-hoc report: nothing to compare
await RefreshAsync(userId);
marks = sound_marks of userId JOIN song_versions JOIN songs WHERE songs.UserId == userId
        AND songs.ArchivedAt == null AND metrics usable;
others = marks.Where(m => m.VersionId != analysis.VersionId);        // D8
mySound = others.Count >= 3 ? Compare(mixSnapshot, Profile(others), single:false) : null;
earlierId = version.CompareToVersionId (if same song, owned, analysed) ?? previous analysed version;
earlier = earlierId is null ? null : Compare(mixSnapshot, Profile([snapshotOf(earlierId)], min:1), single:true);
lead = mySound != null ? "my_sound" : earlier != null ? "earlier_version" : null;

// MarkAsync: UserOwnsVersion → 404; latest analysis with a readable snapshot → else 409 not_analysed;
// count(user marks) >= 20 and not already marked → 409 sound_limit; upsert (race pattern of SetRating).
// Errors use ErrorEnvelope.Build(status, code, message).
```

```python
# coach bundle addition (context.py) — the BFF built it; the worker only passes it through
if isinstance(own_sound, dict) and own_sound.get("targets"):
    bundle["own_sound"] = own_sound
# shape sent by the BFF (snake_case):
# {"lead": "my_sound",
#  "targets": [{"kind": "my_sound", "label": "your 5 marked mixes", "n": 5,
#               "rows": [{"key": "tilt_air", "what": "level above 9 kHz, relative to 650 Hz-1.3 kHz",
#                         "unit": "dB", "value": -14.2, "median": -11.1, "lowest": -12.0,
#                         "highest": -10.4, "delta": -3.1, "outside_usual_range": true}]},
#              {"kind": "earlier_version", "label": "v2 of this song", "n": 1, "rows": [...]}],
#  "instruction": "..."}   # the same text as the prompt section, so an old prompt still behaves
```

Prompt section to add to `CoachGrounded.md` (wording for the model, not shown to users):

```text
## The user's own mixes (context key `own_sound`, present only sometimes)
`own_sound.targets` compares this mix with the user's OWN work: kind `my_sound` is the median of mixes the
user marked as "sounds like me"; kind `earlier_version` is one earlier version of this song. Lead with the
target named in `own_sound.lead`. Always say which target a number belongs to, using its `label` ("compared
with your 5 marked mixes", "compared with v2 of this song"). Never call these the reference or the genre.
`delta` is this mix minus the target. Mention a row only when `outside_usual_range` is true, unless the
user asks. State it as an observation with the number; do not tell the user to change the mix to match.
Tonal rows are relative to the 650 Hz-1.3 kHz band, so they are not affected by loudness.
Cite rows by path, e.g. `own_sound.targets[0].rows[5].delta`.
```

### Integration points

```yaml
DATABASE: migration AddSoundMarks (table sound_marks, index ix_sound_marks_user_id, column
          song_versions.compare_to_version_id). Apply: dotnet ef database update (see CLAUDE.md gates).
ROUTES:   OwnSoundEndpoints mapped under the /api group with RequireAuthorization(); none AllowGuest.
QUEUE:    no new actor, no new queue. coach_reply keeps the `coach` queue and gains one optional argument.
FLAGS:    none. (If the owner wants a switch, a `your_sound_enabled` feature flag read by
          OwnSoundService is a ten-line addition; not planned.)
CACHE:    TanStack Query keys ['own-sound','mine'] and ['own-sound','report', jobId]; mark/unmark/compare-to
          invalidate both plus ['songs'].
```

## Validation Loop

### Level 1 — build and lint (dev loop)

```powershell
./scripts/test-changed.ps1 -DryRun          # see what it will run
./scripts/test-changed.ps1                  # after each task
cd components/bff; dotnet build
ruff check components/worker/
cd components/frontend-spectr-v2; npx tsc -b; npm run lint
```

### Level 2 — unit and endpoint tests

```powershell
cd components/bff; dotnet test --filter "FullyQualifiedName~OwnSound"
cd components/bff; dotnet test --filter "FullyQualifiedName~GuestGuardInventoryTests|FullyQualifiedName~CoachConversationEndpointsTests"
pytest -q components/worker/tests/test_coach_own_sound.py components/worker/tests/test_coach_context.py components/worker/tests/test_coach_actor.py
cd components/frontend-spectr-v2; npx vitest run src/features/own-sound src/features/results/__tests__/ReferenceTab.test.tsx src/features/song
```

Tests to write (expected use / edge / failure for each unit):

| Unit | Expected | Edge | Failure |
|---|---|---|---|
| `OwnSoundMetrics.Read` | full phase 1 → tilt = band − low_mid, scalars copied | no `crest_factor` → key absent; `.mp3` → lossy | `{}` / broken JSON / no phase 1 → null |
| `OwnSoundMath.Profile` | 5 snapshots → median, lowest, highest, n | 4 values → mean of middle two; a feature in 2 of 5 → left out `too_few`; one lossy → air left out | 0 snapshots → empty stats |
| `OwnSoundMath.Compare` | value 3.1 dB under the lowest → `outside` | value outside the range by 0.4 dB → not outside (threshold); inside the range but 3 dB from median → not outside | mix lacks the feature → no row |
| mark endpoints | PUT marks, GET lists it, DELETE removes; PUT twice = one row | 21st mark → 409 `sound_limit`; version without analysis → 409 `not_analysed` | another user's version → 404; guest → 403 |
| `GET …/own-sound` | 4 marks + viewed mix → `mySound.n == 4` | viewed mix is marked → left out, `thisVersionMarked`; 3 marks incl. this one → `mySound` null; archived song's mark ignored; re-analysed mark refreshes its snapshot | other user's job → 404; anon/ad-hoc analysis (no version) → empty |
| compare-to | set v1 → `earlier.versionId == v1` | null → back to previous version; deleted target → falls back | version of another song / user → 404 |
| coach (BFF) | ready target → 4th arg is the object | no target / guest → null | service throws → message still enqueued with null |
| coach (worker) | `own_sound` in bundle; path `own_sound.targets[0].rows[0].delta` resolves | called with 3 args → bundle has no `own_sound` | `own_sound={}` or non-dict → ignored |
| `own-sound-model` | highs −3.1/−2.9 → "about 3 dB darker above 4.7 kHz" | nothing outside → "Inside your usual range on every measure."; lows +2 → "heavier below 190 Hz" | empty rows → no headline |
| `OwnSoundSection` | renders each state in the table above | lossy left-out line; earlier-only | query error → retry line, rest of tab still renders |
| deletion | version delete removes its mark (cascade) | account purge statement present and ordered before `song_versions` | — |

### Level 3 — by ear and eye, on real audio

Use the owner's own library in dev (the masters that sound right; the logs name a favourite master that is
2-3 dB brighter at 4-16 kHz than a "balanced" mix).

```text
1. ./scripts/start-spectr.ps1 ; sign in as the owner's dev account.
2. Mark 3-5 finished masters (different songs) as ★ Sounds like me. Library › References › Your sound shows
   them and a "Typical for you" table. Sanity-check the loudness median against the masters' known LUFS.
3. Take one marked master (WAV/FLAC). Make two copies in any editor:
     a) high shelf −3 dB at 5 kHz;   b) plain +2 dB gain (or −2 dB if it would clip).
   Upload each as a new version of a scratch song.
4. Report of (a): "4.7-9 kHz" and "Above 9 kHz" read about −3 dB and carry "outside your usual range" only
   if −3 dB is beyond the spread of the marked masters; the headline says "darker above 4.7 kHz"; no low or
   mid row moves by more than about 0.5 dB.
5. Report of (b): no tonal row differs from the original master's report by more than 0.2 dB; the loudness
   row moves by 2.
6. Upload an MP3 of the same master: the "Above 9 kHz" row is left out with the MP3 line.
7. Open a report of a real work-in-progress mix and read the section against what the ears say. If a tagged
   row does not match what is heard, note the mix and the row before trusting the thresholds (D5).
8. Ask the coach "how does this compare with my own mixes?": the reply names "your N marked mixes", cites a
   number, and the evidence chip resolves. Ask again on a report with no target: no own-mix claims.
9. Sign in as a guest (demo): no section, no ★ menu item effect (403), nothing in the coach.
```

## Final checklist

- [ ] `./scripts/test-changed.ps1 -Full` passes
- [ ] Migration applies and rolls back on a dev database
- [ ] `GuestGuardInventoryTests` unchanged and green
- [ ] Level 3 steps 2-9 done by the owner; findings noted in the PR
- [ ] Reference tab unchanged for a brand-new account's first upload (screenshot before / after)
- [ ] No file over ~500 lines; `OwnSoundService` split if it approaches it
- [ ] README, CLAUDE.md route line and analysis-data-contract note updated
- [ ] PRP moved to `PRPs/archive/<date>_your-sound-profile.md` after the build

## Anti-patterns to avoid

- Do not send "Your sound" through phase 6 or a phase re-run, and do not write it into `final_json`.
- Do not compute percentiles or a standard deviation from a handful of mixes.
- Do not compare raw `bands` values between two files; always the tilt.
- Do not compare `stereo_width`, `low_energy` or `rms` across files (level-dependent).
- Do not add a score, grade, match percentage or ring for the own-mix comparison.
- Do not word a row as an instruction ("boost 4 kHz"); state the difference and the number.
- Do not fill a missing measure with 0 or a default; leave the row out and say so.
- Do not let the worker read `sound_marks` or re-implement the maths in Python.
- Do not open the new routes to guests.
- Do not touch `ReferenceProfileAggregator`, `phase5_reference` or `phase6_gap`.

## Confidence

**7 / 10** for a one-pass build of Part A. Every layer has a close existing pattern and the maths is small
and pure. The risks are the frontend section inside the `.rdx` reset (needs a real-browser look), the
thresholds in D5 (placeholders for four measures until checked on real mixes), and whether mean-dB mel bands
are steady enough across a user's own masters for a 2.5 dB tag to mean something; Level 3 step 7 is the
check for that. Part B is 8 / 10 on its own but changes the analysis schema, so it waits for the owner.
