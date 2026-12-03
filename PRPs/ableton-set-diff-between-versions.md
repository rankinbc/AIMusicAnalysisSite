name: "What changed in the project — Ableton set diff between two versions"
description: |
  When two versions of a song both have an Ableton set (.als), the version compare on the song page shows
  what changed in the PROJECT next to what changed in the SOUND: tracks added, removed, renamed, switched
  on or off; devices added, removed, moved or switched; fader and send moves in dB; note counts per MIDI
  part; device settings. A second view lists what an earlier version had that the newest one lost.
  Read-only: this PRP never writes a set. Ports C:\claude-workspace\TranceFinisher\tools\als_diff.py and
  C:\Users\badmin\projects\TranceGen\server\hum2trance\ableton\{devices,ideas,catalog}.py on top of
  `audio_analysis.arrange.alsxml` (the port of alslib.py that PRPs/arrange-als-export.md owns).

Status: DRAFT, written 2026-12-02. Not approved for build.

---

## Goal

On the song page, with two versions picked in the A/B compare, the producer reads two short lists side by
side under the metric tiles:

> **In the sound (measured from the two mixes)** · Low-mids sit 3.0 dB higher in the balance · Loudness +1.2 LU
> **In the project (read from the two Ableton sets)** · Pad Bus: Compressor moved, now after Delay ·
> Bass: fader −8.0 → −6.0 dB · Lead: 412 → 380 notes

and, further down the page, **"From earlier versions"**: parts and musical ideas that an older set had and
the newest set no longer plays.

## Why

- Today the compare says *that* the sound moved (six tiles) and leaves the producer to remember what they
  did in the project three weeks ago. The set already holds the answer.
- Causes found by reading the owner's sets by hand, each invisible in a level meter and obvious in a diff:
  - a Saturator placed after an EQ rebuilt the low-mids the EQ had just cut (device order);
  - a Compressor moved to after a Delay raised 160–400 Hz (device moved);
  - a hot export came from the master Utility's gain, not from a limiter (one device setting).
- It honours the standing rules: additive only (nothing existing moves or changes), no grade or score,
  audio-file first (the project half is simply absent without two sets), measured facts shown side by
  side and never presented as cause.
- The code exists and is proven on real sets: `als_diff.py` (64 lines), `devices.py` snapshot + diff
  (PRP 17 there, with tests), `ideas.py` + `catalog.idea_registry/merge_suggestions` ("ideas an older
  version has that the best one lost").

## What (user-visible behaviour)

### 1. "What changed" on the song page (inside the existing compare panel)

Shown under the six metric tiles of `ComparePanel`, above "Your score". The direction is always **older
version → newer version** by version number, whatever is in slot A or B; the heading says so ("v4 → v5").

**Sound column** (needs both versions analyzed; computed from the two reports, no .als needed):
- One line per band that moved by at least 1.0 dB: "Low-mids sit 3.0 dB higher in the balance" /
  "…lower in the balance". Bands and labels: Sub, Bass, Low-mids, Mids, Upper mids, Presence, Air.
- "Loudness +1.2 LU" (≥ 0.5), "True peak −0.4 dB" (≥ 0.3), "Stereo width +6" (≥ 3, on the 0–100 scale).
- Nothing over the thresholds: "No measured difference above 1 dB."
- One version not analyzed: "v5 hasn't been analyzed yet."

**Project column**, state by state:

| State | What is shown |
|---|---|
| Neither version has a set | Nothing. The column is not rendered and the sound column takes the full width. |
| One has a set | One calm line: "v4 has no Ableton set, so there is no project comparison." |
| Both have sets, not read yet | "Reading both sets…" (starts by itself; about 10 seconds the first time) |
| Ready, changes found | The grouped list below + the footer |
| Ready, nothing changed | "No changes found in tracks, devices, faders or notes." |
| A set's file is gone (30-day raw-file cleanup, never read before) | "The Ableton set for v3 is no longer stored, so the project can't be compared." |
| Failed | The reason in plain words + **Try again** ("This set is too large to compare.", "The file for v4 isn't an Ableton set we can read.", "Reading the sets took too long.") |
| Guest (demo) with nothing cached | Nothing (guests cannot start a read; a cached result is shown). |

Ready list, grouped, each group omitted when empty, 8 lines per group then "Show 14 more":
- **Tracks**: "New track: Vox Chop (audio, in Vocals)" · "Removed: 18-Polysix (MIDI, 212 notes, Polysix)" ·
  "Renamed: Lead → Lead Main" · "Switched off: Pad Arp" · "Switched on: Ride" ·
  "Drums group switched off (6 tracks inside it)".
- **Devices**: "Pad Bus: Compressor moved, now after Delay (was after EQ Eight)" ·
  "Bass: added Saturator after EQ Eight" · "Lead: removed Limiter" · "Master: Limiter switched on".
- **Levels**: "Bass: fader −8.0 → −6.0 dB (+2.0)" · "Pad: send to A-Reverb off → −12.0 dB" ·
  "Master: fader −4.0 → −2.5 dB (+1.5)". A fader with automation adds "(automated; resting value shown)".
- **Notes**: "Lead: 412 → 380 notes" · "Arp: 0 → 96 notes (new part)" · "Bass: no notes left (was 240)".
- **Settings**: "Master Utility: Gain 0.0 → +3.0 dB" · "Drum Bus EQ Eight: band 4 gain 0.0 → −2.1 dB" ·
  "Bass Utility: Mono on → off" · "Lead Serum: settings changed" (a plugin's state is a sealed blob: no
  values) · "…and 12 more settings on this device". Settings without a known unit are shown under
  "Show raw values" as stored in the set, with the name the set uses.
- **Tempo**: "Tempo 138 → 140".
- Footer, always: "Side by side, not cause and effect. Several project changes can add up to one change in
  the sound." Plus, when it applies: "These sets were saved by different Live versions (11.3.11 and 12.1),
  so some device settings can't be compared." / "Device settings were too many to store for this set;
  changed devices are listed without values."

### 2. "From earlier versions" (song page, below the version list)

Rendered only when at least two versions have a set; compares every earlier set (newest 12) with the
newest version that has a set.

- Heading: "From earlier versions" · sub-line: "Things an earlier set had that v5 doesn't play."
- Rows: "Pad Arp: in v2–v3 (412 notes). Not in the set since v4." · "Vox Chop: still in the set, switched
  off since v4." · "Lead: an 8-bar idea from v2 (bars 33–40, 24 notes) isn't played anywhere in v5."
- Nothing lost: "Nothing from earlier sets is missing in v5."
- Same pending / failed / file-gone wording as above. No button brings anything back: this is a list.

### 3. Not in this PRP's default build (flag off): the coach sees the diff

Task 9 adds the project changes to the coach's context behind feature flag `coach_project_changes`
(seeded `false`). See "Privacy".

### Success Criteria

- [ ] `snapshot_als` on the synthetic fixture: every track (id, kind, name, group, on/off, fader dB, sends),
      every device in chain order (rack branches walked), unrolled enabled note counts, idea fingerprints.
- [ ] `diff_snapshots(a, a)` is empty; each change kind above is produced by a fixture pair that differs
      in exactly that one thing, with the exact sentence asserted.
- [ ] A deleted track in the middle of the set is reported as removed even though Live renumbered the
      default names after it; renumbering alone ("18-Polysix" → "14-Polysix") is NOT reported as a rename.
- [ ] A device moved within a chain is one "moved" line, not a remove + an add.
- [ ] Plugin state changes → "settings changed" with no values; Live's placeholder parameter is ignored.
- [ ] Sets from different Live majors: no parameter that exists on one side only is reported.
- [ ] Worker actor caches one snapshot per version and one result per pair; a second request for the pair
      does no parsing; a give-up marks the row failed.
- [ ] BFF: GET/POST for the pair and for the lost view, owner-scoped, same-song check, closed to guests on
      POST; re-uploading a set or deleting a version invalidates what depended on it.
- [ ] Frontend: every state in the table renders the exact words; existing compare tiles, score inputs and
      notes are unchanged (existing `song-console.test.tsx` stays green untouched).
- [ ] `run_pipeline` goldens untouched (this is not a pipeline phase).
- [ ] `./scripts/test-changed.ps1 -Full` green.
- [ ] **Owner check on real sets** (Validation, level 4). Tests cannot prove the sentences read true.

## Decisions taken (ASSUMED — reversible)

| # | Decision |
|---|---|
| D1 | **Re-read both .als files; do not diff the stored parse results.** Neither stored parse can carry it: phase 8 (`final_json.phases[8].data.tracks[]`) has `name,type,device_count,disabled_count,muted,devices` (names only) and `midi_analysis[].note_count` counts raw clip notes of every `.//MidiClip` (session clips and switched-off clips included, loops not expanded); the client-side `song_versions.als_project_json` has audio+MIDI tracks only with de-duplicated device names. Neither has track ids, device order with duplicates, device on/off, faders, sends or settings. `als_parser._get_volume_pan` computes dB as `20*(v-0.85)/0.15`, which is wrong (it gives +20 dB at unity); do not reuse it and do not "fix" it here (additive only). |
| D2 | **Nothing new runs on upload.** The first compare of a pair parses the two stored files (measured 4–5 s per 32 MB set, diff 0.3 s). Each version's reading is kept as a **snapshot row**, so later pairs and the lost view reuse it, and it survives the raw-file cleanup. Versions parsed before this change need nothing special: they are read on demand like any other. |
| D3 | **Beside the pipeline**, as its own package `audio_analysis.alsdiff` and its own actor (the Arrange prep is the precedent). No golden changes. |
| D4 | **Queue `arrange`**, actor `diff_als_versions`. It is CPU + memory (ElementTree on up to 150 MB of XML), not I/O, so it must not ride `ai`/`coach` (multi-thread pool; `test_batch_dsp_actors_stay_off_the_ai_lane`). `maintenance` and `analysis-*` share the one-thread batch worker and would park a 10-second read behind a multi-minute analysis. `arrange` has its own one-thread pool in dev and prod and already runs second-scale jobs. The queue is not gated by the `arrange_enabled` flag (only the endpoints are). |
| D5 | **Starts by itself** when the compare shows two versions that both have sets (one POST, then polling). No button, no credit charge, no LLM. |
| D6 | **Track alignment in three passes** (pseudocode in Task 2): by track Id with corroboration, then `difflib.SequenceMatcher` on signatures (the als_diff method), then by name among the leftovers. |
| D7 | **Device identity = (class, device `Id` attribute)** inside one chain. Measured on the dev sets: device Ids are not in chain order (`Compressor2 Id=2, Eq8 Id=3, Eq8 Id=0, …`), i.e. they survive reordering, which is what makes "moved" detectable. Fallback when Ids don't line up: SequenceMatcher on (class, plugin name, user name). |
| D8 | **Settings are compared, values are shown only with a verified unit** (table in Task 1). Everything else is listed under "Show raw values". Plugins: a SHA-1 of the plugin's state buffers decides "settings changed"; measured stable (24 plugins, two saves of the same set: 1 differed; two real versions: 2 differed). |
| D9 | **Lost view = tracks and ideas.** A *part* is a track followed through the alignment; an *idea* is TranceGen's fingerprint (8-bar window, set of (16th position, pitch), same when Jaccard ≥ 0.6). Lost = present in an earlier set, and in the newest set either missing, switched off (itself or a group above it), emptied of notes, or (ideas) not played on any switched-on track. |
| D10 | **No new feature flag for the UI.** It appears only when two sets exist; the kill path is the queue (rows fail, the column shows the failure line). |
| D11 | **Different Live versions are compared, not refused** (this PRP only reads). Live 12 renamed `MasterTrack` → `MainTrack`; read either. Parameters present on one side only are suppressed when the majors differ. |

## Owner decisions needed

1. **Where the block sits.** `ASSUMED:` under the metric tiles, above "Your score" (existing elements keep
   their order and look; they move down by the block's height). Alternative: after the notes box.
2. **Read on first compare only, or also right after an analysis that had a set?** `ASSUMED:` first compare
   only (the brief's preference). Cost of that choice: a free-tier set that was never compared within 30
   days is purged by `sweep_retention` and can then never be compared. One line in
   `tasks_dramatiq.analyze_audio_job` (next to the `enqueue_prepare` hook) would close the gap.
3. **Coach sees the diff.** `ASSUMED:` built (Task 9) but flag `coach_project_changes` seeded `false`;
   turn it on after reading a few real diffs.
4. **Lost view depth.** `ASSUMED:` the newest 12 versions that have a set.

## All Needed Context

### Documentation & References

```yaml
# Code being ported (outside this repo — copy logic, never import)
- file: C:\claude-workspace\TranceFinisher\tools\als_diff.py
  why: sig(t) = (t.tag, plugin(t), tuple(devices(t))); SequenceMatcher(autojunk=False); "equal" or
       same-length "replace" opcodes are pairs, everything else is lost/new; fader test abs(vx-vy) > 1e-4
       on Mixer/Volume/Manual, shown as 20*log10(max(v,1e-9)). NOTE: it calls is_on(x) without the root,
       so parent groups are NOT in its on/off line; alslib.is_on(track, root) is the version to port.
- file: C:\claude-workspace\TranceFinisher\tools\alslib.py
  why: is_on (walks TrackGroupId up the groups), group_of, devices (UserName or tag), plugin (first
       PlugName), unroll. Already ported except is_on/group_of/devices/plugin: see alsxml.py below.
- file: C:\Users\badmin\projects\TranceGen\server\hum2trance\ableton\devices.py
  why: PLACEHOLDER = 0.1234567687; NATIVE_NAMES; RACKS; MAX_DEVICES; SKIP (non-parameter children);
       _params (recursive: every element with a Manual value, by path); _plugin_params (ParameterList,
       placeholder skipped); _macros; _device (rack branches: Branches/*/DeviceChain/*/Devices, path
       "<i>/Branches.<b>/<j>"); _same (bool exact, float 1e-6 relative); _track_pairs; diff_snapshots.
- file: C:\Users\badmin\projects\TranceGen\server\hum2trance\ableton\ideas.py
  why: WINDOW_BARS = 8, SAME = 0.6, fingerprint = frozenset((round(beat*4), pitch)), jaccard,
       best_transposition (-12..+12), find_ideas (merge windows >= SAME, mark transposed variants), describe.
- file: C:\Users\badmin\projects\TranceGen\server\hum2trance\ableton\catalog.py   # L163-208, L342-361
  why: idea_registry (every distinct base idea across versions, oldest first, with present_in) and
       merge_suggestions (ideas not present in the best version). Port the registry; drop the scoring,
       the "best version" pick (ours is simply the newest with a set) and bring_in (we never write).
- file: C:\Users\badmin\projects\TranceGen\server\hum2trance\ableton\history.py   # diff(), L148-199
  why: note-level diff by multiset of (beat, dur, pitch, vel) — NOT ported (counts only here); read it
       to see why: the follow-up "which notes" view would start from it.
- file: C:\Users\badmin\projects\TranceGen\server\hum2trance\ableton\read.py      # L285-322, L324-372
  why: _master tries MasterTrack then MainTrack; effective mute walk with a `seen` set (cycle-safe).
- file: C:\Users\badmin\projects\TranceGen\server\tests\test_devices.py + test_history.py + als_builder
  why: test shapes to mirror (one changed knob → exactly one change; added/removed/switched device).

# This repo
- file: components/analysis/src/audio_analysis/arrange/alsxml.py
  why: EXISTS in the working tree (untracked, 245 lines) — the export PRP's port of alslib. Use its
       load (size-capped gzip read), creator, name, tracks (TRACK_KINDS incl. ReturnTrack), master, clips,
       is_off, unroll, val, AlsExportError. Do not copy any of it.
- file: PRPs/arrange-als-export.md                     # owns alsxml.py and the write side; see Overlap
- file: components/analysis/src/audio_analysis/als/als_parser.py   # D1: what NOT to reuse; _NATIVE_DEVICE_NAMES origin
- file: components/analysis/src/audio_analysis/phases/phase8_als.py
  why: the phase-8 data shape (untouched) and the isolation rationale (XML bombs) behind the size cap.
- file: components/analysis/src/audio_analysis/phases/phase1_universal.py   # L15-23, L372-378: the 7 bands
- file: components/worker/app/arrange_actor.py + arrange_lib/persist.py
  why: actor pattern: short tx to load + mark processing, slow work with no tx, short tx to store;
       object_store.resolve_local / cleanup_local; mark_*_failed helpers; `aa is None` guard.
- file: components/worker/app/runlog/hooks.py           # @on_give_up — add one for diff_als_versions
- file: components/worker/app/dramatiq_app.py           # L66-78 actor module imports
- file: components/worker/tests/test_actor_queues.py    # EXPECTED_QUEUES + the batch-off-ai tuple
- file: components/worker/tests/arrange/conftest.py + test_prepare_actor.py   # fake package + actor test shape
- file: components/worker/app/coach_actor.py (~L554) + coach_lib/context.py   # Task 9 injection point
- file: components/worker/app/feature_flags.py          # 60 s cached flag read (Task 9)
- file: components/shared/aimusic_shared/models_arrange.py + shared/tests/test_arrange_orm.py   # mirror pattern
- file: components/bff/src/Spectr.Bff/Endpoints/CompareEndpoints.cs
  why: the group to extend (`/compare`): owner + same-song check for two version ids, latest analysis per
       version, the normalized-pair idea used by compare notes.
- file: components/bff/src/Spectr.Bff/Support/FinalJsonMetrics.cs    # FindPhaseData/Num — reuse for bands
- file: components/bff/src/Spectr.Bff/Endpoints/ArrangeEndpoints.cs  # EnsurePrepAsync: get-or-create row, enqueue, terminalize on queue failure
- file: components/bff/src/Spectr.Bff/Endpoints/VersionEndpoints.cs  # UploadAls (~L638) + the direct-upload confirm (~L1039): the two places a set is attached; `Delete` (~L399)
- file: components/bff/src/Spectr.Data/ArrangeModelConfig.cs + Entities/ArrangePrep.cs + Migrations/20261124223643_AddArrange.cs
- file: components/bff/tests/Spectr.Bff.Tests/{CompareNotesTests,ArrangeMapTests,ArrangeTestKit,GuestGuardInventoryTests,TestSupport}.cs
- file: components/frontend-spectr-v2/src/features/song/ComparePanel.tsx   # the LIVE compare (rendered by QuickPlayer.tsx L263)
- file: components/frontend-spectr-v2/src/features/song/{SongConsole.tsx,song-helpers.ts,SongConsole.module.css}
- file: components/frontend-spectr-v2/src/features/arrange/api.ts          # query + mutation + polling pattern in a feature-local file
```

### Corrections to the brief (verified in code, 2026-12-02)

- `components/CompareDialog.tsx` is **orphaned** (nothing imports it). The live version compare is
  `features/song/ComparePanel.tsx` inside `QuickPlayer`. Build there. Do not touch or delete CompareDialog.
- TranceGen's "ideas the newest lost" lives in `catalog.py` + `ideas.py`, not `history.py`.
- `als_diff.py` prints whole before/after device lists; it has no "moved" detection. That is new here (D7).
- The stored set key is `audio/als/{versionId}/project.als` **or** `project.gz` (UploadAls keeps the
  extension). Always read `song_versions.als_file_path`, never build the key.

### Measured on the real sets (dev library, song "46", Live 11.3.11, 45 tracks)

| Pair | Result of the ported logic |
|---|---|
| `2d18d82c…` → `ca2a0e14…` | 45/45 tracks paired (all by Id); 34 tracks with note-count changes; `20-TRITON` switched; 37 setting changes (23 on EQ Eight; `BASS` Utility Mono on→off; `BASS` Limiter switched on); 2 of 24 plugins "settings changed"; no fader moves |
| `2d18d82c…` → `59073e3e…` (near-identical saves) | one line: `28-TRITON` 1749 → 1869 notes; 1 plugin "settings changed" |

Sizes: 1.7–1.8 MB gzip → 27–32 MB XML; parse 4–5 s; full device snapshot 254 devices / 8,181 settings /
869 KB JSON; 6 automation envelopes; master chain `Utility, Compressor, Limiter, EQ Eight ×2, Compressor ×2, plugin`.
Stored values seen: Compressor `Threshold=0.446` (linear, = −7.0 dB), Utility `Gain=1` (linear) beside
`LegacyGain=0`, Saturator `PreDrive=2.857` (dB), EQ Eight band `Gain=-7.31` (dB), sends `0.000316` (= off).

### Known Gotchas

```text
# Ableton set XML
- EffectiveName of an unnamed track starts with its position ("18-Polysix"); Live renumbers after any
  add/delete. Compare Name/UserName when either is non-empty; otherwise compare EffectiveName with a
  leading r"^\d+-" stripped. Otherwise every delete produces a wall of fake renames.
- Track Ids are small integers. Two unrelated projects uploaded as v1 and v2 share Ids by accident:
  an Id match counts only with the same tag AND (same stripped name OR same first plugin OR same
  device-class list). Track names repeat (two "sidechain pump" tracks in set 46): never key by name alone.
- Speaker Manual "true" = on. A track is audible only if every group above it is on (TrackGroupId, "-1"
  = none). Walk with a `seen` set.
- Mixer/Volume/Manual is linear gain (1.0 = 0 dB, 0.000316 = −70 dB = Live's "-inf"). dB = 20*log10(v).
  Treat v <= 0.00032 as "off", not as −70.
- A fader or setting with an automation envelope does not play its Manual value. Mark it; never hide it.
- Plugin state is hex text in PluginDesc/**/Buffer: opaque. Hash it (whitespace stripped), never parse it.
  ParameterList values equal to 0.1234567687 were never read by Live: skip.
- Racks: walk Branches/*/DeviceChain/*/Devices; a rack's own Devices child is not its chain.
- Live 12: LiveSet/MainTrack instead of MasterTrack. alsxml.master() only knows MasterTrack: look up both
  in the snapshot code (do not edit alsxml for it unless the export PRP has landed its Live-12 work).
- Session-view clips are not on the timeline: note counts come from arrangement clips only, enabled only,
  loops expanded (alsxml.unroll). A track with only session clips has 0 notes: say "no notes on the
  timeline", never "empty".
- alsxml.load raises AlsExportError with export wording; catch it and raise AlsDiffError with ours.
# This repo
- numpy<2 venv for all Python: $env:SPECTR_PYTHON='C:\Users\badmin\.venvs\spectr-worker\Scripts\python.exe'.
- ElementTree memory is ~10x the XML. Parse ONE set at a time: snapshot, drop the tree, then the next.
  Cap the unpacked XML at ALSDIFF_MAX_XML_BYTES = 150 MB (uploads are capped at 50 MB gzip).
- TimeLimitExceeded is a BaseException: the pending row needs an @on_give_up hook.
- EF: jsonb as string + HasColumnType; snake_case; write-path lookups TRACKED (one AsNoTracking makes the
  whole query no-tracking). Two FKs from one table to song_versions: name both constraints explicitly.
- A new mutating /api route is closed to guests by GuestGuard. Leave it closed; run GuestGuardInventoryTests.
- ComparePanel lives inside the song console, not inside ReportView: the `.rdx *` reset does not apply.
- hooks.ts is ~1,000 lines: put the new hooks in a feature-local file.
- IDistributedLock gained ForceReleaseAsync / IsHeldAsync: a new test fake must implement both.
```

## Overlap with other PRPs

- **PRPs/arrange-als-export.md** owns `audio_analysis/arrange/alsxml.py` (already in the tree) and all
  writing. This PRP imports it and adds **no** function to it, with one exception: an optional keyword
  `load(path, max_bytes=ALS_MAX_XML_BYTES)` so the diff can use a tighter cap (backwards compatible; the
  export keeps its default). That PRP's item 8 also wants `als_diff` as a *test helper* proving an export
  left tracks, devices and faders untouched: once this PRP lands, that helper is
  `alsdiff.diff_snapshots(snapshot_als(src), snapshot_als(out))` with an empty devices/levels result.
  **If this PRP is built first and alsxml.py is missing:** create it by porting only `load, creator, name,
  val, tracks, master, clips, clip_events, is_off, unroll` from alslib.py with the names and signatures
  shown in the export PRP, so the export build extends the same file.
- **PRPs/layer-map-from-the-ableton-set.md** (draft, same day) also reads the set per track and plans to
  add `load(max_bytes=)`, `is_on`, `group_name` and more to `alsxml.py`. Whichever of the two is built
  first adds `max_bytes`; the second finds it there. If `alsxml.is_on(track, root)` exists at build time,
  use it for the group walk in `snapshot.py` instead of a local copy. The two do not share storage: that
  PRP keeps its layer map inside the Arrange prep; this one keeps device/mixer snapshots in its own table.
- **PRPs/listen-v3-game-plan-comparison.md** (not started) plans `version_comparisons` and a
  `VersionCompareService` for metric deltas and plan adherence, filling a "DeltaCard". Nothing of it
  exists. This PRP stays out of that table and that name; its sound lines are computed on read from the
  two reports. If that PRP is built later it can replace the sound half and keep the project half.
- **PRPs/arrange-leave-with-a-plan.md** names "Did It Land? (compare v2 with the kept plan)" as a
  follow-up: a consumer of this diff, not part of it.
- **PRPs/analysis-data-contract.md** documents phase 8; unchanged here. Add one line there for the new
  endpoints only if that document is being maintained at build time.
- Archive (`2026-04-26_stems-ableton-integration*`, `2026-09-14_song-page-console-*`,
  `2026-04-24_gap-12-version-history`, `stories/5-6-als-project-panel…`): none plans a set-to-set diff.

## Data models

```python
# audio_analysis.alsdiff  (public API — the worker calls only these)
SNAPSHOT_VERSION = 1
DIFF_VERSION = 1
class AlsDiffError(ValueError): ...     # str(exc) is the user-facing sentence; .code in
                                        # {"unreadable","too_large","file_gone"}
def snapshot_als(path: str) -> dict
def diff_snapshots(old: dict, new: dict, *, old_label: str, new_label: str) -> dict
def lost_parts(snapshots: list[tuple[str, dict]]) -> dict   # [(label "v2", snapshot)] oldest → newest
def changes_text(diff: dict, limit: int = 40) -> list[str]  # the same sentences, flat (coach, tests)
```

```jsonc
// snapshot (als_snapshots.snapshot) — snake_case, passed nowhere but the worker
{ "snapshot_version": 1, "live_version": "Ableton Live 11.3.11", "live_major": 11, "tempo": 144.0,
  "tracks": [ { "id": "13", "kind": "midi|audio|group|return|master", "name": "3-Imba Kick 53",
      "user_name": "", "key_name": "Imba Kick 53", "group_id": "21" | null, "on": true, "audible": true,
      "fader_db": -6.0 | null, "fader_automated": false, "pan": 0.0,
      "sends": [ { "return_id": "2", "db": -12.0 | null } ], "plugin": "TRITON" | "",
      "clips": 14, "clips_off": 2, "notes": 1024 | null, "bars": [1, 321] | null,
      "devices": [ { "id": "3", "cls": "Eq8", "display": "EQ Eight", "user_name": "", "on": true,
          "kind": "native|rack|plugin|max_for_live", "path": "1" | "0/Branches.0/2",
          "params": { "Bands.3/ParameterA/Gain": -2.1 } | null, "params_sha": "9f2c…",
          "blob_sha": "ab12…" | null, "automated": ["Bands.3/ParameterA/Gain"] } ],
      "ideas": [ { "bars": [32, 96], "notes": 24, "fp": [[0, 72], [4, 74]] } ] } ],
  "stats": { "xml_bytes": 32114400, "devices": 254, "params": 8181, "params_dropped": false } }

// diff (als_diffs.result, kind "pair") — served verbatim
{ "diff_version": 1, "from": "v4", "to": "v5", "live": ["Ableton Live 11.3.11", "Ableton Live 11.3.11"],
  "counts": { "tracks": 2, "devices": 3, "levels": 2, "notes": 34, "settings": 37, "tempo": 0 },
  "changes": [ { "group": "tracks|devices|levels|notes|settings|tempo",
      "kind": "track_added|track_removed|track_renamed|track_on|track_off|group_on|group_off|
               device_added|device_removed|device_moved|device_on|device_off|
               fader|send|notes|setting|settings_opaque|settings_more|tempo",
      "track": "Pad Bus", "track_id": "152", "device": "Compressor" | null,
      "old": -8.0 | null, "new": -6.0 | null, "unit": "dB|notes|bpm|raw" | null,
      "text": "Bass: fader −8.0 → −6.0 dB (+2.0)", "raw": false } ],
  "notes": [ "different_live_versions" | "params_dropped" ] }

// lost (als_diffs.result, kind "lost")
{ "diff_version": 1, "newest": "v5", "compared": ["v2", "v3", "v4"],
  "lost": [ { "kind": "track_gone|track_off|track_emptied|idea_gone", "track": "Pad Arp",
      "seen_in": ["v2", "v3"], "since": "v4", "notes": 412, "bars": [33, 40] | null,
      "text": "Pad Arp: in v2–v3 (412 notes). Not in the set since v4." } ] }
```

```csharp
// EF (canonical). Mirror both in components/shared/aimusic_shared/models_alsdiff.py (new file).
[Table("als_snapshots")]  // one per version; FK song_version_id → song_versions ON DELETE CASCADE, UNIQUE
Id, SongVersionId, Status (pending|processing|ready|failed), Error, ErrorCode, SnapshotVersion (int, 0),
Snapshot (jsonb, null), CreatedAt, UpdatedAt

[Table("als_diffs")]      // one per ordered pair, plus one "lost" row per newest version
Id, SongId (FK songs CASCADE), FromVersionId (FK song_versions CASCADE, fk_als_diffs_from),
ToVersionId (FK song_versions CASCADE, fk_als_diffs_to), Kind ("pair"|"lost"),
Status, Error, ErrorCode, DiffVersion (int, 0), Result (jsonb, null), CreatedAt, UpdatedAt
// UNIQUE (from_version_id, to_version_id, kind). A "lost" row has from_version_id == to_version_id
// (the newest version): CHECK ((kind = 'lost') = (from_version_id = to_version_id)). This avoids a
// nullable column and a partial unique index (which EF cannot scaffold).
```

```ts
// features/song/projectDiffTypes.ts — camelCase envelope, `project`/`lost` blobs verbatim in snake_case
interface SoundSide { bands: Record<string, number> | null; lufs: number | null; truePeakDb: number | null; stereoWidth: number | null }
interface ProjectCompareDto {
  fromVersionId: string; toVersionId: string; fromVersionNumber: number; toVersionNumber: number;
  sound: { from: SoundSide | null; to: SoundSide | null };
  availability: 'no_sets' | 'one_set' | 'not_started' | 'pending' | 'ready' | 'failed';
  missingSetVersions: number[];            // version numbers without a set (for the one-set line)
  error: string | null; errorCode: string | null;
  project: AlsDiffResult | null;
}
interface ProjectLostDto { availability: 'not_enough_sets' | 'not_started' | 'pending' | 'ready' | 'failed';
  newestVersionNumber: number | null; error: string | null; lost: AlsLostResult | null }
```

## Implementation Blueprint

### Desired tree (★ new)

```
components/analysis/src/audio_analysis/alsdiff/ ★
  __init__.py        # the five names above
  devices.py         # device reading: port of TranceGen devices.py (NATIVE_NAMES, RACKS, SKIP, _params, …)
  snapshot.py        # snapshot_als: tracks, mixer, notes, ideas; size cap; AlsDiffError
  align.py           # track pairs (3 passes) + device pairs/moves
  diff.py            # diff_snapshots, changes_text
  wording.py         # every sentence + PARAM_LABELS (units) — the only place user text is built
  lost.py            # ideas (port of ideas.py) + lost_parts (port of catalog.idea_registry)
components/analysis/tests/alsdiff/ ★
  als_builder.py     # tiny synthetic-set writer (Track/Device/Clip/Note → gzip XML), modelled on
                     #   TranceGen's tests/als_builder; if the export PRP's tests/arrange/als_fixture.py
                     #   exists, extend that instead of adding a second builder
  test_snapshot.py  test_align.py  test_diff.py  test_wording.py  test_lost.py
components/worker/app/als_diff_actor.py ★          # diff_als_versions(diff_id)
components/worker/app/als_diff_lib/persist.py ★    # load/mark/store helpers (short transactions)
components/worker/app/{dramatiq_app.py, runlog/hooks.py}       # import + give-up hook (new hunks only)
components/worker/tests/test_als_diff_actor.py ★ ; tests/test_actor_queues.py (+2 lines)
components/shared/aimusic_shared/models_alsdiff.py ★ ; shared/tests/test_alsdiff_orm.py ★
components/bff/src/Spectr.Data/Entities/{AlsSnapshot,AlsDiff}.cs ★ ; AlsDiffModelConfig.cs ★ ;
  AppDbContext.cs (2 DbSets + Configure call) ; Migrations/<ts>_AddAlsDiff.cs ★
components/bff/src/Spectr.Bff/Endpoints/ProjectDiffEndpoints.cs ★   # 4 routes under /compare
components/bff/src/Spectr.Bff/Services/AlsDiffService.cs ★           # ensure rows, enqueue, invalidate
components/bff/src/Spectr.Bff/Support/FinalJsonBands.cs ★ ; DTOs/ProjectDiffDtos.cs ★
components/bff/src/Spectr.Bff/Services/DramatiqTasks.cs (+1 name) ; Endpoints/VersionEndpoints.cs (2 invalidation calls)
components/bff/tests/Spectr.Bff.Tests/ProjectDiffTests.cs ★
components/frontend-spectr-v2/src/features/song/
  ProjectChanges.tsx ★ (+ ProjectChanges.module.css ★)   # the two columns, all states
  LostParts.tsx ★                                         # "From earlier versions"
  projectDiffApi.ts ★  projectDiffTypes.ts ★  projectDiffHelpers.ts ★ (soundLines, groupChanges)
  ComparePanel.tsx (+1 element)  SongConsole.tsx (+1 element)
  __tests__/{project-changes.test.tsx, project-diff-helpers.test.ts, lost-parts.test.tsx} ★
CLAUDE.md   # BFF key routes: the four routes; worker roster: diff_als_versions on `arrange`
```

### Ordered tasks

**1. `alsdiff/devices.py` + `snapshot.py` + `wording.PARAM_LABELS`.**
Port the reading half of TranceGen `devices.py` (`_value, _manual, _target, _params, _on, _plugin_name,
_plugin_params, _macros, _device`, constants `PLACEHOLDER, NATIVE_NAMES, RACKS, MAX_DEVICES, SKIP`) to
plain dicts. Drop `calibrate/save_map/load_map` and the CLI. Additions: the device `Id` attribute,
`params_sha` (SHA-1 of the sorted `path=value` lines), `blob_sha` (plugins: SHA-1 over every `Buffer`
text under the device, whitespace removed), `automated` (params whose `AutomationTarget@Id` is the
`PointeeId` of an envelope on that track).
```python
def snapshot_als(path):
    try: root = alsxml.load(path, max_bytes=ALSDIFF_MAX_XML_BYTES)
    except FileNotFoundError: raise AlsDiffError("…is no longer stored…", code="file_gone")
    except alsxml.AlsExportError as e: raise AlsDiffError(too_large or unreadable sentence, code=…)
    live = root.find("LiveSet"); master = live.find("MasterTrack") or live.find("MainTrack")
    by_id = {t.attrib["Id"]: t for t in alsxml.tracks(root)}          # midi, audio, group, return
    for t in alsxml.tracks(root) + [master]:
        on = Speaker/Manual == "true"; audible = on and every group above is on (seen-set walk)
        v = float(Mixer/Volume/Manual); fader_db = None if v <= 0.00032 else round(20*log10(v), 2)
        sends = [(holder index → the return track at that index).id, db] for Mixer/Sends/TrackSendHolder
        notes = None
        if t.tag == "MidiTrack":
            try: all_notes = [n for c in alsxml.clips(t) if not alsxml.is_off(c) for n in alsxml.unroll(c)]
            except Exception: all_notes = None            # unknown shape (older Live): never guess
            notes = len(all_notes) if all_notes is not None else None
            ideas = lost.find_ideas(all_notes) if all_notes else []
        devices = walk DeviceChain/DeviceChain/Devices in order (racks recursive)
    if len(json.dumps(snap)) > MAX_SNAPSHOT_BYTES (3 MB): set every device.params = None,
        stats.params_dropped = True      # params_sha stays, so "settings changed" still works
    return snap
```
`PARAM_LABELS` (verified against stored values on the dev sets; each row must be eyeballed against Live's
own display in the owner check before it ships, otherwise delete the row and let it fall to raw):

| Class | Path | Label | Shown as |
|---|---|---|---|
| Eq8 | `Bands.{n}/ParameterA/Gain` | band {n+1} gain | dB, 1 decimal |
| Eq8 | `Bands.{n}/ParameterA/Freq` | band {n+1} frequency | Hz, rounded |
| Eq8 | `Bands.{n}/ParameterA/IsOn` | band {n+1} | on / off |
| Compressor2, GlueCompressor | `Threshold` | Threshold | 20·log10(v) dB |
| Compressor2 | `Ratio` | Ratio | "4 : 1" |
| StereoGain | `Gain` | Gain | 20·log10(v) dB |
| StereoGain | `Mono`, `BassMono` | Mono, Bass mono | on / off |
| Saturator | `PreDrive` / `PostDrive` | Drive / Output | dB |
| any | `DryWet` | Dry/Wet | percent |

**2. `alsdiff/align.py`.**
```python
def sig(t):        return (t["kind"], t["plugin"], tuple(d["cls"] for d in t["devices"] if "/" not in d["path"]))
def corroborated(a, b):
    return a["kind"] == b["kind"] and (a["key_name"] == b["key_name"] or (a["plugin"] and a["plugin"] == b["plugin"])
                                       or sig(a)[2] == sig(b)[2])
def pair_tracks(old, new):
    # pass 1: same Id AND corroborated (survives device changes next to an added track, which the
    #         signature method reports as lost + new)
    # pass 2: difflib.SequenceMatcher(a=[sig…], b=[sig…], autojunk=False) over the leftovers in set order;
    #         "equal" and same-length "replace" runs are pairs (als_diff.py L23-29)
    # pass 3: leftovers with the same kind and the same non-empty key_name, in order
    # returns pairs, removed, added          (master pairs with master)
def pair_devices(old_chain, new_chain):       # one chain = the track's own, or one rack branch
    # match by (cls, id); if fewer than half match, fall back to SequenceMatcher on (cls, plugin, user_name)
    # moved = matched devices not in the longest increasing subsequence of their old positions
    # returns matched, removed, added, moved   (each moved carries old/new neighbour names for the sentence)
```

**3. `alsdiff/diff.py` + `wording.py`.** Per pair, emit in this order: track_on/off (own switch only; a
group switch is one `group_on/off` line with the count of tracks inside and suppresses its children's
lines), rename (gotcha rule), devices (added / removed / moved / switched), levels (fader when
|Δ| ≥ `FADER_MIN_DB = 0.1`; send when |Δ| ≥ 0.5 or off↔on; pan is not reported), notes (only when both
counts are known and differ), settings. Settings per matched device: `params` on both sides → per-path
compare with `_same` (bool exact; float `abs(a-b) <= 1e-6*max(1,|a|,|b|)`); labelled paths become
`setting` lines with units, the rest `setting` with `raw: true`; at most 6 lines per device, then one
`settings_more`. `params` dropped on either side → compare `params_sha` → one `settings_opaque` line.
Plugins: `blob_sha` differs → `settings_opaque`. `live_major` differs → ignore paths present on one side
only and add note `different_live_versions`. Removed/added tracks carry kind, group name, note count and
first plugin, as `als_diff.py` prints them. `changes_text` returns the `text` fields, tracks first.
All numbers use a real minus sign "−" and one decimal for dB; `wording.py` is the only module with words.

**4. `alsdiff/lost.py`.** Port `ideas.py` (`WINDOW_BARS = 8`, `SAME = 0.6`, `fingerprint`, `jaccard`,
`best_transposition`, `find_ideas` keeping only ideas with `variant_of is None`, capped at 12 per track).
```python
def lost_parts(snapshots):                       # [(label, snap)] oldest → newest
    newest_label, newest = snapshots[-1]
    # tracks: chain pair_tracks(old_i, newest) for each older snapshot; a track of old_i is lost when it is
    #   unpaired (track_gone), paired but newest["audible"] is False while it was audible (track_off), or
    #   paired with notes >= 16 before and 0 now (track_emptied). Merge the same lost track across versions
    #   by its pairing between consecutive older snapshots → seen_in; since = first label after seen_in.
    # ideas: registry over all older snapshots, audible MIDI tracks only (catalog.idea_registry);
    #   lost when no idea on any audible track of `newest` has jaccard >= SAME. Skip ideas whose track is
    #   already listed as track_gone/off/emptied (one row per loss).
    # sort: track_gone, track_off, track_emptied, idea_gone; cap 40 rows.
```

**5. Analysis tests** (`tests/alsdiff/`, synthetic sets from `als_builder.py`; every XML element the code
reads must exist in the builder output — derive the minimal shape from one real set in `data/audio/als/`).
- snapshot: expected-use (2 MIDI + 1 audio + 1 group + 1 return + master; a looped clip counts unrolled
  notes; a switched-off clip is not counted; a rack's inner devices appear with `Branches` paths);
  edge (silent fader → `fader_db` None; `MainTrack` instead of `MasterTrack`; a track with no devices;
  3 MB cap drops params and sets the flag); failure (not gzip → `unreadable`; missing file → `file_gone`;
  over the byte cap → `too_large`).
- align: delete a middle track → 1 removed, 0 renames; unrelated set with coinciding Ids → not paired by
  Id; device chain changed beside an added track → still paired; two tracks with the same name.
- diff: one fixture pair per change kind with the exact `text`; `diff(a, a)` empty; moved device = one
  line; plugin blob change = `settings_opaque`; placeholder parameter ignored; different majors;
  unknown note count on one side → no notes line.
- lost: part in v1+v2, gone in v3 → one row "in v1–v2 … since v3"; switched off via its group; idea moved
  to another track and still playing → not lost; single snapshot → empty; nothing lost.

**6. DB.** Entities + `AlsDiffModelConfig` (cascades, the unique index, both CHECKs, defaults as in
`ArrangeModelConfig`), migration `AddAlsDiff` (two tables; no raw SQL needed), mirror `models_alsdiff.py`,
ORM test (round-trip one row each; assert the unique + CHECK constraints exist).

**7. Worker.** `als_diff_actor.py`:
```python
@dramatiq.actor(actor_name="diff_als_versions", queue_name="arrange", max_retries=1, time_limit=300_000)
def diff_als_versions(diff_id: str) -> None:
    job = persist.load_and_mark_processing(did)   # row + ordered [(version_id, number, als_file_path)]:
                                                  #   pair → from, to; lost → the song's versions with a set,
                                                  #   number <= newest, newest 12. None → log + return
    if alsdiff is None: persist.mark_failed(did, "Project compare is not installed on this worker.", "error")
    snaps = []
    for v in job.versions:                        # ONE set in memory at a time
        snap = persist.ready_snapshot(v.id, alsdiff.SNAPSHOT_VERSION)       # cached → no file access
        if snap is None:
            path, fetched = object_store.resolve_local(v.als_file_path, LOCAL_ROOT)
            try: snap = alsdiff.snapshot_als(path)  # missing file → AlsDiffError(code="file_gone")
            finally: object_store.cleanup_local(fetched)
            persist.store_snapshot(v.id, snap)
        snaps.append((f"v{v.number}", snap))
    result = alsdiff.diff_snapshots(snaps[0][1], snaps[1][1], old_label=…, new_label=…) if job.kind == "pair" \
             else alsdiff.lost_parts(snaps)
    persist.store_result(did, result)
    except alsdiff.AlsDiffError as exc: mark_failed(did, sentence naming the version, exc.code)
    except Exception: logger.exception(...); mark_failed(did, "Couldn't compare these sets.", "error")
```
In the lost job a version whose file is gone and has no snapshot is skipped (listed in `compared` minus
it); only the newest one being unreadable fails the row. Give-up hook `@on_give_up("diff_als_versions")`
→ `mark_failed(…, "Reading the sets took too long.", "timeout")`. Add the actor to `EXPECTED_QUEUES`
(`"arrange"`) and to the batch tuple in `test_batch_dsp_actors_stay_off_the_ai_lane`.
Tests (mirror `tests/arrange/test_prepare_actor.py`, fake `alsdiff` module): pair happy path stores
snapshots + result; second run with ready snapshots never calls `snapshot_als`; `file_gone` on one side
with a cached snapshot still succeeds; `AlsDiffError` → failed row with code; unknown row id → no-op;
hook marks failed.

**8. BFF.** `ProjectDiffEndpoints.cs`, mapped inside the existing `/compare` group:
- `GET /api/compare/project?versionA=&versionB=` — owner + same-song check (as `Compare`); order the two
  by `VersionNumber` → from/to; `sound` from each version's newest analysis via `FinalJsonBands.Read`
  (phase-1 `bands`, `lufs`, `true_peak_db`, `stereo_width`; null side when not analyzed); availability
  from `AlsFilePath` on both + the `als_diffs` row. Never enqueues. A `pending`/`processing` row older
  than 5 minutes is reported `failed` ("Reading the sets took too long.") so the page can retry.
- `POST /api/compare/project?versionA=&versionB=` — same checks; 409 `project_diff_needs_two_sets` unless
  both have a set; `AlsDiffService.EnsureAsync`: existing ready/pending row → return it; failed or stale →
  reset to pending and enqueue; new → insert (catch the unique violation and re-read, as `EnsurePrepAsync`)
  and enqueue `diff_als_versions [id]` on `DramatiqQueues.Arrange`; enqueue failure → mark failed and
  return 503 with the shared error envelope. Closed to guests (no marker).
- `GET` / `POST /api/compare/project/lost?songId=` — owner check; newest = highest-numbered version with a
  set; `not_enough_sets` under two; row key (from = to = newest, kind `lost`).
- `AlsDiffService.InvalidateVersionAsync(versionId, songId)`: `ExecuteDeleteAsync` the version's
  `als_snapshots` row, every `als_diffs` row with that from/to, and every `lost` row of the song. Call it
  from `UploadAls`, from the direct-upload confirm (~L1039) and from the version `Delete` handler (~L399; lost rows only; the
  FK cascade removes the rest). A new version needs no call: the lost key moves to the new newest.
- No stored files are added, so storage deletion paths are unchanged; rows go by FK cascade on version,
  song and account deletion (assert it). The account data export stays as is (derived data).
- Tests (`ProjectDiffTests.cs`, fake queue from `ArrangeTestKit`/`TestSupport`): each availability value;
  foreign version → 404; two songs → 400; POST as guest → blocked; POST twice → one row, one enqueue;
  queue down → 503 + failed row; stale pending → failed on GET, reset on POST; re-upload invalidates;
  deleting a version removes its rows; `sound` from two seeded `final_json` blobs (seeded jobs need `Tier`).

**9. Coach (behind `coach_project_changes`, seeded `'false'` by an idempotent `INSERT … ON CONFLICT DO
NOTHING` in the same migration).** In `coach_actor` Phase B, when the flag is on and the analysis's
version has a ready pair row from the previous version that has a set: pass
`project_changes=alsdiff.changes_text(result, 40)` and the two labels into `build_context_bundle`, which
adds `"project_changes": {"from": "v4", "to": "v5", "lines": […]}`. Add one paragraph to the coach system
prompt: these lines list what changed in the user's Ableton project; they sit beside the measured
changes; never state that one caused the other; you may say which are worth checking by ear. Never
enqueue a diff from the coach path (read what exists). Tests: bundle has the block when given, omits it
when not; flag off → actor never queries `als_diffs`.

**10. Frontend.**
- `projectDiffApi.ts`: `useProjectCompare(a, b)` (query; `refetchInterval` 1500 ms while `pending`),
  `useStartProjectCompare()` (mutation, invalidates the query), same pair for lost. `ProjectChanges`
  fires the POST once per pair when availability is `not_started` and the user is not a guest
  (a ref keyed by the pair prevents a second POST; a `failed` row is only retried by **Try again**).
- `projectDiffHelpers.ts` (pure, unit-tested): `soundLines(from, to)` with the thresholds and band labels
  from "What"; `groupChanges(changes)` → ordered groups with the 8-line fold; `rawOnly(changes)`.
- `ProjectChanges.tsx`: two columns in a CSS grid (one column under 640 px), sub-labels "In the sound ·
  measured from the two mixes" and "In the project · read from the two Ableton sets", the footer line.
  It renders `change.text` as given (no client-side sentence building for project lines).
- `ComparePanel.tsx`: one element after the tiles `</div>`:
  `<ProjectChanges song={song} slotA={slotA} slotB={slotB} />`. Nothing else in that file changes.
- `LostParts.tsx` in `SongConsole.tsx` under the version list, rendered when
  `song.versions.filter(v => v.alsFilePath).length >= 2`.
- Tests: every row of the state table with its exact words; guest → no POST; older→newer heading when
  slot A holds the older version; fold/unfold; raw values hidden until asked; `soundLines` thresholds
  (0.9 dB → nothing, 1.0 dB → line, missing bands → no crash); lost view states.

**11. Real-set check + docs.** Script `output/alsdiff/<date>_real-sets/check.py` (reads the three dev sets
in place, prints snapshot stats, the pair diffs and the lost view, writes them as JSON beside it). Compare
with the "Measured" table above. Then the owner check (Validation level 4). CLAUDE.md: the four routes and
the actor line. Move this PRP to `PRPs/archive/`.

### Integration Points

```yaml
DATABASE: migration AddAlsDiff (als_snapshots, als_diffs, flag seed coach_project_changes='false')
QUEUE:    diff_als_versions on `arrange` (existing pool; no compose or launcher change)
ROUTES:   GET+POST /api/compare/project ; GET+POST /api/compare/project/lost   (group in CompareEndpoints.cs)
CONFIG:   none new. Constants in code: ALSDIFF_MAX_XML_BYTES=150 MB, MAX_SNAPSHOT_BYTES=3 MB,
          FADER_MIN_DB=0.1, WINDOW_BARS=8, SAME=0.6, LOST_MAX_VERSIONS=12, pending-stale 5 min
GUESTS:   GETs readable (owner-scoped as everywhere); POSTs closed (default GuestGuard). No AllowGuest.
COST:     ~5 s CPU per set once, ~0.3 s per diff, no LLM, no credits. Row sizes: snapshot up to 3 MB jsonb
          (869 KB measured, TOAST-compressed), result a few KB to ~100 KB.
```

## Privacy

Track names, device names and plugin names come from the user's own set. They are stored in the user's
own rows (cascade-deleted with the version, song or account) and served only through owner-scoped
endpoints. With Task 9 switched on they go to the same model, in the same request, as the rest of that
user's report (which already carries phase-8 track and device names); nothing is sent anywhere new and
nothing crosses users. File paths inside the set (sample locations, which can hold a Windows user name)
are never read into the snapshot: the snapshot code takes names and numbers only. Add a test that a
`FileRef/Path` value from the fixture appears nowhere in the snapshot JSON.

## Validation Loop

```powershell
$py = 'C:\Users\badmin\.venvs\spectr-worker\Scripts\python.exe'
# Level 1 — style
& $py -m ruff check components/analysis/src/audio_analysis/alsdiff components/worker/app components/shared
# Level 2 — units
& $py -m pytest -q components/analysis/tests/alsdiff
& $py -m pytest -q components/analysis/tests/test_pipeline.py            # goldens untouched
& $py -m pytest -q components/worker/tests/test_als_diff_actor.py components/worker/tests/test_actor_queues.py components/worker/tests/test_coach_context.py
& $py -m pytest -q components/shared/tests/test_alsdiff_orm.py
cd components/bff; dotnet build; dotnet test --filter "FullyQualifiedName~ProjectDiff|FullyQualifiedName~CompareNotes|FullyQualifiedName~GuestGuard"
dotnet ef database update --project src/Spectr.Data --startup-project src/Spectr.Bff
cd ../frontend-spectr-v2; npx tsc -b; npm run lint
npx vitest run src/features/song/__tests__/project-changes.test.tsx src/features/song/__tests__/project-diff-helpers.test.ts src/features/song/__tests__/lost-parts.test.tsx src/features/song/__tests__/song-console.test.tsx
# dev loop between tasks, checkpoint at the end
cd ../..; $env:SPECTR_PYTHON = $py; ./scripts/test-changed.ps1; ./scripts/test-changed.ps1 -Full
# Level 3 — real sets
& $py output/alsdiff/<date>_real-sets/check.py
```

**Level 3, live pass:** start the stack per `docs/STARTUP.md`, open song "46", put two versions that have
sets in A and B: "Reading both sets…" then the lists; reload → instant; re-upload a set on one version →
the block reads again; pick a version without a set → the one calm line.

**Level 4, owner check by eye (required before "done"):**
- `data/audio/als/2d18d82c…/project.als` → `…/ca2a0e14…/project.als`: the BASS Utility, BASS Limiter and
  EQ Eight lines match what Live shows when both sets are opened; the note counts match the clips.
- A pair where the owner knows a track was deleted mid-set (the "18-Polysix → 14-Polysix" case that
  `als_diff.py` was written for, under `D:\OneDrive\Music\Projects`): removed is reported, no rename wall.
- `46-1-14_47_16_12.als` → `46-1-14_47_16_13.als` (the TranceFinisher rearrangement): notes may differ,
  devices and levels must be empty.
- Each `PARAM_LABELS` row against Live's own readout on one device (Utility Gain and Compressor Threshold
  above all). Delete any row that doesn't match.
- One Live 10 set and, if available, one Live 12 set: it reads or fails with the plain sentence.
Record the outcome in a "Post-execution" note at the end of this file.

## Final checklist

- [ ] Every state in the "What" table renders the exact words; guests never trigger a read.
- [ ] `diff(a, a)` empty; one fixture per change kind; real-set numbers match the Measured table.
- [ ] No file in `audio_analysis/als/`, `phases/`, `pipeline.py` or `arrange/` changed except the optional
      `max_bytes` keyword on `alsxml.load`.
- [ ] Rows cascade on version / song / account deletion; re-upload invalidates.
- [ ] `test_actor_queues.py` lists the actor on `arrange`; give-up hook covered.
- [ ] Existing compare tiles, score inputs, notes and their tests untouched.
- [ ] `./scripts/test-changed.ps1 -Full` green; owner check recorded; CLAUDE.md updated.

## Anti-patterns

- Don't diff `final_json` phase-8 data or `als_project_json`; they cannot carry the facts (D1).
- Don't add a parse to the upload or analysis path, and don't make this a pipeline phase.
- Don't write, copy or "repair" a set anywhere in this PRP. No `alsxml.save` call.
- Don't say or imply cause: no "because", "caused", "due to", "fixed", "broke" in any sentence, and no
  colouring of project lines as good or bad. No score, grade or count badge that reads as a rating.
- Don't report what wasn't read: unknown note counts, dropped params and one-sided parameters stay silent
  or say "settings changed".
- Don't key anything by track name alone; don't trust a bare Id match.
- Don't show raw stored values with a unit that hasn't been verified in Live.
- Don't put the actor on `ai`, `coach`, `maintenance` or an analysis queue.
- Don't send file paths from the set to the model or to the browser.
- Don't parse two sets at once, and don't raise the XML cap to make a failing set pass.

## Out of scope (on purpose)

- Any write path: bringing a lost part back, exporting, "revert this change".
- Which notes changed (TranceGen `history.diff` note multisets), clip-by-clip or bar-by-bar views.
- Automation curve changes (only "this fader/setting is automated" is flagged), tempo maps, locators,
  clip colours, pan, routing targets, sidechain sources, solo state, session-view clips.
- Reading meaning into chains ("the same part reaches one reverb twice", "saturation after an EQ cut"):
  those are rules over ONE snapshot. The snapshot stored here is the input such rules would need; they
  belong to a later PRP in the rule engine with `data_tier = project_midi`.
- Linking a specific project change to a specific measured change (attribution).
- Other DAWs; sets attached to references; anonymous uploads (no versions).
- Fixing `als_parser`'s dB formula or its note counting; replacing the orphaned `CompareDialog`.
- A snapshot on upload (owner decision 2) and a backfill for existing versions (read on demand instead).

## Risks

- **Wording trust.** A wrong unit or a fake rename costs more than a missing line. The verified-unit
  table, the raw fold and the owner check are the guard; nothing ships on tests alone.
- **Other people's sets.** Proven on one producer's Live 11 sets. Live 10/12, Max devices, huge racks and
  frozen tracks will produce more "settings changed" and raw lines than values. That degrades honestly.
- **Memory on the `arrange` pool.** A 150 MB XML is roughly 1.5 GB in ElementTree. If prod's
  `worker-arrange` has less headroom, lower the cap; do not move the actor.
- **Raw-file cleanup** (owner decision 2) silently removes the feature for old free-tier versions.

## Confidence

**7/10** for one-pass success. The logic is a port of two working tools, measured here on three real
sets, and the layers all have a close pattern to copy (Arrange prep actor, compare endpoints, feature-
local hooks). The points are lost on: the synthetic set builder having to match Live's XML closely
enough to mean something, device-move detection being new code, unit labels that only the owner can
confirm in Live, and the lost view's cross-version merging, which is the least-specified part.

## Coordination note (2026-12-02)

- `alsxml.py` is another session's untracked file. Read it as it is at build time; the only edit allowed
  from here is the `max_bytes` keyword on `load`.
- `app/runlog/hooks.py`, `app/dramatiq_app.py` and `tests/arrange/test_hooks_and_wiring.py` carry
  uncommitted edits from other sessions: add new hunks, never reformat.
- `ComparePanel.tsx` and `SongConsole.tsx` are not in anyone's uncommitted set today; re-check with
  `git status` before editing. When committing, stage only this PRP's own paths (never `git add -A`).
