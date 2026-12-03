name: "Fix the existing problems found on 2026-12-02"
description: |
  Four independent repairs to things that are wrong today, found while researching the 2026-12-02 batch of
  plans. None adds a feature. A: deleting one version leaves its stems, Ableton set and reference file in
  storage. B: CLAUDE.md states three things that are not true. C: Ableton fader levels are converted to dB
  with a wrong formula, and a rule plus three AI prompts were written around the wrong numbers. D: the
  genre-profile comparison in phase 6 silently never loads its profile. Each part ships on its own.

---

**Status: DRAFT, written 2026-12-02. Not approved for build. Run AFTER the work in flight** (two other
sessions are editing this tree; see "Before you start").

A fifth problem from the same research, an unmastered mix being judged as a master, is NOT here: it is the
whole of `PRPs/export-check-mix-or-master.md`.

## Goal

After this PRP: deleting a version removes every file that belonged to it; CLAUDE.md no longer misleads the
next session; a fader at 0 dB reads 0 dB everywhere it is used; and phase 6 either compares against a genre
profile correctly or says plainly that it has none. No user-visible feature is added and no existing
analysis is rewritten.

## Why

- **A is a broken promise.** The user pressed delete; their stems and project file are still in the
  bucket. It also grows storage for nothing.
- **B costs every future session.** CLAUDE.md is read as truth. Each wrong line sends an agent to code
  that is not there.
- **C puts wrong numbers in front of the AI.** With the current formula a fader at unity reads +20 dB.
- **D is silent.** All 33 saved phase-6 results reported on 2026-12-02 have `gaps: {}` and nothing says why.

## Before you start (other work is in flight)

1. `git status` and `git log -5`. Line numbers below are from 2026-12-02 and will have moved.
   Re-find each site by the quoted text, not the number.
2. These files had another session's uncommitted edits on 2026-12-02: `CLAUDE.md`,
   `components/bff/src/Spectr.Bff/Endpoints/SongEndpoints.cs`, and many under `features/arrange/` and
   `audio_analysis/arrange/`. If they are still uncommitted, stop and ask the owner before touching them.
3. Re-verify every "Verified" line below against the code as it is that day. If a problem is already
   fixed (two drafts overlap, see "Overlap"), mark the part done and skip it.

## Part A — single-version delete leaves files behind

**Verified 2026-12-02.** `VersionEndpoints.Delete` (`MapDelete("/{versionId:guid}", Delete)`, ~line 399)
deletes `row.FilePath` plus the Arrange render keys and nothing else. Song deletion does it properly:
`SongEndpoints.cs` ~lines 270-280 adds `v.AlsFilePath`, `v.ReferencePath` and
`ExtractStemKeys(v.StemPathsRaw, v.StemPaths)` to `blobKeys`.

```yaml
Task A1 — one place that knows a version's files
CREATE components/bff/src/Spectr.Bff/Services/VersionBlobKeys.cs:
  - static IEnumerable<string> For(SongVersion v)   # FilePath, AlsFilePath, ReferencePath, stem keys
  - MOVE ExtractStemKeys out of SongEndpoints into it (keep a forwarding call so SongEndpoints is a
    two-line change); behaviour for song deletion must be byte-identical.
Task A2 — use it in VersionEndpoints.Delete
  - Collect VersionBlobKeys.For(row) BEFORE db.SongVersions.Remove(row) (same reason the render keys are
    collected first), then delete each with storage.DeleteUnlessSharedAsync (demo assets under audio/demo/
    are shared and must survive — see CLAUDE.md "Shared demo assets").
  - Keep best-effort try/catch per key; the row delete must not fail because a blob is already gone.
Task A3 — the other deleters
  - Read the account-deletion path (worker `delete_account_data`, and the BFF side that enqueues it) and
    the retention sweep. Confirm each collects the same set; route any that does not through the same
    list (Python side: a matching helper beside `is_shared_key` in retention_actor.py).
Task A4 — existing orphans (report only)
  - A read-only script under scripts/ that lists storage keys under audio/stems/ and the .als prefix whose
    version id no longer exists. Print counts and total bytes. Do NOT delete; the owner decides.
```
Tests (`components/bff/tests/Spectr.Bff.Tests/VersionDeleteFilesTests.cs`): a version with mix + set +
reference + three stems, deleted → all six keys gone; a seeded demo version → shared keys still present;
a version whose stem blob is already missing → 204, other keys gone; another user's version → 404 and
nothing deleted. `ReferencePath` is a legacy column (live references are user-level `reference_tracks`
rows, which a version delete must NOT remove): assert a library reference survives.

## Part B — CLAUDE.md corrections

**Verified 2026-12-02** by grep:

| CLAUDE.md says | Truth | Change |
|---|---|---|
| "song detail (… + CompareDialog version-delta)" (frontend Purpose line) | `components/CompareDialog.tsx` is imported by nothing. The live compare is reported as `features/song/ComparePanel.tsx` inside `QuickPlayer`, backed by `GET /api/compare` — confirm, then name it. | Reword. |
| "**Demucs pre-loaded at worker startup**, not per-task." (worker gotchas) | Nothing in `components/worker/app` loads Demucs. `worker/Dockerfile` says "No [ml] extra — torch/demucs stay out". Demucs exists only as the optional `[ml]` extra of the analysis package. | Replace with what is true; also re-read "concurrency=1 always: Demucs is memory-heavy" and the Dockerfile/Procfile comments that give Demucs as the reason, and restate the real reason (librosa/analysis memory profile). |
| "Render v2 + hearing the change (PRPs/archive/2026-12-02_arrange-trust-and-hear-the-change.md)" | On 2026-12-02 the file was still at `PRPs/arrange-trust-and-hear-the-change.md`. | Point at wherever it is on the day. |

Also sweep for the same three claims in `components/worker/README.md`, `components/analysis/README.md` and
`docs/`. Docs only; no code.

## Part C — Ableton fader level in dB

**Verified 2026-12-02.** `components/analysis/src/audio_analysis/als/als_parser.py` `_get_volume_pan`
(~line 535): `volume_db = 20 * (vol_linear - 0.85) / 0.15  # Approximate conversion`. That gives +20 at a
stored value of 1.0. Consumers of `tracks[].volume_db`:
- `verdict_lib/rule_engine.py` `no_headroom` (tier P): fires on `v > -1.0` for 80% of tracks, or std < 2.0.
- Prompts `worker/prompts/experts/GainStagingAudit.md`, `DensityBusynessReport.md`,
  `PriorityProblemSummary.md`: thresholds such as "volume_db ≥ 20" and the worked example "46 of 48 tracks
  are at volume_db = 20.0dB" were written around the wrong scale (20 = unity).
- Legacy `components/api/app/routers/als_project.py`.

**The correct mapping must be measured, not assumed.** Working hypothesis: the stored
`Mixer/Volume/Manual@Value` is linear gain, so `dB = 20·log10(value)` (1.0 → 0 dB, about 1.995 → +6 dB,
0.5 → −6 dB). Confirm before coding:

```yaml
Task C1 — measure
  - Owner saves one small Live set with five tracks at exactly +6, 0, −6, −12, −24 dB and one at −inf.
    Read the five stored values; fit. Also read max/min of that value across the three real sets in
    data/audio/als/ as a sanity check (nothing should exceed the +6 dB value).
  - Record the table in this PRP. If the hypothesis is wrong, use the measured curve.
Task C2 — add, do not change (additive-only rule)
  - als_parser: keep `volume_db` exactly as it is (old analyses and anything else reading it stay
    consistent with themselves). ADD `fader_db: float | None` with the measured conversion
    (None for −inf / unreadable). Carry it into the phase-8 track dict and the schema contract
    (regenerate schemas/final_json.contract.json; never hand-edit).
Task C3 — move the consumers to the new field
  - no_headroom: when every unmuted track has `fader_db`, evaluate on it with thresholds re-derived on the
    true scale (ASSUMED: "near unity" = fader_db > −1.0 dB for > 80% of tracks; spread test std < 2.0 dB —
    re-check both against the three real sets and write down how many tracks trip each). When `fader_db`
    is absent (older analyses), run the existing branch unchanged so old reports do not change.
  - The three prompts: rewrite the fader thresholds and worked examples on the true scale and read
    `fader_db`. Bump each prompt's frontmatter version (the verdict cache key includes it).
  - Leave the legacy api router alone unless it is still served; note which.
Task C4 — old analyses
  - No backfill. A re-analysis or a phase-8 re-run produces `fader_db`. Say so in the PR.
```
Tests: conversion at the five measured points (±0.1 dB) and −inf; a phase-8 fixture has both fields;
`no_headroom` on (a) all faders at 0 dB → fires, (b) a staged mix → silent, (c) an old-shape fixture with
only `volume_db` → identical output to before; schema-contract lint green. By eye: open one real set's
Project tab and compare three fader values with Live.

Note for `PRPs/ableton-set-diff-between-versions.md`: it needs the same conversion. Put the function in
one place (`audio_analysis/als/levels.py`, ASSUMED) and have both use it.

## Part D — phase 6 genre profile never loads

**Verified 2026-12-02.** `genre_profile_loader.py`: `_PROFILES_DIR = Path("data/reference_library/profiles")`
and `phase6_gap.py`: `_REFERENCE_LIBRARY = Path("data/reference_library")` are relative to the process
working directory. The worker runs from `components/worker`; `worker/Dockerfile` copies `shared/`,
`analysis/`, `worker/app/`, `worker/prompts/` and not `data/reference_library`; prod mounts
`/opt/spectr/data:/data`. `load_profile` returns None with a debug-level log, so the phase reports no gaps.
Reported, not re-verified here: when the profile does load, two of its three comparisons are not like for
like (`1 − |correlation|` against a side/mid ratio; whole-track correlation against a windowed mean).

Fixing only the path would switch on those two wrong comparisons. So this part makes the state honest and
loadable, and leaves switching it on as a decision.

```yaml
Task D1 — resolve the folder properly
  - One function, used by both modules: REFERENCE_LIBRARY_DIR env var if set; else
    $STORAGE_LOCAL_ROOT/reference_library (the worker already resolves storage this way; prod = /data);
    else the repo's data/reference_library found from the package location. Never the working directory.
Task D2 — say what happened
  - Phase 6 output gains ADDITIVE keys: `profile_status`: "loaded" | "not_found" | "disabled", and
    `profile_path_checked` (basename only, no absolute paths in final_json). Log once per worker boot at
    INFO which folder was resolved and whether a profile was found.
Task D3 — keep it off until the comparisons are right
  - Env flag PHASE6_GENRE_PROFILE_ENABLED, default "false": when false, behave exactly as production does
    today (no profile, `profile_status: "disabled"`). Golden snapshots cover phases 4 and 5 only; confirm
    phase 6 has no snapshot before relying on that.
Task D4 — write the comparison audit (document, no behaviour change)
  - For each of the three features `_analyze_with_profile` compares, state the phase-1 quantity, the
    profile quantity, and whether they are the same measurement. Put the table in
    components/analysis/README.md. This is what the owner decides from.
```
Tests: resolver precedence (env, storage root, package fallback, working directory ignored); flag off →
output identical to today plus the two new keys; flag on with a fixture profile → `loaded`; missing
folder → `not_found`, no exception.

## Owner decisions needed

- **O1 (Part D) — repair or retire the phase-6 genre comparison.** `ASSUMED: neither yet.` This PRP makes
  it loadable, honest and off. `PRPs/genre-feel-measured-placement.md` and `PRPs/your-sound-profile.md`
  cover what it was for; decide after one of them ships. Note that `detection-prescription-inventory.md`
  and `identify-solve-architecture.md` are written as if `phase6.gaps` had data.
- **O2 (Part A) — existing orphaned files.** `ASSUMED: report only (Task A4), delete nothing.`
- **O3 (Part B) — the unused `components/CompareDialog.tsx`.** `ASSUMED: leave it; list it.` Project rule:
  no deleting code without explicit instruction.
- **O4 (Part C) — old analyses.** `ASSUMED: no backfill;` old reports keep their old numbers.

## Overlap

- `PRPs/split-my-mix-into-stems.md` Task 6 plans the same version-delete fix. Whichever lands first does
  it; the other deletes its task.
- `PRPs/preview-master.md`, `improved-track-download.md`, `stem-checks-on-the-timeline.md` and
  `ableton-set-diff-between-versions.md` each add per-version files or rows. New file keys go into
  `VersionBlobKeys.For` (Part A) rather than a second list.
- `PRPs/genre-feel-measured-placement.md` decision 7 leaves the phase-6 load alone and refers here.
- `PRPs/ableton-set-diff-between-versions.md` says not to reuse or fix the fader formula; Part C is the fix.

## Validation

```bash
./scripts/test-changed.ps1                       # after each part
cd components/bff && dotnet test --filter "FullyQualifiedName~VersionDeleteFiles|FullyQualifiedName~SongDelete"
pytest -q components/analysis/tests -k "als or phase6 or genre_profile"
pytest -q components/worker/tests -k "no_headroom or schema_contract or prompt"
./scripts/test-changed.ps1 -Full                 # once, before merging to solo
```

## Final checklist
- [ ] A: all of a version's files are gone after delete; demo assets and library references survive
- [ ] A: account deletion and the retention sweep use the same list
- [ ] B: three CLAUDE.md claims corrected; READMEs swept
- [ ] C: conversion table measured and recorded; `volume_db` untouched; `fader_db` added; rule + three
      prompts moved; prompt versions bumped; old-shape fixture unchanged
- [ ] D: path no longer depends on the working directory; status keys present; flag default off; audit written
- [ ] Each part merged separately so one can be reverted without the others

## Anti-patterns
- Don't change the meaning of `volume_db` in place: old and new analyses would then disagree silently.
- Don't "just fix the path" in Part D and ship. That turns on comparisons known to be mismatched.
- Don't delete the orphaned files or the unused component as part of this work.
- Don't bundle these into a feature PR. They are four small, separately revertible changes.

**One-pass confidence: 8/10** for A, B and D. **6/10 for C** until Task C1's measurement exists.
