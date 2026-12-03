name: "Export check — is this a mix or a master, and was something left on the output?"
description: |
  Works on a plain mix upload. Three small things that make the first report honest about WHAT was
  uploaded: (1) a flat-top detector that catches a clipper or limiter left on the output even when the
  peaks sit below full scale; (2) an "upload stage" (mix before mastering / finished master / not sure),
  asked once at upload and otherwise inferred conservatively; (3) the loudness rules and the AI stop
  judging an unmastered mix as if it were a master, and say so when a "mix" was exported through a limiter.
  Source: C:\claude-workspace\TranceFinisher\tools\{audiolib,mix_check}.py and its /check command.

---

**Status: DRAFT, written 2026-12-02. Not approved for build.**

## Goal

A producer uploads a bounce. Before they read any finding, the report tells them, in one calm line when
it matters, what kind of file this looks like and whether the export itself is getting in the way:

- "This looks like a mix exported through a limiter: −8.9 LUFS, peaks flat at −0.3 dBFS in 212 places.
  The dynamics and tone below were measured through that limiter. For a truer read, export again with
  nothing limiting on the output and peaks around −3 dBFS."
- "Something is clipping before the output: 148 flat-topped peaks at −1.0 dBFS."
- For an unmastered mix at −19 LUFS: no "Master too quiet" finding. Instead, nothing, or
  "Good headroom for mastering: peaks at −4.9 dBFS."

When nothing is wrong and the stage is unknown, the report looks exactly as it does today.

## Why

- **Every upload is judged as a streaming master today.** `genre_config.master_context()` returns the
  global default `"streaming"` (rule-bindings.json says "The app sets this per analysis"; nothing does).
  `loudness_vs_target` therefore tells a producer whose unmastered mix sits at −19 LUFS that the
  "Master [is] too quiet", severity severe. That is wrong advice at the moment a visitor decides.
- **Clipping below full scale is invisible.** Phase 1 counts samples with `|x| >= 0.9999`
  (`phase1_universal.py` ~line 409). A clipper or limiter with its ceiling at −0.3 dBFS produces
  thousands of flat tops and a `clipped_sample_count` of 0.
- **Findings measured through a limiter mislead.** Crest factor, loudness range and tonal balance of a
  limited bounce describe the limiter as much as the mix. The owner's own finishing workflow stops and
  asks for a clean export before giving any mix advice (TranceFinisher `/check`).
- It is cheap: one O(n) pass over samples already in memory, one nullable column, three rule edits.

No concept of mix-versus-master exists in the codebase today (grep for
`pre.?master|unmastered|upload_kind|mix_stage` in components: 0 hits, 2026-12-02).

## What (user-visible behaviour)

### 1. One optional question at upload

`UnifiedUploadDialog` (and the single-file `UploadVersionDialog`) gain one row under the mix file:

> **What is this file?** ( ) A mix, before mastering ( ) A finished master (•) Not sure

Default **Not sure**. No tooltip wall; one line of help under it: "We use this to judge loudness fairly."
The anonymous analyze page does **not** ask (keep the funnel to one action); it relies on inference.

### 2. The report's export line

A new `ExportCheckNotice` at the top of the report body (above Findings, below any existing
`DegradationBanner`), shown only in the states below. One line, an optional second line, no icon wall.

| State (effective stage + signals) | Shown |
|---|---|
| mix, clean (no flat tops, peak ≤ −1 dBFS) | nothing |
| mix or unknown→mix-like, limited (loud and/or flat tops) | "This looks like a mix exported through a limiter: {lufs} LUFS, peaks flat at {level} dBFS in {n} places. The dynamics and tone below were measured through that limiter. For a truer read, export again with nothing limiting on the output and peaks around −3 dBFS." |
| mix, peaks above −1 dBFS but not limited | "This mix peaks at {peak} dBFS. Leave a little room before mastering: around −3 dBFS is plenty." |
| any stage, flat tops below full scale, not loud | "Something is clipping before the output: {n} flat-topped peaks at {level} dBFS. Check for a clipper, limiter or an overloaded plugin on the master." |
| declared "Not sure", inferred master | "Reading this as a finished master ({lufs} LUFS). Not a master? [It's a mix]" |
| declared "Not sure", inferred mix | "Reading this as a mix before mastering ({lufs} LUFS, peaks {peak} dBFS). [It's a master]" |
| declared master, or unknown with no signals | nothing |

The bracketed link saves the answer on the version and shows: "Saved. Analyze again to apply it."
(with the existing re-analyze button). See Owner decision O2.

### 3. Findings and the AI stop mis-grading a mix

When the effective stage is **mix**:
- `loudness_vs_target` does not fire (neither "too quiet" nor "too loud": final loudness is the
  mastering step's job). `hot_master` and `true_peak_overshoot` do not fire either; the new
  `limited_export` / `mix_headroom` observations carry the same evidence in the right words.
- `loudness_war` and `over_compression` still fire: crushed dynamics matter at the mix stage too. Their
  text is unchanged.
- Specialists, Triage and the coach are told the stage in the authoritative preamble and must not give
  streaming-loudness or true-peak-ceiling advice for a mix.

When the stage is **master** or **unknown**: every existing rule behaves exactly as today.

### Success Criteria
- [ ] A synthetic sine clipped at 0.9 of full scale reports `flat_top_runs > 20`, `flat_top_level_dbfs ≈ −0.9`
      and `clipped_sample_count == 0`; the same sine unclipped reports `flat_top_runs` 0 or 1.
- [ ] A −19 LUFS, −5 dBFS-peak fixture declared "mix": no `loudness_vs_target` Problem; stage `mix`.
- [ ] The same fixture with no declaration: inferred `mix`; the notice offers "[It's a master]".
- [ ] A −9 LUFS / −1 dBTP fixture with no declaration: inferred `master`; rule output byte-identical to today.
- [ ] A −14 LUFS / −1 dBTP fixture with no declaration: stage `unknown`; rule output and report
      byte-identical to today, no notice.
- [ ] A declared "mix" at −8.9 LUFS with flat tops: `limited_export` fires (kind `integrity`), notice shown.
- [ ] Existing analyses (no `upload_stage` key in `final_json`) render and re-evaluate exactly as before.
- [ ] `schemas/final_json.contract.json` regenerated; `test_schema_contract_lints.py` green.

## All Needed Context

```yaml
- file: C:\claude-workspace\TranceFinisher\tools\audiolib.py   (flat_tops, lines 39-44)
  why: The detector to port, six lines. Runs of >= 3 consecutive samples at >= 0.9989 x the file's OWN
       peak, on the per-sample max of |L|,|R|. Returns (run_count, peak_dbfs).
- file: C:\claude-workspace\TranceFinisher\tools\mix_check.py   (lines 18-24)
  why: The two thresholds in real use: warn above 20 flat-top runs; "already loud" above -12 LUFS, with
       the advice "nothing limiting on the master, peaks around -3 dBFS". The owner's ideal mix export
       measured -19 LUFS with a -4.9 dBFS peak; their masters land at -9/-10 LUFS, -1 dBTP.

- file: components/analysis/src/audio_analysis/phases/phase1_universal.py
  why: ~lines 395-416: true peak, peak_dbfs, clipping (>= 0.9999). Add the flat-top pass here, emit via
       _emit(partial_cb, ...) like its neighbours, and add both keys to the return dict (~line 517).
- file: components/analysis/src/audio_analysis/pipeline.py
  why: run_pipeline (228) takes genre_hint and forwards it; finalize_result (167) assembles the root of
       PipelineResult. upload_stage follows the genre_hint path exactly. rerun_single_phase (314) and
       detect_structure_and_rescore (404) rebuild the root from a prior result: they must CARRY the
       existing upload_stage block over, not drop it.
- file: components/analysis/src/audio_analysis/schemas.py
  why: PipelineResult; ANALYSIS_SCHEMA_VERSION convention for an additive root key.
- file: components/worker/app/genre_hint.py  +  components/worker/app/tasks_dramatiq.py (~257, ~451)
  why: The precedent for "a value the user gave at upload reaches run_pipeline": captured in Phase A
       from the DB row, passed as a keyword. Do the same for song_versions.upload_stage.
- file: components/worker/app/verdict_lib/rule_engine.py
  why: loudness_vs_target (398), true_peak_overshoot (355), clipping_count (380), _over_limited (863),
       loudness_war (877), hot_master (904). Helpers _phase, _genre, _problem, Evidence. `kind` values in
       use: fault, observation, integrity (tempo_octave_error is the integrity example to mirror).
- file: components/worker/app/verdict_lib/config/rule-bindings.json  + genre_config.py
  why: master_context block (line ~21) and per-rule bindings; new thresholds go here, not in code.
       New rules need bindings entries or the schema-contract lint fails.
- file: components/worker/app/verdict_lib/input_grounding.py   (grounding_preamble, 123-155)
  why: One edit reaches specialists, Triage and the coach (coach_lib/context.py consumes it too).
- file: components/worker/app/solve_lib/solvers.py (48, 62) and components/worker/app/coach_mix/arbiter.py (130)
  why: Both read G.master_context() to pick loudness targets for FIXES. With the loudness Problems
       standing down for a mix they should receive nothing to solve; confirm by test, and guard if not.
- file: components/bff/src/Spectr.Bff/Endpoints/VersionEndpoints.cs  (~304-307, 640)
  why: [FromForm(Name="genre_hint")] string? genreHint and bool? analyze are the binding pattern. Read
       the CLAUDE.md note on why optional form fields are nullable.
- file: components/bff/src/Spectr.Data/Entities/SongVersion.cs  + components/shared/aimusic_shared/models.py (~182)
  why: stem_analysis_mode is the precedent for a short string column mirrored in both models.
- file: components/frontend-spectr-v2/src/features/results/DegradationBanner.tsx (+ its test)
  why: Visual and test pattern for a one-line report notice. Do NOT reuse the degradation_notice DB
       column: it is first-failure-wins for LLM outages and a limited export is not an outage.
- file: PRPs/content-type-honesty-gate.md
  why: Unexecuted sibling ("is this even a song?"). It also adds a root key, a preamble block and a
       report notice. Independent; either can land first. If both are present and the content gate says
       "not music", the export notice is not shown.
- file: PRPs/preview-master.md
  why: Draft sibling. Its "this file is already at -8.2 LUFS, so it looks mastered" line should read
       upload_stage.effective / .limited from this PRP once it exists, instead of its own loudness test,
       so the two never disagree about what the file is.
- file: schemas/README.md + components/worker/app/tools/build_schema_contract.py
  why: Regenerate final_json.contract.json after adding keys; never hand-edit.
```

### Desired tree (new files only)
```
components/analysis/src/audio_analysis/export_check.py        # flat_tops() + assess_stage(): pure functions
components/analysis/tests/test_export_check.py
components/analysis/tests/test_phase1_flat_tops.py
components/worker/tests/verdict_pipeline/test_rule_upload_stage.py
components/bff/src/Spectr.Data/Migrations/<ts>_AddVersionUploadStage.cs
components/bff/tests/Spectr.Bff.Tests/VersionUploadStageTests.cs
components/frontend-spectr-v2/src/features/results/ExportCheckNotice.tsx (+ .module.css, + __tests__/)
components/frontend-spectr-v2/src/features/results/helpers/exportCheck.ts (+ test)   # state table above, pure
```

### Gotchas
```text
# flat_tops is relative to the file's OWN peak. On a file that genuinely peaks at full scale it counts
#   the same events as clipping_count. The new rule must stand down when phase1.clipping_detected is
#   true and flat_top_level_dbfs > -0.1, so the user never sees the same clipping twice.
# A near-silent or DC file has a tiny "own peak": guard flat_tops with peak_linear < 1e-4 -> (0, None).
# Low-bit-depth or lossy sources: MP3 decoding smears flat tops, so a limited MP3 often shows FEW runs.
#   Absence of flat tops is never evidence of a clean export. Loudness carries the inference alone there.
# Square-ish synth waves at the file peak can produce 3-sample plateaus. That is why the threshold is a
#   count (> 20 runs) and why the wording says "looks like", never "is".
# Vectorise it (np.diff on a boolean array, as the source does). No Python loop over samples: an
#   8-minute stereo file is 42 M samples.
# Phase 1 converts to WAV 44.1 kHz first; resampling a 48 kHz file softens flat tops slightly. Measure
#   after conversion (that is all Phase 1 has) and keep the 0.9989 ratio; verify on a real 48 kHz bounce.
# rerun_single_phase / structure re-score rebuild the result root: carry upload_stage across or a
#   re-run silently reverts a mix to "judged as a master".
# Old analyses have no upload_stage key. Every reader uses .get(...) and treats missing as unknown.
# The demo's seeded final_json (bff DemoAssets/demo-final-json.json) is a finished master with no key:
#   it must keep rendering with no notice.
# Do not key anything on master_context(): leave that function and its "streaming" default alone.
#   The stage is a separate fact (what the file is), not a loudness world (where it will be played).
```

## Implementation Blueprint

### Data shapes

```python
# phase1 return dict — two ADDITIVE keys
"flat_top_runs": int,                 # runs of >= 3 samples at >= 0.9989 x own peak
"flat_top_level_dbfs": float | None,  # the level those runs sit at (the file's own peak); None if silent

# PipelineResult root — one ADDITIVE key
"upload_stage": {
    "declared": "mix" | "master" | None,      # what the user said; None = not sure / not asked
    "inferred": "mix" | "master" | "unknown",
    "effective": "mix" | "master" | "unknown",# declared if given, else inferred
    "limited": bool,                          # looks like it went through a limiter/clipper
    "signals": {"lufs": float, "peak_dbfs": float, "true_peak_db": float,
                "flat_top_runs": int, "flat_top_level_dbfs": float | None},
}
```
```csharp
// SongVersion: [Column("upload_stage"), MaxLength(8)] public string? UploadStage  // "mix" | "master" | null
```

### Tasks (in order)

```yaml
Task 1 — analysis: the detector and the stage function
CREATE components/analysis/src/audio_analysis/export_check.py:
  - flat_tops(y: np.ndarray) -> tuple[int, float | None]   # port of audiolib.flat_tops; y is (channels, samples)
  - assess_stage(phase1: dict, declared: str | None) -> dict   # the upload_stage block above
  - module constants (ASSUMED values, tune in Task 8):
      FLAT_TOP_RATIO = 0.9989; FLAT_TOP_MIN_RUN = 3; FLAT_TOP_WARN_RUNS = 20
      MASTER_LUFS_MIN = -12.0; MASTER_TP_MIN = -1.5
      MIX_LUFS_MAX = -16.0;   MIX_PEAK_MAX = -1.0
MODIFY phase1_universal.py: call flat_tops(y) beside the clipping block; _emit it; add both keys to the return.

Task 2 — analysis: carry the stage through the pipeline
MODIFY pipeline.py: run_pipeline(..., upload_stage: str | None = None) -> finalize_result stamps
  result["upload_stage"] = assess_stage(phase_data[1], upload_stage). rerun_single_phase and
  detect_structure_and_rescore copy prior["upload_stage"] when present.
MODIFY schemas.py: optional field on PipelineResult. Regenerate the contract.

Task 3 — bff: the column and the form field
MODIFY SongVersion.cs + aimusic_shared/models.py (mirror) ; ADD migration AddVersionUploadStage (nullable, no default).
MODIFY VersionEndpoints.cs upload: [FromForm(Name = "upload_stage")] string? uploadStage; accept only
  "mix" | "master" (anything else, including "", is stored as null — never a 400 on an optional field).
ADD PATCH support: extend the existing PATCH /api/versions/{id} DTO with uploadStage (owner-scoped,
  tracked lookup — see the AsNoTracking gotcha in CLAUDE.md). Expose uploadStage on the version DTO.
  Guests: no new endpoint; the existing PATCH's guest marking is unchanged (check GuestGuardInventoryTests).

Task 4 — worker: pass it to the pipeline
MODIFY tasks_dramatiq.py: capture version.upload_stage in Phase A (beside genre_hint); pass
  upload_stage=... to run_pipeline. Anonymous jobs (no version row) pass None.

Task 5 — worker: rules
MODIFY rule_engine.py:
  - helper _stage(a) -> "mix" | "master" | "unknown"  (reads a.get("upload_stage", {}).get("effective"))
  - loudness_vs_target, true_peak_overshoot, hot_master: first line `if _stage(a) == "mix": return None`
  - NEW @single("limited_export", tier="A"), kind="integrity", severity "minor", fixable False:
      fires when upload_stage.limited is true AND stage != "master"
  - NEW @single("clipping_before_output", tier="A"), kind="integrity":
      fires when flat_top_runs > warn AND flat_top_level_dbfs < -0.1 AND NOT limited_export's condition
      (one line per cause); stands down when clipping_detected covers the same events
  - NEW @single("mix_headroom", tier="A"), kind="observation", severity "minor":
      stage == "mix" AND peak_dbfs > MIX_PEAK_MAX AND not limited
MODIFY config/rule-bindings.json: bindings for the three rules + thresholds; run the schema-contract lint.

Task 6 — worker: tell the AI
MODIFY input_grounding.py grounding_preamble: add one line.
  mix:    "- Upload stage: MIX, before mastering. Do NOT give final-loudness, streaming-target or
           true-peak-ceiling advice; mastering comes later. Headroom advice is fine."
  mix + limited: append "It appears to have been exported through a limiter, so dynamics and tonal
           measurements are coloured by it; say so once, do not treat them as mix faults."
  master: "- Upload stage: FINISHED MASTER."      unknown: no line (today's text, byte-identical).

Task 7 — frontend
MODIFY UnifiedUploadDialog + UploadVersionDialog: the three-way choice; send upload_stage only when
  not "Not sure". MODIFY api/types.ts (final_json.upload_stage optional; version.uploadStage).
CREATE helpers/exportCheck.ts (pure: (upload_stage block, phase1) -> {tone, line, second, action} | null)
  and ExportCheckNotice.tsx; mount in the report above Findings. The action link calls PATCH, then shows
  "Saved. Analyze again to apply it." beside the existing re-analyze control.
Remember the `.rdx *` reset on the results page: write `.rdx .exportcheck-*` global rules or the
  component's margins are zeroed (see memory note rdx-reset-beats-css-modules).

Task 8 — tune on real files (do not skip)
Run assess_stage over: the owner's clean mix export (-19 LUFS / -4.9 dBFS), two of their masters
  (-9, -10 LUFS), a mix bounced through the limiter on purpose, an MP3 of that bounce, a 48 kHz bounce,
  and the curated reference tracks in data/reference_library (all masters: none may infer "mix").
  Write the table into the PR description. Adjust the constants; keep the unknown band wide.
```

### Pseudocode for the two decisions

```python
def assess_stage(p1, declared):
    lufs, peak, tp = p1.get("lufs"), p1.get("peak_dbfs"), p1.get("true_peak_db")
    runs, level = p1.get("flat_top_runs") or 0, p1.get("flat_top_level_dbfs")
    if lufs is None or peak is None:            # never grade absent data
        return block(declared, inferred="unknown", limited=False)
    flat = runs > FLAT_TOP_WARN_RUNS
    master_like = lufs >= MASTER_LUFS_MIN and (tp is None or tp >= MASTER_TP_MIN)
    mix_like = lufs <= MIX_LUFS_MAX and peak <= MIX_PEAK_MAX and not flat
    inferred = "master" if master_like else "mix" if mix_like else "unknown"   # wide unknown band on purpose
    effective = declared or inferred
    # "limited" only means something when the file is NOT meant to be a master
    limited = effective != "master" and (master_like or (flat and (level or -99) >= MASTER_TP_MIN))
    return block(declared, inferred, effective, limited, signals)
# Note: undeclared + master_like -> effective "master", limited False -> today's behaviour, plus the
#       gentle "Reading this as a finished master. Not a master? [It's a mix]" line.
```

## Validation Loop

```bash
# dev loop
./scripts/test-changed.ps1
pytest -q components/analysis/tests/test_export_check.py components/analysis/tests/test_phase1_flat_tops.py
pytest -q components/worker/tests/verdict_pipeline/test_rule_upload_stage.py components/worker/tests/verdict_pipeline/test_input_grounding.py
pytest -q components/worker/tests -k "schema_contract"
cd components/bff && dotnet test --filter "FullyQualifiedName~VersionUploadStage|FullyQualifiedName~GuestGuardInventory"
cd components/frontend-spectr-v2 && npx tsc -b && npx vitest run src/features/results/helpers/exportCheck.test.ts src/features/results/__tests__/ExportCheckNotice.test.tsx
# checkpoint
./scripts/test-changed.ps1 -Full
```

Tests to write (minimum): flat_tops on clean sine / clipped-at-0.9 sine / silence / mono; assess_stage for
each row of the Success Criteria plus missing-lufs; each new rule fires, stands down, and returns None on
absent inputs; the three gated rules are byte-identical for stage unknown and master (parametrised over an
existing fixture with and without the key); preamble text per stage and unchanged for unknown; PATCH
rejects another user's version (404) and normalises junk to null; the notice state table.

By ear/eye: upload the deliberately limited bounce and the clean bounce of the same song; the first must
show the limiter line and no "Master too quiet"; the second must show nothing about the export.

## Owner decisions needed

- **O1 — Ask at upload at all?** `ASSUMED: yes, one optional row, default "Not sure".` The alternative is
  inference only, which leaves the −16 to −12 LUFS band judged as a master forever.
- **O2 — Changing the answer after analysis.** `ASSUMED: saved on the version; takes effect on the next
  analysis ("Analyze again to apply it").` Applying it in place needs a forced rule re-run, which deletes
  and rewrites rule rows (`run_rule_engine_for_analysis(force=True)`), and a rewrite of one `final_json`
  key. Feasible, left as the follow-up below.
- **O3 — Anonymous page.** `ASSUMED: no question there; inference only.`
- **O4 — Inference thresholds.** `ASSUMED: master ≥ −12 LUFS and true peak ≥ −1.5 dBTP; mix ≤ −16 LUFS
  and peak ≤ −1 dBFS; otherwise unknown.` Task 8 replaces these with numbers from real files.

## Out of scope

- Applying a changed stage without re-analysis (O2 follow-up).
- A per-analysis streaming/club choice for masters (`master_context` stays global).
- "Nothing below 80 Hz" and "a stem is missing versus the last version" export checks from the source
  workflow: the first overlaps `thin_low_end` and needs its own thresholds; the second belongs with
  version comparison.
- Skipping phases for a limited export. Everything still runs; only the wording and three rules change.
- Per-band stereo width targets (mono below 120 Hz): a separate rule addition, not an export check.

## Final checklist
- [ ] Stage unknown/master: rule output byte-identical to before (parametrised test green)
- [ ] Contract regenerated; schema lints green
- [ ] Old analyses and the seeded demo render with no notice and no errors
- [ ] Task 8 table recorded; no curated reference track infers "mix"
- [ ] `./scripts/test-changed.ps1 -Full` green
- [ ] README/CLAUDE.md: one line under bff gotchas for the `upload_stage` form field

## Anti-patterns
- Don't say "is limited" or "is a master". The file "looks like" one; the user knows what they exported.
- Don't raise severity. These are `integrity`/`observation` notes at `minor`; they frame the report, they
  are not faults to fix in the Listen rack (`fixable` false).
- Don't infer "mix" from quietness alone when flat tops are present, and never infer anything when
  loudness or peak is missing.
- Don't reuse `analyses.degradation_notice`, and don't touch `master_context()`.
- Don't block or delay analysis on the answer. The question is optional and the upload proceeds.

**One-pass confidence: 7/10.** The code is small and follows the `genre_hint` path end to end. The risk
is the inference thresholds, which is why Task 8 is mandatory and the unknown band is wide.
