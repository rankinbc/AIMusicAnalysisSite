# PRP: AutoMix — a verified fix chain

**Status: ON HOLD.** Written 2026-10-04 from a design conversation with the owner.
Not approved for build. Do not execute until the owner says so.

> **Update 2026-12-02 (owner):** the "No rendered file" decision below is reversed for the product as a
> whole: "I want to be able to give the user an improved track back so they will want to use my product."
> See `PRPs/preview-master.md` and `PRPs/improved-track-download.md`. This PRP stays ON HOLD; if it is
> revived, its Output row should be revisited in that light.

## Goal

Add **AutoMix**: a premium sibling of Coach Mix that tests its proposed fixes on
the user's actual audio and returns only the moves that measurably helped, each
at the gentlest strength that works. Output is the same thing Coach Mix
produces — a Listen-rack chain the user auditions, plus the DAW plan — with a
verification report attached.

AutoMix does **not** return a finished audio file. The user still makes the fix.

## Why

- Coach Mix chooses fixes from measurements of the *original* track and assumes
  each fix does what it is meant to. Nothing is ever applied and re-checked.
- The owner's standing fear about automated suggestions is "making the track
  worse". A chain that was tested on the track answers that directly.
- It deepens the product's core claim (hear the fix before touching the DAW)
  rather than moving toward doing the mix for the user.

## Owner decisions (2026-10-04)

| Question | Decision |
|---|---|
| Output | A chain and plan the user auditions and applies. No rendered file. |
| What "optimal" means | **Verified**: apply on the server, re-measure, keep what helped. |
| What is processed | **Mixdown only.** Per-stem advice stays as untested instructions. |
| Relation to Coach Mix | **Separate premium button.** Coach Mix is unchanged. |
| How much it adjusts | **Keep or drop, and tune strength** (50 / 75 / 100%). |
| Pricing model | Same as Coach Mix: credits for pay-as-you-go, unlimited for Pro. |

Open: the credit price. Set it after a working build shows the real cost per run.

## What

### How a run works

1. **Candidates.** Take the same reconciled moves Coach Mix produces
   (`arbiter.run` + `llm_arbiter.consult`). No new proposal rules.
2. **Render.** A new server-side processor applies moves to the track's WAV.
3. **Re-measure.** Re-run only the measurements the detectors read, then re-run
   the problem detectors on the result.
4. **Search.** Walk the moves in chain order. For each, test 50%, 75% and 100%
   strength on top of the moves already kept. Keep the gentlest strength that
   helps without harm; otherwise drop the move.
5. **Final check.** Compare the whole kept chain against the untouched track.
   If it is not better overall, return no chain and say so.

### The judge

- **Helps**: the problem this move targets clears or drops in severity.
- **Harms**: a new problem appears, or a different problem gets worse. A move
  that harms is dropped even if it fixed its own target.
- **Loudness-matched**: candidates are compared at matched integrated loudness,
  so a move cannot win by being louder. Loudness and clipping moves are judged
  on their own targets, not loudness-matched away.
- **Trusted metrics only**: a detector with `suspected=True` (placeholder
  threshold) can neither keep nor drop a move.

### What the user sees

- An **AutoMix** action beside Coach Mix on the results page, with its cost.
- Progress while it runs (it is slower than Coach Mix; see Open questions).
- A result that loads into the Listen rack like any analysis preset, plus a
  report per move: kept at N%, or dropped and why, with before/after numbers.
- Plain limits stated in the UI: verified by measurement, not by ear; per-stem
  advice is not tested.

### Success criteria

- [ ] A run on a track with known problems returns a chain where every kept
      move has a recorded before/after improvement on its target metric.
- [ ] A move that worsens another detector is dropped, with the reason recorded.
- [ ] A chain that is not better overall yields "no verified improvement", is
      not persisted as a preset, and the charge is refunded.
- [ ] The server processor matches the browser rack within a stated tolerance
      on a fixed set of test signals (see Task 2).
- [ ] Coach Mix output is byte-identical before and after this work.
- [ ] AutoMix can be disabled or capped live through `feature_flags`.

## All needed context

### Verified in the code (2026-10-04, `develop` @ 46c4385)

```yaml
- file: components/worker/app/fix_rack_actor.py
  why: The Coach Mix actor. Three-phase shape (load / compute / persist) to mirror.
       Persists RackPreset(source='analysis') with coach_meta. Queue 'ai'.

- file: components/worker/app/coach_mix/synthesize.py
  why: merge -> arbiter.run -> llm_arbiter.consult -> compile_preset. AutoMix
       inserts the verification search between consult and compile_preset.

- file: components/worker/app/coach_mix/arbiter.py
  why: NEED -> COMBINE -> SCAFFOLD -> GUARD. Its output Verdicts each carry a
       single-op Fix; that single op is the unit AutoMix keeps, scales or drops.
       _guard must be re-applied to any scaled op.

- file: components/worker/app/solve_lib/rack_schema.py
  why: DSPTYPE_TO_MODULE shows a compiled chain only ever uses five modules:
       eq, comp, limiter, ms, trim. That is the whole renderer scope.

- file: components/worker/app/solve_lib/preset_compiler.py
  why: compile_preset(verdicts) -> {chain, targets, leftover_advice, change_log}.
       Reuse unchanged on the kept, scaled verdicts.

- file: components/worker/app/verdict_lib/rule_engine.py
  why: evaluate_problems(flattened) is the judge. Deterministic.

- file: components/worker/app/verdict_lib/config/rule-bindings.json
  why: Detector inputs. 17 of 22 bound paths read phase1, 1 reads phase2, 4 read
       phase7 (arrangement; not affected by master-bus processing).

- file: components/analysis/src/audio_analysis/pipeline.py
  why: run_single_phase(phase_num, wav_path=..., phase_data=...) runs one phase
       against a WAV. Phase 1 alone is the re-measure step.

- file: components/bff/src/Spectr.Bff/Endpoints/FixRackEndpoints.cs
  why: Charge / in-flight / idempotency / refund pattern to copy exactly,
       including reading the charge count BEFORE the in-flight check (46c4385).

- file: components/bff/src/Spectr.Bff/Services/CreditPricing.cs
  why: CoachMix price = 5, overridable by flag credit_cost_coach_mix. Add an
       AutoMix price the same way.

- file: components/bff/src/Spectr.Data/Entities/RackPreset.cs
  why: source has a CHECK ('user','coach','analysis'). A new source value needs
       a migration.

- file: components/frontend-spectr-v2/src/features/listen/useAudioGraph.ts
  why: The browser chain the server processor must approximate.
```

### Not yet verified — confirm before building

- How each of the five browser modules is implemented (native
  `DynamicsCompressorNode` vs custom) and therefore how close a scipy version
  can get. The compressor is the likely worst case: the native node's exact
  curve is not specified to the sample.
- Phase 1 run time on a full-length track on the production worker. This sets
  the cost per run and whether an excerpt is needed for the search.
- Whether the frontend's fix-rack polling (`useFixRackGeneration`,
  `useRackPresets`) can carry a second preset kind without confusing the
  existing "one analysis preset per version" assumption.

### Known gotchas

```python
# pyloudnorm wants (samples, channels) float64; librosa gives (channels, samples)
#   float32. Transpose before any loudness call or LUFS is silently wrong.
# numpy<2.0 is pinned. Do not add a DSP library that needs numpy 2.
# Do not add torch/demucs imports to the renderer — keep it import-light.
# Worker actors are sync def; use the 3-phase tx pattern, no DB during compute.
# One-thread workers: AutoMix is batch DSP. It must NOT run on the 'ai' or
#   'coach' lane or it will stall interactive chat (see STARTUP.md #3b).
# Rule thresholds are genre-relative and only two profiles exist. "Better" is
#   only as good as the profile.
# EF: adding a RackPreset.source value means updating the CHECK constraint in a
#   migration AND the aimusic_shared mirror.
# Guard allowlists (NoSocialSurfaceTests etc.) are owner-locked. A new anonymous
#   route is not needed here; do not add one.
```

## Implementation blueprint

### New code

```
components/worker/app/automix/
  renderer.py     apply a rack chain to an audio array (eq, comp, limiter, ms, trim)
  measure.py      run phase 1 on a rendered buffer; flatten for the rule engine
  judge.py        compare two problem sets -> helps / harms / neutral, with reasons
  search.py       per-move strength search + final whole-chain check
  scale.py        scale one DspOp to a strength; re-run arbiter._guard
components/worker/app/automix_actor.py      dramatiq actor, mirrors fix_rack_actor
components/bff/.../Endpoints/AutoMixEndpoints.cs   POST /api/reports/{jobId}/automix
```

### Data

- `RackPreset.source = 'automix'` (migration + shared-model mirror).
- `coach_meta.verification`: per move `{problem_id, decision: kept|dropped,
  strength, reason, before, after}`, plus `overall {before, after, verdict}`.
- Feature flags (idempotent seed migration): `automix_enabled`,
  `credit_cost_automix`, `automix_pro_monthly_cap` (unset = unlimited).

### Tasks, in order

```yaml
Task 1 — Measure cost before committing to the design:
  - Time phase 1 on a 5-minute WAV on the worker. Record it in this PRP.
  - Decide: search on the full track, or on a representative excerpt with one
    full-track final check. A run is roughly (moves x 3) + 2 measurements.

Task 2 — Renderer + parity harness:
  - Implement the five modules with scipy.
  - Parity test: fixed test signals rendered by the browser chain (captured
    once via OfflineAudioContext, committed as fixtures) vs the renderer.
    State the tolerance per module. If the compressor cannot meet it, record
    the gap and surface it in the UI copy — do not hide it.

Task 3 — Scaling:
  - scale.py: gain-like params scale linearly in dB toward neutral; filters
    scale by gain, not frequency; compressor scales threshold/ratio toward
    unity; width scales toward 100%. Re-apply arbiter._guard after scaling.

Task 4 — Judge:
  - Match problems across runs by problem_id. Severity ordering from the
    existing scoring module. Ignore suspected=True detectors. Loudness-match
    before measuring, except for loudness/clipping-category moves.

Task 5 — Search:
  - Greedy, chain order, strengths [0.5, 0.75, 1.0], gentlest passing wins.
  - Final whole-chain check against the original.
  - Hard cap on total measurements per run; on hitting it, keep what is proven.

Task 6 — Actor:
  - Own queue lane for batch DSP (analysis-paid), never 'ai' or 'coach'.
  - 3-phase tx. Idempotent: replace any prior automix preset for the version.
  - Fail-closed: any error -> no preset written. BFF refund path covers it.

Task 7 — BFF endpoint + pricing:
  - Copy FixRackEndpoints' charge / in-flight / idempotency / refund flow.
  - Pro: unlimited unless automix_pro_monthly_cap is set.
  - "No verified improvement" must refund. Decide the mechanism (worker
    writes a marker the BFF reads, or the worker refunds) in this task.

Task 8 — Frontend:
  - AutoMix action with CostTag, progress state, and the verification report.
  - Loads into the Listen rack through the existing preset path.
  - Copy states the limits. No score, no grade.

Task 9 — Docs: README feature list, CLAUDE.md worker actor roster.
```

## Validation

```bash
pytest -q components/worker/tests/            # renderer, scale, judge, search, actor
pytest -q components/analysis/tests/          # run_pipeline goldens unchanged
cd components/bff && dotnet build && dotnet test
cd components/frontend-spectr-v2 && npx tsc -b && npm run lint && npm run build && npx vitest run
```

Required tests beyond the usual three per unit:

- Coach Mix golden: `synthesize` output unchanged by this work.
- Judge: a move that fixes its target but trips another detector is dropped.
- Search: a move that overshoots at 100% is kept at a lower strength.
- Final check: a chain no better than the original yields no preset + refund.
- Endpoint: concurrent requests charge once (same shape as
  `Coach_Mix_Concurrent_Requests_Charge_Once`).
- Live pass: one real track end to end on the local stack, comparing the
  audition by ear against the report.

## Risks

| Risk | Mitigation |
|---|---|
| Server render differs audibly from the browser audition | Parity harness with stated tolerance; say so in the UI |
| Cost per run is high and Pro is unlimited | Task 1 measures it first; `automix_pro_monthly_cap` and `automix_enabled` flags |
| "Verified" overclaims: numbers improved, track may not sound better | Copy says measured, not heard; audition remains the decision point |
| Only two genre profiles define "better" | Out of scope here; genre-profile work is tracked separately and raises AutoMix's value directly |
| Batch DSP starves interactive chat | Dedicated lane, never 'ai' or 'coach' |
| Greedy search misses a better combination | Accepted for v1; final whole-chain check prevents a net-worse result |

## Explicitly out of scope

- Per-stem processing and re-summing (needs server-side mix rendering).
- Proposing alternative moves the rules did not suggest.
- A target-seeking mode against a reference track.
- Any downloadable processed audio.
- Changes to Coach Mix itself.

## Anti-patterns

- Do not let AutoMix write `source='analysis'` presets; Coach Mix replaces those.
- Do not judge with a `suspected` detector.
- Do not compare candidates at different loudness.
- Do not persist a chain that failed the final check "because some moves helped".
- Do not mock the renderer in the search tests; use short real buffers.
