# PRP — Structure detection: "runs in the background" UX + reliability

Status: not started (written 2026-12-02; **revised the same day after a log review of the local
worker logs and production** — see "Log review" below). Branch: `solo` (main dev line — see memory
`merge-flow-develop-solo`).
Confidence (one-pass): **7/10** — all touch points located. Unknowns: the measured
memory-vs-duration curve (Task 6 measures it), and whether failed structure-job rows leak into job
lists (Task A step 5 checks it).

**Priority order: Task A (production) → Task C (unlock the report sooner) → Task B (CPU cap +
time limits) → Tasks 1–7.** Task A is
what every production visitor hits on their first upload; it must ship even if nothing else does.


## Execution status — 2026-12-02 (implemented, NOT archived)

Code, tests and docs are done and uncommitted on `solo`. Gates: BFF 815, worker 924,
analysis 344 (goldens unchanged), shared 41, workerdash 112, frontend 1783 + tsc/lint/build — all pass.
Verified live in dev: early unlock at 75 s, the "Still analyzing — n of m" notice (counts up,
survives reload, shows on other tabs, resolves to "all in"), calm Arrangement step, zero
`TimeLimitExceeded`, and the switch-off path (Phase 7 `unavailable`, one job row).

Still open, which is why this file is not in `archive/`:
- A structure run that finishes: the 614 s track ran 16 min, then the Docker engine died
  (host short of memory; numbers in docs/runbook.md "Structure detection switch"). So
  "second run shows no `Downloading:`" and the `too_long` guard were not seen live (unit-tested).
- Retry not exercised live (no specialist failed); covered by BFF + frontend tests.
- Committed as `a7cb0be` (not pushed).

Deployed 2026-12-02 (`8dfa3ed`, CI run 47017081856). Post-deploy prod check PASSED: one real
upload (showcase account, job `0d65dffd`) finished in 4 min; Phase 7 `unavailable`, no error text,
one job row for the version, failed-job count still 8; the report says "Structure mapping isn't
available on this server".
NOT seen in prod: the "Still analyzing — n of m specialists" notice, because no specialist ran —
every prod LLM call fails 404 (`claude-sonnet-4-5` retired 2026-11-30). Separate problem, not
caused by this PRP; recheck the notice in prod once the model id is fixed.

Done 2026-12-02 with the owner's OK: prod data repair. 7 analyses (one more than planned) had
Phase 7 `failed` with a server path in `arrangement_error`; all now `unavailable` with the
error text removed. Backup of the whole `analyses` table is on the VM at
`~/repair-2026-12-02-analyses-phase7.sql.gz`. The 8 failed structure job rows were left; the
vehicle-job filter hides them once this is deployed.

## Goal

1. Nobody sitting on the live analysis page thinks it's broken because the **Arrangement** step
   (allin1 structure detection, minutes on CPU) is still going. The page says plainly that it runs
   in the background, may take a few minutes, doesn't hold up the report, and invites them to go
   to the report.
2. Structure detection on long tracks stops dying silently at the memory cap. When it can't run,
   the user is told the truth ("too long for structure detection here"), not "I couldn't detect a
   clear structure".
3. Ship the already-written fix: a saved reference whose audio file is missing no longer fails the
   whole analysis.
4. allin1 stops re-downloading ~80 MB+ of model weights on every run.
5. **Production first upload never shows a failed arrangement or a raw server error.** Where the
   detector can't run, the arrangement settles as "not available" immediately: no spinner, no
   retries, no failed job row, no exception text on screen.
6. Structure detection stops starving the AI calls: specialists and coach replies no longer time
   out while allin1 runs, and their time limits are consistent with their retry budget.

## Guiding principle (owner, 2026-12-02) — transparency comes first

**The most important requirement of this PRP: the user can always tell what is going on.** Every
surface must say, in plain words, what is finished, what is still running, and what could not be
done. Specifically:

- Unlocking the report early (Task C) is only acceptable because the report itself says it is
  incomplete. **If the user is on the results page while specialists are still running, the page
  must show that, and must make clear that not all findings are in yet.** A findings list that
  looks final while more are on the way is a bug.
- Nothing is silently missing: a specialist that failed, an arrangement that isn't available and
  a step still in the background each get a visible, honest label.
- When in doubt between a quieter UI and a clearer one, choose the clearer one.

If any task below conflicts with this, this section wins.

## Why — what happened on 2026-12-02 (from `data/logs/worker/runs/2026-12-02/`)

- Track: 614 s (10:13) MP3 + 47 stems + .als, genre hint Trance. Song version `ca2a0e14-…`.
- **Run 1** (`analyze_audio_job` msg `df44d512`, job `a393c215`): failed 3× in 0.03 s each with
  `FileNotFoundError: data/audio/reference/cdc607b3-…/source.mp3`. The job used saved library
  reference "Magnetic Fields" (`reference_tracks.cdc607b3`). Its row existed but its audio didn't;
  local audio only survives for Oct-2026 uploads (memory `merge-flow-develop-solo`). In
  `tasks_dramatiq.py` the reference's `validate_source` arm caught only `InvalidFileError`, so the
  missing file was fatal and retried pointlessly. **Fixed in `86460d1` (Task 0).**
  All three library reference rows had dead files. They were deleted from the dev DB, with a backup
  at `output/worker/2026-12-02_dead-reference-rows/reference_tracks_backup.sql`.
- **Run 2** (job `2da12a63` → analysis `f406eef8`): analysis OK in 188 s. `detect_structure_job`
  (structure job `24cb77f9`) then ran **538 s** on the one-thread batch pool:
  - demucs separation ≈ 6 min at ~1.7 s of audio per second, 300–560 % CPU, peak ~2.9 GiB;
  - spectrograms took 15 s;
  - the allin1 model stage was then **OOM-killed at the 4 GB cap**
    (`Deferred structure detection failed: structure detection ran out of memory (limit 4g)`).
  - `detect_structure_and_rescore` folded that into `structure.available=False` → Phase 7
    `arrangement_status="unavailable"` → the UI said "Couldn't detect structure" and the coach said
    "I couldn't detect a clear structure". **Both are untrue:** the detector crashed, the track is
    fine.
- While it ran, the live page showed a **spinner** on the Arrangement card ("IN BACKGROUND —
  Detecting structure in the background…"). The coach said "the arrangement fills in when it
  lands". The owner read that as "stuck" (screenshot in the request: Arrangement card spinning,
  dock "Static analysis complete · 8 of 9 steps ran", AI specialists "picking who to consult…",
  CTA greyed).
- Every run's container log showed a fresh download of `htdemucs` (80.2 MB) and the HF-hub
  allin1 weights. `docker run --rm` with no cache mount (`docker_allin1.py:320`).

### Log review (2026-12-02, local `data/logs/worker/runs/2026-11-24…12-02` + production)

**P1 — production: every real upload ends in a failed arrangement with a raw error.**
- All 11 real analyses in prod completed. After each one, the background `detect_structure_job`
  failed: 8 of the 19 `analysis_jobs` rows in prod are these failures
  (`[Errno 2] No such file or directory: '/data/audio/<user>/<id>/source.flac'`; the worker-free
  log also shows `soundfile.LibsndfileError: Error opening …` ×24).
- 6 analyses carry `arrangement_status='failed'` with that raw path in `arrangement_error`. The
  live page renders it verbatim: "The background structure job failed ([Errno 2] No such file or
  directory: '/data/audio/…'). … re-analyze to try again." Re-analyzing can never help.
- Cause 1: `structure_actor.py` builds `file_abs = Path(LOCAL_ROOT) / version.file_path` — local
  disk only. Prod audio lives in R2; `analyze_audio_job` uses `object_store.resolve_local`, this
  actor doesn't.
- Cause 2: even with the file, prod can't launch allin1 (no docker CLI / socket in the worker
  image, `infra/compose.prod.yml:190-203`).
- The job retries before giving up, so the Arrangement card spins for a minute or more first
  (failed rows land 20 s – 4 min after the analysis).
- **This corrects an earlier claim in this PRP** that prod "resolves Phase 7 to `unavailable`
  within seconds". It does not; it fails.

**P2 — AI calls time out while allin1 runs (local; any host that can run allin1).**
- 13 `TimeLimitExceeded` runs on 11-24 and 12-02 (`run_specialist`, `coach_reply`,
  `run_arranger`, including retries). Every one overlapped a `detect_structure_job`; the same
  actors outside those windows succeeded (specialists 49–169 s, triage 24–30 s).
- 12-02 13:55–14:07: 3 of 4 specialists failed twice and a coach question got no answer; the CTA
  stayed greyed ~12 min (only the 4-min "Open report now" valve offered a way out).
- Cause 1: the allin1 container is not CPU-capped (measured 300–560 % CPU on a 12-CPU Docker VM)
  and starves the `claude` CLI subprocesses.
- Cause 2: limits don't add up. `run_specialist` / `coach_reply` / `run_triage` have
  `time_limit=180_000`. The gateway allows `llm_timeout_s=120` per attempt ×
  (`LLM_MAX_RETRIES=2` + 1) attempts × up to 2 models (`gateway.py:417-428`) = up to 720 s.
  The actor is killed mid-retry.
- Prod: 158 LLM calls, all `ok`. But the slowest specialist call took 106 s (avg 58 s), so one
  retry there breaks the 180 s limit too.

**P3 — structure detection has not succeeded once locally since 11-24.** 5 of 5 runs OOM-killed at
4 GB after 450–940 s each (11-24 ×2, 11-25, 12-02 ×2), each one blocking the batch worker and
causing P2.

**Harmless / already handled:** missing reference (fixed `86460d1`); 3 `died` runs on 11-24 (stack
restarted mid-run); prod Redis socket timeouts that reconnect; `RuntimeError: Event loop is closed`
on httpx cleanup in worker-paid (×5, noise); scanner probes for `/api/.env` → 404. **Unchecked:**
one failed ACME challenge for `www.spectrmix.com` in the Caddy log.

Facts the design leans on (verified in code):
- **The arrangement never gates the CTA.** `AnalysisDock.ctaReady = complete && stage.complete`
  (specialists only). Users already *can* leave; they're just not told to.
- **Phase 7 does not move the score.** `finalize_result` takes `overall_score` from phase 3
  `total_score` (`analysis/src/audio_analysis/pipeline.py:~176`).
- **The full report does not render Phase 7.** Only the live page (`analysisModalData.ts`,
  `coachPhaseLines.ts`) and the Listen rack (`listen-rack/trackFromAnalysis.ts`, section data) read
  it. `useJobResults` keeps polling while it's pending (`api/hooks.ts:543-590`). So "go to your
  report, nothing is missing" is honest.
- **Prod can't run allin1 at all today.** The worker image has no docker CLI and no docker.sock
  (`infra/compose.prod.yml:190-203`). Today that surfaces as a *failed* job with a raw error (P1
  above); after Task A it settles as `unavailable` at analysis time. The slow path is dev/self-host
  only, but the copy must be right for both.
- **Anon jobs already skip the structure follow-up** (`tasks_dramatiq.py` Phase D,
  `if version_id is not None and user_id is not None`). Check what Phase 7 status those end with
  (prod has 2 `unavailable` rows) — it's the precedent for "detector off".

## What

### User-visible behaviour (live analysis page — `AnalysisCompleteModal` and children)

While Phase 7 is `pending`:

- **Arrangement step card:**
  - No spinner. Use a calm "background" indicator: a slow-pulsing dot in the muted accent, not the
    rotating `.spin`.
  - Tag stays `IN BACKGROUND`.
  - Detail: `Mapping song structure — can take a few minutes`.
  - Note (`row.note`): `Runs in the background and doesn't hold up your report — open it any time.`
    The old note said "the **score** fills in", which was wrong: it isn't the score.
- **Dock:** a third stage row under "AI specialists", only while Phase 7 is pending and static
  analysis is complete:
  - `Arrangement` · `running in the background — won't hold up your report`, with the same calm
    dot.
  - When it settles, the row disappears (scored) or shows its terminal text (see failure copy).
- **Coach line `p7:pending`:**
  `Structure mapping keeps running in the background — it can take a few minutes on a long track. You don't need to wait for it.`
- **Coach closer** (`CLOSER_PARTS`) while Phase 7 is still pending: insert one sentence before
  "Let's go to the":
  `The arrangement is still mapping in the background — no need to wait for it. `
  The closer's id stays `CLOSER_ID`, but its content changes when Phase 7 settles. Check how
  `useLiveNarration` treats a changed message with the same id: it's append-only per job. If it
  freezes content by id, give the pending variant its own id (`all-done:bg`) and keep it last via
  the existing "closer is always last" rule. Don't fork the closer logic.
- **CTA gating changes (owner-approved 2026-12-02, Task C).** "Open full report" unlocks when
  static analysis is complete AND (the first specialist has settled OR 75 s have passed), instead
  of waiting for every routed specialist. Remaining specialists show as "still working" and keep
  running after the user opens the report. A failed specialist gets a Retry button. The
  120 s/240 s "Open report now" valve is removed (superseded). The arrangement never gated and
  still doesn't. The no-close-affordance ruling is unchanged.

When Phase 7 settles as **failed** (new: OOM / too-long / timeout / crash):

| `arrangement_error_code` | step detail | note | coach `p7:settled` |
|---|---|---|---|
| `too_long` | `Track too long for structure mapping here` | `Structure mapping is skipped above {N} min on this server. Everything else in the report is complete.` | `This track's too long for my structure mapper here, so the arrangement isn't graded — everything else is in.` |
| `out_of_memory` | `Structure mapping ran out of memory` | `Long tracks can exceed the structure mapper's memory budget. Everything else in the report is complete.` | `My structure mapper ran out of memory on this one, so the arrangement isn't graded — everything else is in.` |
| `timeout` / `error` / absent (legacy `failed`) | `Couldn't map structure` | existing text, but drop "re-analyze to try again" for `too_long`/`out_of_memory` (retrying won't help) | `Structure mapping didn't finish, so the arrangement isn't graded — everything else is in.` |

`unavailable` (detector not installed — prod today) keeps its current copy. It's a real, expected
state (G6 note in `analysisModalData.ts:301-307`), but change the coach line from "couldn't detect
a clear structure" to `Structure mapping isn't available on this server, so the arrangement isn't graded.`
Reason: "couldn't detect" blames the track.

### Backend behaviour

**Structure detection on/off switch (Task A).**
- New env `STRUCTURE_DETECTION_ENABLED` read by the worker. **Default off.** Prod compose sets it
  explicitly to `0` on every worker service. Dev turns it on in `components/worker/.env` only after
  Task 6's measurements (until then it's off locally too — P3: it has failed 5 of 5 times).
- When off: `analyze_audio_job` does NOT enqueue `detect_structure_job` and creates no structure
  `AnalysisJob` row. Phase 7 must be persisted as `unavailable` in the SAME write as the analysis
  (never `pending`), so the page shows the settled state the moment the analysis completes.
- When on: `detect_structure_job` resolves the audio with `object_store.resolve_local` (and
  `cleanup_all` in a `finally`), exactly like `analyze_audio_job`.
- **No exception text reaches the user.** `arrangement_error` stores a short safe reason from a
  fixed set (never `str(exc)`, never a path); the raw exception goes to the run log and
  `analysis_jobs.error_message` only. The frontend renders copy by `arrangement_error_code` and
  never prints `arrangement_error`.

**CPU cap + consistent time limits (Task B).**
- `DockerAllin1` adds `--cpus <n>` from env `ALLIN1_CPUS`; default `max(1, os.cpu_count() // 2)`;
  `""`/`0` disables the flag.
- LLM actor limits must cover the gateway's retry budget: a timeout is retried at most once per
  call, and each LLM actor's `time_limit` is derived from settings
  (`(2 × llm_timeout_s + 60) × 1000`, the pattern `arranger_actor.py:205` and
  `_structure_time_limit_ms` already use) instead of the hardcoded `180_000`.

**Typed failures, duration guard, memory, cache (Tasks 1–3, 6).**

- `detect_structure_and_rescore` records **why** detection failed. `structure` gains
  `error_code ∈ {"out_of_memory","timeout","too_long","error"}` plus a short human `reason`.
  `Allin1Unavailable` stays `available=False` with no `error_code`, so it stays `unavailable`.
- `phase7_arrangement` maps `structure.available is False and structure.error_code` →
  `arrangement_status="failed"`, `arrangement_error=<reason[:500]>`,
  `arrangement_error_code=<code>`. No `error_code` → `unavailable` (unchanged), so
  `run_pipeline` output and its golden snapshots stay byte-identical, because the pipeline never
  produces an `error_code` on the non-deferred path.
- **Pre-flight duration guard:** `DockerAllin1.analyze` (or `detect_structure_and_rescore` just
  before it) reads `ALLIN1_MAX_SECONDS`. Default `0` means off. When the track is longer, it
  resolves immediately as `too_long` instead of burning ~9 min of batch-pool time and then OOMing.
  Duration comes from Phase 1 `duration_seconds` in `prior_result` (no decode needed).
- **Memory cap (dev):** set `ALLIN1_MEMORY_LIMIT=8g` in `components/worker/.env` (gitignored;
  loaded by `app/dramatiq_app.py:23-30`). The Docker VM here has 16.7 GB / 12 CPU
  (`docker info`). Leave the code default at `4g` (laptop-safe, deliberate: G4 fix1 #3) and leave
  prod's `1g` alone (prod can't launch allin1 anyway).
- **Model cache:** mount a named volume into the container's cache dir so torch-hub
  (`/root/.cache/torch/hub`, seen in the container log) and HF-hub (`/root/.cache/huggingface`)
  weights persist:
  - env `ALLIN1_CACHE_VOLUME`, default `spectr-allin1-cache`; `""` disables;
  - flag `-v spectr-allin1-cache:/root/.cache`.
  - The batch pool is one-thread (one container at a time), so there are no concurrent cache
    writers.

### Success criteria

- [ ] **Task A:** with `STRUCTURE_DETECTION_ENABLED` unset/0, a completed analysis has Phase 7 `unavailable` in its first persisted `final_json`, no `detect_structure_job` message is enqueued and no second `analysis_jobs` row is created (worker test). With it on and the file only in object storage, the actor fetches it (test with `resolve_local` patched).
- [ ] **Task A:** no code path writes `str(exc)` or a filesystem path into `arrangement_error`; the live page shows no text from `arrangement_error` (vitest: a `failed` row with a path-bearing `arrangement_error` renders none of it).
- [ ] **Task A:** after deploy, one real upload in prod: the Arrangement card shows the settled "not available" state immediately, and `select status, count(*) from analysis_jobs group by 1` gains no new `failed` row.
- [ ] **Task C:** with static analysis complete, the CTA is enabled as soon as one specialist settles or 75 s pass, while the specialists row still shows progress; opening the report early does not stop the remaining specialists (they land in the Coach tab without a reload); a failed specialist shows Retry and a retry replaces the failure marker; no "Open report now" link remains.
- [ ] **Transparency (Task C step 9):** opening the report with specialists still running shows the page-level "Still analyzing — n of m specialists have reported" notice on every tab, a "still working" placeholder at the end of the findings list, and "so far" on finding counts; findings appear without a reload; when the last one settles the notice resolves to complete (or to "n didn't finish" with Retry). Verified live in a browser, not only in unit tests.
- [ ] **Task B:** the allin1 `docker run` command contains `--cpus` (test in `test_docker_memory_cap.py` style); no hardcoded `180_000` left on LLM actors; a test pins `time_limit >= 2 × llm_timeout_s`.
- [ ] **Task B (live, dev, structure detection on):** run an analysis with 4 routed specialists while allin1 runs — zero `TimeLimitExceeded` in `data/logs/worker/runs/<today>/`.

- [ ] Task 0 (reference fix) committed with its 4 tests; `pytest components/worker/tests/test_analyze_audio_job_reference.py` green (16).
- [ ] Live page with Phase 7 pending shows no spinner on Arrangement, shows the dock row and new copy. With specialists settled, the CTA is primary and the closer has the "no need to wait" sentence.
- [ ] An OOM'd structure job lands as `failed` + `arrangement_error_code="out_of_memory"`, and the page/coach show the out-of-memory copy, not "couldn't detect a clear structure".
- [ ] `ALLIN1_MAX_SECONDS` set below a track's length → Phase 7 settles as `failed/too_long` in < 5 s, and the container is never started (log shows no `docker run`).
- [ ] Second structure run on the same machine shows no `Downloading:` lines in `docker logs`.
- [ ] Live re-run of the 614 s track (version `ca2a0e14`) with `ALLIN1_MEMORY_LIMIT=8g`: Phase 7 `scored`, OR (if the measured peak says 8g isn't enough) `failed/out_of_memory` with honest copy and the measured number recorded in the runbook.
- [ ] Golden snapshots (`analysis/tests/integration/test_phase_snapshots.py`) unchanged.
- [ ] Dev-loop gates pass for touched files; `./scripts/test-changed.ps1 -Full` before calling it done.

## All needed context

```yaml
# ── live page (frontend-spectr-v2/src/features/results/) ──
- file: AnalysisCompleteModal.tsx         # page shell; header comment = owner rulings (no close, CTA gating). Passes `steps` to AnalysisDock.
- file: AnalysisDock.tsx                  # dock rows + CTA; add the Arrangement row here (derive from steps: a step with state 'background').
- file: AnalysisStepList.tsx:47-75        # tagText ('in background') + StepCard: `spinning = running || background` → split background out.
- file: AnalysisCompleteModal.module.css  # .spin (517), .step.st_background .spin (613), .queuedDot (733) — add a calm pulsing dot class; respect the prefers-reduced-motion block (~812).
- file: helpers/analysisModalData.ts:283-320  # Phase 7 row: pending/failed/unavailable/scored copy. Add error_code branches.
- file: helpers/coachPhaseLines.ts:139-153    # arrangementLine — p7:pending / p7:settled copy.
- file: helpers/coachNarration.ts:15,55-64    # CLOSER_ID / CLOSER_PARTS; narrate() decides when the closer is earned.
- file: useLiveNarration.ts                   # append-only per-job chat log — check how a changed message with an existing id is handled BEFORE choosing the closer approach.
- file: helpers/liveRun.ts:40-45,153          # LiveStepState 'background' comes from row.pending.
- file: api/types.ts:1085-1110                # Phase7Data: add arrangement_error_code?: 'out_of_memory'|'timeout'|'too_long'|'error'.
- file: api/hooks.ts:540-590                  # isArrangementPending + poll cadence (8 s × 30, then 20 s; backstop ≈ 44 min). No change needed; 'failed' already stops it.
- tests:
  - helpers/__tests__/analysisModalData.arrangement.test.ts
  - helpers/__tests__/liveRun.test.ts (66-74 background)
  - helpers/__tests__/coachNarration.test.ts
  - __tests__/AnalysisCompleteModal.test.tsx

# ── analysis package ──
- file: analysis/src/audio_analysis/pipeline.py:399-452   # detect_structure_and_rescore — the except arms to enrich.
- file: analysis/src/audio_analysis/phases/phase7_arrangement.py:44-52  # status mapping.
- file: analysis/src/audio_analysis/structure/docker_allin1.py
    why: DEFAULT_MEMORY_LIMIT + rationale (38-53), env helpers (_env_int), Allin1Unavailable (224) / Allin1OutOfMemory (232), analyze() cmd build (304-345), OOM detection (347-358), timeout → RuntimeError("allin1 timed out after …") (342-343).
- tests:
  - analysis/tests/test_deferred_structure.py (pattern: patch DockerAllin1.analyze, assert phase 7)
  - analysis/tests/structure/test_docker_memory_cap.py (pattern: _runner fakes `_run`, inspects cmd — copy for the cache-volume flag)
  - analysis/tests/integration/test_phase_snapshots.py (golden — must stay green untouched)

# ── worker ──
- file: worker/app/structure_actor.py   # detect_structure_job (queue analysis-paid, time_limit = ALLIN1_TIMEOUT+300 s); mark_arrangement_failed (194-221) writes arrangement_status='failed' + arrangement_error on give-up — set arrangement_error_code='error' there too for consistency.
- file: worker/app/tasks_dramatiq.py:295-330 + worker/app/object_store.py is_missing_object  # Task 0, already written.
- file: worker/tests/test_analyze_audio_job_reference.py  # Task 0 tests (4 new).

# ── ops docs ──
- file: docs/runbook.md "Sizing the structure-detection memory cap" (line ~223)  # add the measured memory-vs-duration table + ALLIN1_MAX_SECONDS + cache volume.
- file: .env.example:144  # document ALLIN1_MAX_SECONDS + ALLIN1_CACHE_VOLUME next to ALLIN1_MEMORY_LIMIT.
- memory: reference_allin1-docker-structure-detection.md  # perf notes (CPU ≈ 6-7 min/track; 7.6-min song = 393 s).
```

### Gotchas

- **Golden snapshots are byte-identical guards.** Only add `error_code` / `arrangement_error_code`
  on the deferred-failure path. Never add a key (even `null`) to the `unavailable` or `scored`
  shapes.
- `Allin1OutOfMemory` is a `RuntimeError` subclass, and so is the timeout. Order the except arms
  `Allin1Unavailable` → `Allin1OutOfMemory` → timeout (match `"timed out"` in the message, or
  better, raise a new `Allin1Timeout(RuntimeError)` from `analyze()`, keeping the `RuntimeError`
  base so existing callers are unaffected) → `Exception`. The same subclass-shadowing trap bit
  Task 0: write a test per arm.
- **`.rdx *` reset:** the live page portals to `<body>` precisely to avoid it (memory
  `rdx-reset-beats-css-modules`). Keep new dock and step styles in `AnalysisCompleteModal.module.css`.
- **CSS:** no inline styles (stack rule). Reduced motion: the pulse must stop under
  `prefers-reduced-motion` like `.spin` does.
- **`verbatimModuleSyntax`:** `import type` for the new union type.
- **Worker `.env` is read only at process start.** Restart the batch worker (or the whole stack via
  `./scripts/start-spectr.ps1`) after editing it. It also picks up Task 0, which is likewise not
  live until a restart.
- Docker on this box: call `C:\Program Files\Docker\Docker\resources\bin\docker.exe` explicitly
  (memory `docker-shadow-system32`).
- `docker run -v <name>:/root/.cache` auto-creates the named volume. On a host where it can't be
  created, `docker run` fails with a non-137 exit → `RuntimeError` → `error`. Acceptable, but test
  that `ALLIN1_CACHE_VOLUME=""` omits the flag.

## Implementation blueprint (in order)

**Task A — production: settle the arrangement honestly (DO FIRST).**
1. *Switch.* Add `structure_detection_enabled()` (env `STRUCTURE_DETECTION_ENABLED`, truthy set
   `1/true/yes/on`, default False) next to the other worker env helpers. In
   `tasks_dramatiq.analyze_audio_job` Phase D, gate `_enqueue_structure_detection` on it (keep the
   existing `version_id`/`user_id` guard). `_enqueue_arrangement_prep` is NOT gated — Arrange's
   song map is separate and works.
2. *Settled state when off.* The pipeline runs with `defer_structure=True`, which leaves Phase 7
   `pending`. When the switch is off, resolve it before the Phase C insert. In `audio_analysis`
   factor the tail of `detect_structure_and_rescore` (patch Phase-1 `structure`, then
   `rerun_single_phase(7, …)`) into a helper, e.g.
   `resolve_structure(file_path, prior_result, structure)`, and export a thin
   `mark_structure_unavailable(file_path, prior_result, reason)` that calls it with
   `{"available": False, "reason": reason, "segments": [], "beats": []}`. Call it **inside Phase B,
   right after `run_pipeline`, while `file_abs` is still resolved** — prod's `LibsndfileError`
   shows the Phase-7 re-run opens the audio, and in prod the file only exists locally during
   Phase B (fetched temp). First read how anon jobs end up `unavailable`; if a cheaper existing
   path produces that shape, reuse it. `run_pipeline`'s own output must not change (goldens).
3. *Actor file resolution.* `structure_actor.detect_structure_job`: replace the
   `Path(LOCAL_ROOT) / version.file_path` join with `object_store.resolve_local(...)`, track the
   fetched temp, `object_store.cleanup_all` in `finally`. A missing object
   (`object_store.is_missing_object`, added in `86460d1`) is terminal: settle `failed` with code
   `error`, do not raise (no retry).
4. *Safe errors.* `mark_arrangement_failed(aid, error)` currently writes `error[:500]` (the raw
   exception) into `arrangement_error`. Change its callers to pass a fixed safe reason
   (`"structure detection did not finish"`), set `arrangement_error_code="error"`, and keep the
   raw text in the log / `job.error_message`. Frontend (`analysisModalData.ts` case 7 `failed`
   branch): stop interpolating `d.arrangement_error`; copy comes from the code table in "What".
   This subsumes Task 4.
5. *Job-row leak check.* Structure jobs are plain `AnalysisJob` rows with no kind column. Check
   whether a failed one shows up as a failed analysis in `GET /api/jobs`
   (`JobEndpoints.cs:~178-200`, used by `useJobs` in `api/hooks.ts:526`) and the reports list
   (`ReportsEndpoints.cs:~92`). If it does, exclude jobs that have no `analyses` row when the same
   version has a completed job. Add a BFF test either way that pins the behaviour.
6. *Prod config.* `infra/compose.prod.yml`: add `STRUCTURE_DETECTION_ENABLED: "0"` to the worker
   env anchor with a comment pointing here; `.env.example` documents it.
7. *Prod data repair (needs the owner's OK at execution time — it writes to the prod DB).* The 6
   analyses with `arrangement_status='failed'` and a path in `arrangement_error`: rewrite Phase 7
   to `unavailable` and remove `arrangement_error`. Take a `pg_dump` of those `analyses` rows
   first. The 8 failed structure `analysis_jobs` rows: delete only if step 5 shows they leak;
   otherwise leave them.
8. Tests: worker (`switch off → no enqueue, phase 7 unavailable`; `switch on → enqueue`; actor
   uses `resolve_local`; missing object → no raise, settled failed), analysis
   (`mark_structure_unavailable` shape; goldens untouched), frontend (no raw error text).

**Task B — stop structure detection starving the AI calls.**
1. `docker_allin1.py`: `self.cpus` from `ALLIN1_CPUS` (default `max(1, os.cpu_count() // 2)`;
   validate as a positive number, bad value → default, same style as `_validate_memory_limit`);
   `cmd += ["--cpus", str(self.cpus)]` when set. Tests alongside the memory-cap tests.
2. `gateway.py:417-428`: `LlmTimeoutError` retries at most once per call (rate-limit / server
   errors keep `llm_max_retries`). Read the loop first — it also iterates fallback models; a
   timeout on the default model should not be followed by 3 more attempts on the fallback.
3. `verdict_actor.py:196`, `coach_actor.py:374`, `triage_actor.py:64` (and `generate_fix_rack` if
   it has the same literal): replace `time_limit=180_000` with a shared helper
   `llm_actor_time_limit_ms()` = `(2 × settings.llm_timeout_s + 60) × 1000`. Check
   `tests/test_actor_queues.py` and any test pinning the old value.
4. Frontend: `SETTLE_WAIT_MS` (240 s, `AnalysisCompleteModal.tsx:93`) stays below the new worst
   case (300 s) on purpose, so the valve still opens before a doomed specialist gives up.
5. Docs: `ALLIN1_CPUS` in `.env.example` + runbook sizing section.

**Task C — unlock the report sooner (APPROVED by the owner 2026-12-02; supersedes the earlier
ruling that the CTA waits for every routed specialist).**
1. *Early-ready rule.* In `AnalysisCompleteModal.tsx` compute
   `reportReady = complete && (stage.complete || firstSettled || waitedLongEnough)` where:
   - `firstSettled` = at least one routed specialist is `done` or `failed`
     (`stage.settled >= 1`), or the plan is ready with `stage.total === 0`;
   - `waitedLongEnough` = `EARLY_OPEN_MS = 75_000` since static analysis completed (use the
     existing 1 s clock; export the constant next to `PLAN_WAIT_MS`). This also covers Triage
     itself being slow ("picking who to consult…").
   Pass `reportReady` to `AnalysisDock` and use it for the CTA's `disabled` / `data-ready` /
   `title` instead of `ctaReady`. Put the rule in a pure helper (e.g.
   `helpers/report-ready.ts`) so it's unit-testable.
2. *Dock while specialists are still running.* The "AI specialists n/m" row keeps its spinner and
   count after the CTA unlocks, with meta `still working — they'll appear in your report as they
   finish`. The CTA label stays "Open full report".
3. *Valve.* `PLAN_WAIT_MS` / `SETTLE_WAIT_MS` and the "Open report now" link become redundant
   (75 s is always earlier). Remove them and their tests rather than leaving dead code.
4. *Coach closer.* `coachNarration.ts:219` earns the closer on `stage.complete`. Earn it on the
   same `reportReady` rule, with an early variant while specialists are running:
   `We have enough to get started — the rest of the specialists will keep reporting in the full
   report. Let's go to the [Full Report].` Same id question as the arrangement variant in Task 5
   step 6 (read `useLiveNarration.ts` first; handle both variants one way).
5. *The report must keep working after an early open.* `ReportView` owns the specialist polling
   and auto-run (`useSpecialistRuns`); confirm that dismissing the page early (`dismissModal`)
   does not stop the polling or the auto-run of specialists not yet dispatched, and that tiles in
   the Coach tab show running → done without a reload. Add a test if none covers it.
6. *Retry on a failed specialist.* On the live page's specialist stage
   (`AnalysisCompleteStage.tsx`) and wherever the report shows a failed specialist tile, a failed
   row gets a `Retry` button wired to the existing `specialistRuns.runSpecialist`
   (`ReportView.tsx:489`, `useRunSpecialist` in `api/hooks.ts:679`, `POST …/verdicts/run/{slug}`).
   One retry click per failure state; disabled while that slug is running. Check the server side
   first: a re-run must replace the `Specialist failed` marker verdict, and with credits ON a
   retry must not charge twice (`spend:specialist:{analysisId}:{slug}` is idempotent — confirm a
   failed run was refunded or never charged).
7. Update the header comments in `AnalysisCompleteModal.tsx` and `AnalysisDock.tsx` (they state
   the old ruling).
9. ***Results page: "not all findings are in yet" (REQUIRED — the guiding principle).*** Today
   the only sign on the report is a small header pill ("3 specialists running…",
   `SpecialistsRunning.tsx` via `SongHeader.tsx:76`). That is not enough. While
   `specialistRuns.running.size > 0` — or the routing plan lists specialists that have not been
   dispatched or settled yet, or the plan itself has not arrived — `ReportView` shows:
   - **A page-level notice above the tabs**, visible on every tab, `role="status"`:
     `Still analyzing — {done} of {total} specialists have reported. More findings will appear
     here as they finish.` Before the plan arrives: `Still analyzing — choosing which specialists
     to consult. Findings will appear here as they finish.` Reuse the existing banner pattern
     (`DegradationBanner` / `DepthBanner`) for layout; it is informational, not a warning tone.
   - **On the Findings tab and the Coach tab's findings/Fix Rack area:** a placeholder row at the
     end of the list, `{n} more specialists still working: {names}` with the running indicator,
     so the list never looks final. The Findings tab badge shows the count with a "+" or a small
     running dot while incomplete.
   - **Counts and summaries that depend on findings** (e.g. "8 findings", severity totals, any
     "top issues" summary) carry "so far" while incomplete: `8 findings so far`.
   - **When the last specialist settles:** the notice changes to
     `All {total} specialists have reported.` for a few seconds (or until dismissed), then goes
     away; placeholders disappear; "so far" drops. If any failed:
     `{ok} of {total} specialists reported — {failed} didn't finish.` with the Retry action from
     step 6, and this version of the notice stays until retried or dismissed.
   - **New findings arriving must be noticeable but not disruptive:** they append (no reordering
     of what the user is reading), with the existing arrival styling if there is one.
   - Derive all of this from ONE helper (e.g. `helpers/findings-completeness.ts` →
     `{ state: 'planning' | 'running' | 'complete' | 'partial', done, total, failed, pending: [slugs] }`)
     built on `deriveSpecialistStage`, so the live page, the report notice, the tab badge and the
     placeholders can never disagree.
   - This applies whenever specialists are running on the report — also after a manual
     "run more specialists" or a Retry — not only after an early open. For a manual run the
     notice reads `{n} specialists running — new findings will appear here as they finish.`
   - `.rdx *` reset: the notice lives inside `ReportView`'s `.rdx` subtree, so write its styles as
     `.rdx .prefix-*` global rules or it loses its margins (memory `rdx-reset-beats-css-modules`).
   - Guests / degraded (rule-engine-only) reports: if no specialists are routed at all, show no
     "still analyzing" notice — don't imply more is coming when it isn't.
10. *The coach must not present a partial picture as final.* If the user chats with the coach
    while specialists are still running, check what context `coach_reply` gets; if it only sees
    the verdicts so far, the opening brief / reply should say so (one line: "some specialists are
    still reporting"). If this turns out to need worker changes beyond a prompt line, note it as
    a follow-up rather than expanding this PRP.
8. Tests (steps 1–7): helper (`complete` + 0 settled + 74 s → not ready; 75 s → ready; 1 settled → ready;
   not `complete` → never ready); modal test (CTA enabled with 1 of 4 settled, specialists row
   still spinning; no valve link rendered); closer variant; retry button calls `runSpecialist`
   with the slug and is disabled while running.
   Tests (step 9): the completeness helper for each state; `ReportView` with 1 of 4 settled shows
   the notice, the placeholder row and "so far"; with all settled shows none of them; with one
   failed shows the partial notice with Retry; with no routed specialists shows nothing.

**Task 0 — reference fix: DONE, committed `86460d1` (2026-12-02). Nothing to do; listed for context.**
Files: `components/worker/app/object_store.py` (`is_missing_object`),
`components/worker/app/tasks_dramatiq.py` (reference arm: `InvalidFileError` first, then
`Exception` → `is_missing_object` → drop reference + clear `bump_reference_id`, else re-raise),
`components/worker/tests/test_analyze_audio_job_reference.py` (+4 tests: missing reference dropped;
missing mix still fails; invalid reference still dropped / arm order; `is_missing_object` table).
Run the test file, then commit on its own:
`fix(worker): drop a reference whose file is missing instead of failing the analysis`.

**Task 1 — typed failure reasons (analysis).**
- `docker_allin1.py`: add `class Allin1Timeout(RuntimeError)`; raise it from the
  `subprocess.TimeoutExpired` arm.
- `pipeline.detect_structure_and_rescore`: arms in the order above, each setting
  `structure = {"available": False, "reason": …, "error_code": …, "segments": [], "beats": []}`.
  Human reasons:
  - `"out_of_memory"` → `"ran out of memory (limit 4g)"` (reuse the exception text);
  - `"timeout"` → `"timed out after N s"`;
  - `"error"` → `"allin1 analysis error: …"` (existing).
- `phase7_arrangement`: `elif structure_result.get("available") is False:` → if
  `structure_result.get("error_code")`: `failed` + `arrangement_error` + `arrangement_error_code`;
  else `unavailable`.
- Tests in `test_deferred_structure.py`: one per arm (patch `DockerAllin1.analyze` to raise each),
  asserting the phase 7 status, error code and error text. Plus `Allin1Unavailable` still → `unavailable` with no
  `arrangement_error_code` key.

**Task 2 — duration guard (analysis).**
- In `detect_structure_and_rescore`, before calling `DockerAllin1`: read Phase 1
  `duration_seconds` from `prior_result`. Read `ALLIN1_MAX_SECONDS` (reuse `_env_int`; `0`/unset
  = off). If over the limit, `structure = {available: False, error_code: "too_long", reason: f"{dur:.0f}s exceeds the {max}s structure-mapping limit", …}`
  and skip the container.
- Tests: limit set + long track → no `DockerAllin1` construction (patch it to explode), phase 7
  `failed/too_long`; limit 0 → container called.

**Task 3 — model cache volume (analysis).**
- `DockerAllin1.__init__`: `self.cache_volume = os.getenv("ALLIN1_CACHE_VOLUME", "spectr-allin1-cache").strip()`.
  In `analyze()`, `if self.cache_volume: cmd += ["-v", f"{self.cache_volume}:/root/.cache"]`
  (before `--entrypoint`).
- Tests in `test_docker_memory_cap.py` style: default includes the flag; `""` omits it.

**Task 4 — worker consistency.** Folded into Task A step 4 (`mark_arrangement_failed` sets
`arrangement_error_code="error"` and a safe reason). Extend its existing test if present:
`grep -rn mark_arrangement_failed components/worker/tests`.

**Task 5 — frontend copy + indicator.**
1. `api/types.ts` Phase7Data: `arrangement_error_code?: 'out_of_memory' | 'timeout' | 'too_long' | 'error';`.
2. `analysisModalData.ts` case 7: pending copy (detail and note above). The failed branch switches
   on `arrangement_error_code` per the table. `too_long` note: "{N} min" can't be known client-side,
   so use `Structure mapping is skipped for very long tracks on this server.` (no number).
3. `coachPhaseLines.ts arrangementLine`: new pending line; split settled lines for `failed`
   (per code) vs `unavailable`.
4. `AnalysisStepList.tsx`: `spinning = state === 'running'`; for `background` render a new
   `<span className={s.bgDot} />` in place of the spinner. CSS: `.bgDot` is 8 px round, muted
   accent, opacity-pulse 2 s, and static under reduced motion. Delete the now-unused
   `.step.st_background .spin` rule.
5. `AnalysisDock.tsx`: `const bgStep = steps.find((p) => p.state === 'background');`. When
   `complete && bgStep`, render a third `stageRow` (title `Arrangement`, meta
   `running in the background — won't hold up your report`, icon `bgDot`, with
   `data-testid="acm-bg-row"`). Update the file's header comment.
6. Closer: a pending-arrangement variant per the "What" section. First read `useLiveNarration.ts`
   to choose between in-place content and a separate id.
7. Tests:
   - `analysisModalData.arrangement.test.ts` — the pending copy says it doesn't hold up the
     report; each `error_code` maps to its copy; `unavailable` is unchanged.
   - `coachNarration.test.ts` — the closer includes the "no need to wait" sentence only while
     pending.
   - `AnalysisCompleteModal.test.tsx` — with Phase 7 pending and specialists settled: the CTA is
     enabled, `acm-bg-row` is present, and the Arrangement card has no `.spin`.
   - `liveRun.test.ts` stays green.

**Task 6 — measure, then configure (live, this machine).**
1. Set `STRUCTURE_DETECTION_ENABLED=1` and `ALLIN1_MEMORY_LIMIT=8g` in `components/worker/.env`
   (Task A leaves detection off by default). Restart the stack with
   `./scripts/start-spectr.ps1`, then verify per `docs/STARTUP.md` §5.
2. Re-analyze version `ca2a0e14` (the 614 s track) from the song page, with no library reference
   (the dead ones were deleted). While allin1 runs, sample memory every 5 s:
   `docker.exe stats --no-stream --format "{{.MemUsage}}" <container>` in a loop, and record the
   peak.
3. If you have time, repeat on a ~4 min and a ~7 min track (any October upload in `data/audio/upload/`).
4. Write the table (duration → peak GiB → wall time) into `docs/runbook.md` under the sizing
   section. Set `ALLIN1_MAX_SECONDS` in `components/worker/.env` to the longest duration that fits
   the cap with ~15 % headroom. If 8g can't fit 614 s, keep 8g and let the guard turn those tracks
   into an instant `too_long`.
   If no setting gets a typical 6–8 min track through reliably, set
   `STRUCTURE_DETECTION_ENABLED=0` again and record that in the runbook: off is the fallback.
5. Second run on the same machine: confirm `docker logs <container>` shows no `Downloading:` lines
   (Task 3).

**Task 7 — docs.** Update:
- `.env.example`: add `ALLIN1_MAX_SECONDS` and `ALLIN1_CACHE_VOLUME`;
- `docs/runbook.md`: the table from Task 6;
- root `CLAUDE.md` analysis gotchas: one line — "deferred structure failures carry
  `arrangement_error_code`; `unavailable` = detector absent only";
- the memory file `reference_allin1-docker-structure-detection.md`: the measured numbers.

## Validation loop

```bash
# Task 0
C:/Users/badmin/.venvs/spectr-worker/Scripts/python.exe -m pytest -q components/worker/tests/test_analyze_audio_job_reference.py
# Tasks 1-3 (analysis) — use the worker venv (global numpy 2.x breaks librosa; memory worker-venv-numpy2-break)
C:/Users/badmin/.venvs/spectr-worker/Scripts/python.exe -m pytest -q components/analysis/tests/test_deferred_structure.py components/analysis/tests/structure/ components/analysis/tests/integration/test_phase_snapshots.py
# Tasks A, B, 4 (worker)
C:/Users/badmin/.venvs/spectr-worker/Scripts/python.exe -m pytest -q components/worker/tests -k "structure or arrangement or analyze_audio_job or actor_queues or gateway"
# Task A step 5 (BFF — needs Postgres up; stop a running BFF first, it locks the exe)
cd components/bff && dotnet build && dotnet test --filter "FullyQualifiedName~Job"
# Task 5
cd components/frontend-spectr-v2 && npx vitest run src/features/results && npx tsc -b && npm run lint
# Lint python
C:/Users/badmin/.venvs/spectr-worker/Scripts/python.exe -m ruff check components/analysis/src components/worker/app
# Dev loop / checkpoint
./scripts/test-changed.ps1            # after each task
./scripts/test-changed.ps1 -Full      # before declaring done
```

Live check (Task 6) is part of done: the success criteria include a real re-run, not just unit
tests.

## Anti-patterns

- Don't ship the early unlock (Task C steps 1–4) without the results-page notice (step 9). They
  are one change: an early-opened report that looks complete breaks the guiding principle.
- Don't make the arrangement gate the CTA. It never did. Specialist gating follows Task C's
  early-ready rule (owner-approved); don't loosen it further (e.g. unlocking before static
  analysis is complete).
- Don't add a "Run in background"/close button to the live page. That's an owner ruling (no close
  affordance); the dock row and coach copy are the encouragement.
- Don't raise `DEFAULT_MEMORY_LIMIT` in code. It's the laptop-safe default that exists because an
  uncapped run took the 15.6 GiB VM down 3×. Size per machine via env.
- Don't uncap swap (`--memory-swap` must equal `--memory`).
- Don't report a crashed detector as `unavailable`, and don't word any failure as the track
  lacking structure.
- Don't promise a precise ETA ("~9 min"). GPU is ~10-15 s and CPU varies by queue position;
  "a few minutes" is the honest bound.
- Don't touch `run_pipeline`'s non-deferred output shape (golden snapshots).
- Don't put exception text or filesystem paths anywhere the frontend renders
  (`arrangement_error`, verdict fail markers, coach lines).
- Don't leave Phase 7 `pending` when no structure job was enqueued — the page would poll for
  ~44 min (`ARRANGEMENT_MAX_POLLS`).
- Don't gate `_enqueue_arrangement_prep` on the new switch.
- Don't "fix" the LLM timeouts by only raising `time_limit` — without the CPU cap the calls still
  starve, and users just wait longer for the same failure.

## Out of scope / follow-ups (note, don't do)

- **Batch-pool blocking:** `detect_structure_job` rides `analysis-paid` on the one-thread batch
  pool, so a 9-min CPU allin1 run parks the *next* user's upload at "waiting for a worker…". The
  next lever for "users feel stuck" is moving it to its own lane, like `arrange`
  (STARTUP.md #3c). That needs a queue + launcher window + workerdash + prod compose, so it gets
  its own PRP.
- Chunked/windowed allin1 inference to bound memory on long tracks.
- Bake the weights into the `allin1` image instead of using a volume (pick this if prod ever gets
  Docker access).
- The full report doesn't show Phase 7 at all. Whether it should is a product call.
- Stems in run 2 were 773 s versus a 614 s mix (different render?). That's a data question for the
  owner, not this PRP.
