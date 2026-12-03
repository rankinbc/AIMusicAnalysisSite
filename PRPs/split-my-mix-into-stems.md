name: "Split my mix into stems (machine separation as an opt-in background job)"
description: |
  A producer who only has a stereo mix can ask the app to split it into four parts (drums, bass, vocals,
  other) with Demucs, as a slow background job on its own worker pool. The four files then enter the
  EXISTING stems path with their roles already known, and every surface that shows per-stem numbers says
  they come from a split and are estimates. Off by default behind `stem_split_enabled`; closed to guests.
  Ports the subprocess pattern from C:\Users\badmin\projects\TranceGen\server\hum2trance\references\stems.py.

Status: DRAFT, written 2026-12-02. Not approved for build.

---

## Goal

On a report for a mix-only version, the producer opens **+ Add stems**, picks **Split this mix**, leaves,
comes back later, hears the four parts, clicks **Analyse the stems**, and gets the normal Stems tab and
stem-aware findings, each marked as coming from a split. Nothing about the plain mix-only report changes.

## Why

- Stems are the biggest depth gap (`ReportView.tsx:446` calls it "the most common depth gap") and many
  producers cannot export them (old bounces, collaborations, a lost project).
- Almost everything exists: the stems analysis path, storage and deletion for stem files, a give-up-hook
  system for long jobs, and the "own queue + one-thread pool" precedent (`arrange`). The owner already runs
  Demucs as an isolated subprocess in another project.
- It is mostly an operations problem, so this plan settles the operations first (below) and keeps the
  feature narrow.

## What was verified (2026-12-02) and the decisions that follow

### Where Demucs stands in this repo today

| Claim | What the code says |
|---|---|
| Demucs is "in the stack but off" | True as code only. `phase4_stems.py:27` `USE_DEMUCS = False`; `_demucs_analyze` (`:205`) calls `models.get_model("demucs")`, which builds `Separator(model="htdemucs_ft", segment=7)` (the 4-model variant, about 4x slower). |
| Installed in the worker venv / image | **No.** `C:\Users\badmin\.venvs\spectr-worker` has no `demucs`, `torch` or `torchaudio` (checked with `find_spec`). `components/worker/Dockerfile:4` says "No [ml] extra"; `requirements.lock.txt` has no torch. It is only an optional extra: `components/analysis/pyproject.toml` `[ml] = demucs>=4.0, torch>=2.0, torchaudio, torchopenl3`. CI installs the base only (`.github/workflows/ci.yml:11`). |
| "Demucs pre-loaded at worker startup" (CLAUDE.md, worker README) | **False.** Nothing under `components/worker/app` calls `get_model`. Fix the two sentences in Task 10. |
| `pre_demucs` tool for the curated reference library | True: `audio_analysis/reference_library/pre_demucs.py` uses `htdemucs` in-process on CPU and writes `_stems_cache/<id>.stems.json`. It stays untouched. The rule "never run Demucs at request time on user-uploaded references" also stays: this feature splits the user's own mix, on request, off the request path. |
| TranceGen runs it as a subprocess | True: `python -m demucs -n htdemucs -d cpu -o <out> <mix>`, `STEMS_TIMEOUT_S = 2400`, a 1 s poll loop that kills the child on cancel/timeout, `find_spec("demucs")` as the availability probe, `find_stems()` that searches for the output folder, stderr `(\d+)%` as progress. The server never imports torch. |

### Measured on the dev laptop (12 cores), Demucs 4.1.0 + torch 2.14.1, CPU, `htdemucs`

Input: `data/audio/upload/9d09b9e1-…/source.flac`, 528.7 s (8.8 min), 44.1 kHz stereo, 16-bit.

| | Result |
|---|---|
| Wall time, all cores | 521 s (about 1.0x the track length, model load and FLAC writing included) |
| Wall time with `OMP_NUM_THREADS=2` | 688 s (about 1.3x the track length) on two of this laptop's cores; a cloud vCPU is slower |
| Memory of the Demucs process | 2.0–2.4 GB working set, up to 2.7 GB private bytes (sampled every 5 s for 9 of the 11.5 minutes; the last minute was not sampled, so Task 0 re-measures the full run) |
| Output, `--flac` (16-bit) | 147 MB for four stems (drums 50.8, other 48.9, bass 27.9, vocals 19.4), about 17 MB per minute of track |

The same model inside the allin1 container peaked at 2.92 GiB on a 614 s track (`docs/runbook.md:245-257`).
Memory grows with track length (whole-track float buffers for the mix and four outputs); the model's own
7.8 s segmenting only bounds the per-chunk part.

### Production capacity: it does not fit today

- The VM is 2 vCPU / 4 GB with 2 GB swap (`docs/azure-deploy-remaining-work.md:16`, `docs/runbook.md:290`;
  `PRPs/public-launch-cost-safety.md` says it became a burstable size of the same shape on 2026-10-05, which
  throttles sustained CPU). Idle stack about 1.6 GB, one analysis about +1.5 GB, lowest free memory seen
  about 660 MB. A 2.4 GB process cannot run there next to anything, and a 10–30 minute CPU burn on a
  burstable 2-vCPU box would starve analysis even if it fitted.
- The worker containers have no torch, and each image tag is already about 2.3 GB on a 30 GB disk
  (`docs/runbook.md:198`). Default `pip install torch` on Linux pulls the CUDA libraries (several GB); the
  CPU-only wheel index keeps it near 1 GB. Either way it must not go into the one shared worker image.
- `PRPs/archive/2026-09-30_azure-deploy-spectr.md:42` already ruled "torch+demucs in the worker image … Leave off."

### Options weighed

| Option | Verdict |
|---|---|
| Own queue + one-thread pool (`arrange` precedent, STARTUP.md #3c) | **Yes.** A split must never sit in front of an analysis or a coach reply, and never run twice at once. |
| Subprocess in its own interpreter | **Yes.** Keeps torch out of the numpy<2 worker venv, avoids the torch/librosa OpenMP clash (STARTUP.md #8), and gives a process to kill and to memory-cap. |
| Hard length cap | **Yes**, 10 minutes by default (`stem_split_max_seconds`). Memory and time are linear in length. |
| Container memory cap | **Yes** when containerised: `mem_limit` on the pool's service; a kill surfaces as `out_of_memory`. |
| Lighter model | `htdemucs` (one model) instead of `htdemucs_ft` (four). Nothing lighter in the family is worth the quality loss; the quantised `mdx_q` models need an extra package. |
| Our own chunked separation to bound memory | **No** for v1: seams at chunk joins are a new failure mode; the length cap bounds memory well enough. |
| Run only when the batch queue is idle | **No**: a separate pool plus a thread cap (`SEPARATION_THREADS`, default half the cores) does the same job more simply. |
| Put it on the prod VM now | **No.** |

**Recommendation: build it complete, flag off, and run it only where a separation pool exists: the dev
machine now, and prod only after the VM has at least 8 GB (Task 11, written but not executed here).**
With no separation pool running, a request made with the flag on fails cleanly after a grace period.

### Licence

- Code: MIT. Verified from the `LICENSE` file shipped inside the installed 4.1.0 wheel and from both
  READMEs (the archived original repository and the maintainer's fork that publishes 4.1.0).
- Pretrained weights: **not clearly licensed.** The maintainer's README says, verbatim: "The license of the
  weights is not clear: MusDB contains some data that were only usable for research purpose." `htdemucs`
  was "trained on the MUSDB HQ dataset + an extra training dataset of 800 songs". The MUSDB page says its
  tracks "can only be used for academic purposes" and lists subsets under CC BY-NC-SA.
- `PRPs/stem-classification-research-2026-06-17.md` §3.1 lists htdemucs as "MIT for code and weights".
  That is not what the primary source says; treat the weights as an open question.
- The alternatives checked have the same question (open-unmix `umxhq`: trained on MUSDB18-HQ, no weight
  licence stated; `umxl`: explicitly non-commercial).
- This is the owner's call, not an engineering one. It is the first item under Owner decisions and is the
  second reason the flag ships off and the price ships at 0.

## What (user-visible behaviour)

Everything below exists only when `stem_split_enabled` allows the signed-in user. Guests and anonymous
visitors never see it.

**1. The offer.** In the existing stems dialog (`StemsUploadDialog`, opened by the **+ Add stems** chip
and the depth banner), under the drop zone, when the version has no stems:

> **No stems? Split this mix instead**
> The app can split your mix into four parts (drums, bass, vocals and everything else) and analyse each
> one. For this track it takes about {N} minutes and runs in the background, so you can close this page.
> A split is an estimate: some sound always leaks between the parts, so the numbers are less exact than
> with stems exported from your project.
> [ **Split this mix** ]   (shows "· {cost} credits" only when the price is above 0)

- Track longer than the cap: the button is disabled and the line reads "Splitting works for tracks up to
  {max} minutes. This one is {length}."
- Already used the day's allowance: "You've used today's splits. Try again tomorrow."

**2. Waiting** (a calm notice under the report header, `StemSplitNotice`; the dialog closes on start):

- Queued: "Waiting to split your mix. You can leave this page; it keeps going."
- Running: "Splitting your mix into drums, bass, vocals and other: {pct}%. You can leave this page."
  with a **Cancel** link. No spinner; the pulsing dot from the structure notice.
- The notice reads the server state, so it is the same after a reload, on another device, or tomorrow.

**3. Ready.** "Your mix is split. Listen to the parts, then analyse them." Four small play buttons
(Drums, Bass, Vocals, Other) and **Analyse the stems**. If a part came out silent: "No vocals were found
in this mix, so there is no vocals part." **Analyse the stems** starts a normal analysis (the same call
the stems dialog makes today) and opens its progress.

**4. Failed.** One sentence chosen by code, never the raw error, plus **Try again** while attempts remain
and "You weren't charged." when a price applied:

| Code | Sentence |
|---|---|
| `too_long` | This track is longer than {max} minutes, which is the limit for splitting. |
| `out_of_memory` | The server ran out of memory splitting this track. Nothing was changed. |
| `timeout` | Splitting took too long and was stopped. Nothing was changed. |
| `worker_unavailable`, `not_installed` | Splitting isn't running right now. Try again later. |
| `unreadable` | This mix couldn't be read for splitting. |
| `error`, `worker_crashed` | Splitting failed. Nothing was changed. |

**5. In the report, once analysed** (driven by `phase4.stems.source == "separated"` in that report):

- Header chip: "Stems · split from mix".
- Stems tab, first line: "These four parts were split from your mix by the app, not exported from your
  project. Level and tone per part are estimates, because sound leaks between parts. Width, pan and
  clashes between parts aren't shown: a split can't measure them reliably."
- Each part carries an "estimate" pill. The Width, Pan and MONO/STEREO tiles, the Clashes list and the
  overlap grid are not rendered.
- Reference tab per-stem rows: heading "Split from your mix (estimate)"; no width rows.
- Findings whose data came from stems show "from split stems (estimate)".
- The coach and specialists are told the same thing (see Task 5) and say "estimated" when they cite a
  per-part number. They talk about "the bass", never "the bass stem" or "your bass track".

**6. Real stems win.** Uploading real stems to a version that has split stems replaces them (the split
files are deleted) and the usual review-and-confirm flow continues.

### Success Criteria

- [ ] With the flag off (the shipped state) no route, chip, notice or copy changes for anyone.
- [ ] `POST …/stems/split` refuses guests (GuestGuard `not_allowed`; the GET answers 404 for a guest), non-owners (404), flag-off (404), a version
      that already has stems (409), a split already running for this user (409), the daily cap (429), a
      track over the cap (409) and insufficient credits (402).
- [ ] One split per version: a second request while `pending`/`processing`/`ready` is a 409; a redelivered
      worker message does not split twice.
- [ ] Worker timeout, worker crash, out-of-memory kill and "no separation pool running" each end in
      `failed` with the right code, the child process gone, no stray files, and any charge refunded.
- [ ] After a split, `song_versions.stem_paths` holds four roles (fewer if a part is silent),
      `stem_source = 'separated'`, and the next analysis writes `phase4.stems.source = "separated"`, an
      empty `clash_matrix`, and null `stereo_width` / `pan_estimate` / `is_mono`.
- [ ] `phase4_no_stems.json`, `phase4_with_stems.json` and `phase5_with_stems.json` goldens are unchanged.
- [ ] `stem_stereo_width` is never routed or offered for split stems; the grounding preamble says
      machine-separated.
- [ ] Deleting the version, the song or the account removes the four objects; the retention sweep purges
      them with the version's other raw audio.
- [ ] `./scripts/test-changed.ps1 -Full` green.
- [ ] **By ear, by the owner:** split `data/audio/upload/9d09b9e1-…/source.flac` on the dev stack, listen
      to the four parts, and compare the split report's drums/bass levels with the report of version
      `2d18d82c-…`, which has 46 real stems of the same song. Record the differences in a Post-execution
      note. Tests cannot say whether the estimates are good enough to show.

## Owner decisions needed

1. **Weights licence.** ASSUMED: ship flag off; turn it on only as an allow-list of the owner's own user
   id until the owner has decided whether the licence position is acceptable for other users.
2. **Where it runs.** ASSUMED: dev machine only for now; Task 11 (prod pool) is written but not executed
   until the VM has 8 GB or more.
3. **Analyse automatically or on a click.** ASSUMED: on a click ("Analyse the stems"), so the producer
   hears the parts first and the analysis goes through the normal dispatch (quota, credits, tier lane).
4. **Price and limits.** ASSUMED: `credit_cost_stem_split = 0`, `stem_split_daily_max = 2` per user,
   `stem_split_max_seconds = 600`, 3 attempts per version. The analysis afterwards is charged as any
   analysis is.
5. **What is hidden for split stems.** ASSUMED: clashes between parts and width/pan/mono are suppressed;
   level, loudness, band energy, centroid, peak and dynamic range are shown as estimates.

## All Needed Context

```yaml
# Code to port (another repo: copy the pattern, do not import)
- file: C:\Users\badmin\projects\TranceGen\server\hum2trance\references\stems.py
  why: DemucsSeparator.separate (Popen + reader thread + 1 s poll loop + kill on cancel/timeout),
       find_stems (search under out_dir; 4.0 and 4.1 use different folders), unavailable() probe,
       kill_live() at exit. Constants: STEMS_TIMEOUT_S = 2400, model "htdemucs", device "cpu".
- file: C:\Users\badmin\projects\TranceGen\server\tests\test_ref_jobs.py
  why: Tests to mirror: stems found in four folder layouts, missing stem fails, a failing progress
       callback doesn't stop the pipe draining, the child is killed when the server exits.

# This repo: patterns to mirror
- file: components/worker/app/arrange_actor.py            # own-queue actor, 3-phase tx, resolve_local / put_file
- file: components/worker/app/structure_actor.py           # :53 env-derived time_limit that exceeds the inner timeout
- file: components/analysis/src/audio_analysis/structure/docker_allin1.py  # :79 "half the host's CPUs", memory-kill mapping
- file: components/worker/app/runlog/hooks.py              # @on_give_up; _classify (:90) reassigns JSONB
- file: components/worker/app/runlog/give_up.py            # REASON_TIMED_OUT / WORKER_CRASHED / RETRIES_EXHAUSTED
- file: components/worker/app/dramatiq_app.py              # :66-78 actor imports, :104-126 declare_queue
- file: components/worker/app/object_store.py              # resolve_local, cleanup_local, put_file, delete_object, s3_enabled
- file: components/worker/app/tasks_dramatiq.py            # :274 stem_paths read, :388-449 resolve + run_pipeline call
- file: components/worker/app/rerun_phase_actor.py         # :108-143 the same stems resolve for a phase re-run
- file: components/worker/app/verdict_lib/input_grounding.py  # _stems_state, input_provenance, grounding_preamble (:127)
- file: components/worker/app/verdict_lib/triage.py        # gate_als_specialists: the deterministic-strip pattern
- file: components/worker/app/arrange_lib/prep_inputs.py   # stem_count / capability (:33-48)
- file: components/worker/app/retention_actor.py           # _version_keys (:112), _purge_abandoned_stem_staging (:334)
- file: components/worker/app/account_deletion_actor.py    # :39-56 reads stem_paths + stem_paths_raw keys
- file: components/analysis/src/audio_analysis/phases/phase4_stems.py     # _analyze_user_stems (:83)
- file: components/analysis/src/audio_analysis/phases/phase5_reference.py # :194-248 per-stem deltas (incl. stereo_width)
- file: components/analysis/src/audio_analysis/pipeline.py # run_pipeline (:228), rerun_single_phase (:314)
- file: components/analysis/src/audio_analysis/converters.py  # to_wav(input, target_sr=44100)
- file: components/analysis/tests/integration/test_phase_snapshots.py + golden/*.json
- file: components/bff/src/Spectr.Bff/Endpoints/VersionEndpoints.cs
  why: StemRawEntry (:729), ReadRaw, StageStems (:793), StageStemKeys (:907), ConfirmStems (:1090),
       StreamStemAudio (:1140), Delete (:398; deletes the mix + arrange renders ONLY), DispatchAnalysisAsync (:1252).
- file: components/bff/src/Spectr.Bff/Endpoints/SongEndpoints.cs       # ExtractStemKeys (:430)
- file: components/bff/src/Spectr.Bff/Services/ArrangeAccess.cs        # Resolve (:27): false | true | user-id list
- file: components/bff/src/Spectr.Bff/Endpoints/ArrangeEndpoints.Messages.cs  # :71-133 charge, enqueue, refund on failure
- file: components/bff/src/Spectr.Bff/Services/CreditPricing.cs + CreditLedgerService.cs (:78 ChargeAsync, :156 RefundChargeAsync)
- file: components/bff/src/Spectr.Bff/Services/DramatiqQueues.cs + DramatiqTasks.cs
- file: components/bff/src/Spectr.Data/Migrations/20261124223643_AddArrange.cs  # :196-225 idempotent flag seed + Down
- file: components/bff/tests/Spectr.Bff.Tests/{ArrangeTestKit,ArrangeMessagesTests,GuestGuardInventoryTests,DispatchCreditChargeTests}.cs
- file: components/frontend-spectr-v2/src/components/StemsUploadDialog.tsx   # 'pick' phase (:203); navigate after confirm (:169)
- file: components/frontend-spectr-v2/src/features/results/{StemsTab.tsx,stems-model.ts,ReferenceTab.tsx,SongHeader.tsx,ReportView.tsx}
- file: components/frontend-spectr-v2/src/features/results/FindingsStatusNotice.tsx   # notice pattern, pulsing dot
- file: components/frontend-spectr-v2/src/features/results/helpers/{analyzed-inputs.ts,specialists.ts,analysisModalData.ts}
- file: components/frontend-spectr-v2/src/api/poll-helpers.ts             # terminalPoll
- file: PRPs/structure-detection-background-ux.md   # copy rules for a long background job: code picks the sentence
- url: https://github.com/adefossez/demucs   # README: models, --segment, licence statements
```

### Overlap with other plans

- `PRPs/stem-classification-research-2026-06-17.md` (research, not a plan) proposed a `separate_mix`
  actor with a lighter model on the request path and listed a GPU path for "listenable stems". This PRP
  is the build plan for the CPU, off-request-path version; it does not add roles to `StemRole` and does
  not use a GPU.
- `PRPs/structure-detection-background-ux.md` (in progress, uncommitted) owns the structure job's UX. Reuse
  its copy rules and its pulsing dot; do not touch its files beyond adding a hook in `runlog/hooks.py`
  as a new function in its own hunk. It lists "its own queue lane" as a future PRP; the `separate` lane
  here is for separation only.
- `PRPs/public-launch-cost-safety.md` (draft) plans per-user storage quotas and active-job caps. Split
  stems are ordinary stem objects, so a future quota counts them with no extra work. This PRP's caps are
  self-contained and do not depend on that plan.
- `PRPs/audiobox-aesthetics-mixquality.md` also wants torch. Do not share an environment with it: the
  separation interpreter is its own venv.
- Archived stems plans (2026-04-26, 2026-06-16, 2026-07-27): nothing in them covers separation; the
  storage and deletion conventions they set are followed here.

### Known Gotchas

```text
# Subprocess
- On Windows a venv's python.exe is a small launcher that starts the real interpreter as a CHILD. Measured
  here: the launched process peaked at 6 MB while the real one used 2.4 GB. proc.kill() kills only the
  launcher. Kill the tree: Windows `taskkill /T /F /PID`, POSIX start_new_session=True + os.killpg.
- TimeLimitExceeded is a BaseException raised inside the actor thread between bytecodes. It never
  interrupts a blocking proc.wait(), and `except Exception` never sees it. Use a poll loop and kill the
  tree in `finally`.
- The inner timeout must be shorter than the actor time_limit so the actor's own failure arm normally
  runs; the give-up hook is the backstop (structure_actor.py:74 does the same).
- Drain stderr on a reader thread or the child blocks when the pipe fills. A failing progress write must
  not stop the drain.
- Demucs 4.0 writes <out>/htdemucs/<track>/; search for the folder (find_stems) instead of assuming.
- `demucs.api` does not exist in the 4.0.1 PyPI release; do not build on it. Use the CLI.
- An exit code of -9 / 137 means the kernel killed it for memory: map to out_of_memory.
- Never `import torch` or `import demucs` anywhere under components/worker/app or in the new
  audio_analysis.separation package.

# This repo
- numpy<2 is pinned for the worker venv. The separation interpreter is a SEPARATE venv
  (SEPARATION_PYTHON); it may have numpy 2. Do not add torch to requirements.txt / the lock / the [ml] path.
- JSONB columns on SQLAlchemy rows: REASSIGN a new dict/list, never mutate in place (hooks.py:113).
- EF: a write-path lookup must be TRACKED (no AsNoTracking anywhere in the query).
- StemRawEntry is deserialised and re-serialised by ConfirmStems and StageStems: a JSON key that is not a
  property on the class is silently dropped. Add the `source` property.
- `_purge_abandoned_stem_staging` deletes versions' staged stems when stem_paths_raw is set and stem_paths
  is NULL for 24 h. The split writes both columns in ONE transaction, so it is never "abandoned".
- `VersionEndpoints.Delete` does not delete stem, .als or reference objects today (only the mix and
  arrange renders). Task 6 fixes it; without the fix split stems outlive their version.
- A new mutating /api route is closed to guests by default. Do not add AllowGuest. GuestGuardInventoryTests
  should need no edit; if it fails, the route was opened by mistake.
- Shared demo assets: always delete through DeleteUnlessSharedAsync / is_shared_key.
- The how-it-works diagram test asserts no mention of separation
  (how-it-works/__tests__/how-it-works.test.tsx:148). Keep that true: the default flow has none.
- New final_json keys: run components/worker/tests/test_schema_contract_lints.py and add the keys to
  PRPs/analysis-data-contract.md.
- ReportView.tsx is 818 lines and VersionEndpoints.cs is 1660: add new files, wire with a few lines.
- balance_flags is always [] on the live path (no genre_profile is passed), so the `stem_balance` RULE
  never fires today. Leave that alone.
- runlog/hooks.py, dramatiq_app.py and compose.prod.yml have uncommitted edits from another session: add
  new hunks only; stage only this PRP's paths when committing.
```

## Data models and contracts

```text
song_versions (EF canonical → aimusic_shared.models.SongVersion mirror)
  stem_source  varchar(16) null     -- null = user-supplied (or none); 'separated' = split by the app
  stem_split   jsonb null           -- the split job's state, below

feature_flags (seeded INSERT … ON CONFLICT DO NOTHING)
  stem_split_enabled       'false'   -- false | true | comma-separated user UUIDs (ArrangeAccess.Resolve grammar)
  credit_cost_stem_split   '0'
  stem_split_daily_max     '2'
  stem_split_max_seconds   '600'
```

```jsonc
// song_versions.stem_split
{ "status": "pending|processing|ready|failed|cancelled|replaced",
  "attempt": 1,                        // 1..3; part of the charge key
  "model": "htdemucs", "split_version": 1,
  "progress_pct": 40,
  "error_code": null,                  // too_long | out_of_memory | timeout | worker_unavailable |
                                       // not_installed | unreadable | worker_crashed | error
  "error_detail": null,                // raw text for the operator; NEVER sent to the browser
  "silent_roles": ["vocals"],
  "charged": 0, "refunded": false,
  "requested_at": "…", "started_at": null, "completed_at": null, "wall_s": null }

// stem_paths_raw entries written by the split (StemRawEntry + one new key)
{ "id": "sep-drums", "original_filename": "Drums (split from mix).flac",
  "path": "audio/stems/{versionId}/sep-s1-drums.flac",
  "detected_role": "drums", "confidence": 1.0, "evidence": "split from the mix",
  "confirmed_role": "drums", "source": "separated" }
// stem_paths: { "drums": ["…/sep-s1-drums.flac"], "bass": […], "vocals": […], "other": […] }
// stem_analysis_mode: "grouped"

// final_json additions, ONLY when the analysed stems were split (absent otherwise → goldens unchanged)
phase4.stems.source      = "separated"
phase4.stems.separation  = { "model": "htdemucs", "split_version": 1 }
phase4.stems.suppressed  = ["clash_matrix", "stereo_width", "pan_estimate", "is_mono"]
phase4.stems.clash_matrix = []                          // key kept, emptied
phase4.stems.per_stem[role].stereo_width / pan_estimate / is_mono = null   // keys kept, nulled
phase5.stem_source       = "separated"                  // and no stereo_width rows in per_stem_reference_deltas
```

```csharp
// GET /api/versions/{id}/stems/split  → 200 (404 when the flag doesn't allow the user)
public sealed record StemSplitDto(
    string Status,            // "none" + the six above
    int? ProgressPct, string? ErrorCode, IReadOnlyList<string> Roles, IReadOnlyList<string> SilentRoles,
    int Cost, int MaxSeconds, int AttemptsLeft, int SplitsLeftToday, bool HasStems,
    DateTimeOffset? RequestedAt, DateTimeOffset? CompletedAt);
// POST /api/versions/{id}/stems/split          → 202 StemSplitDto
// POST /api/versions/{id}/stems/split/cancel   → 204
```

Storage keys: `audio/stems/{versionId}/sep-s{SPLIT_VERSION}-{role}.flac`, 16-bit FLAC at the model's
44.1 kHz. They live under the existing stems prefix and are listed in `stem_paths_raw`, so
`GET …/files`, `GET …/stems/{stemId}/audio` (previews), song deletion (`ExtractStemKeys`), account
deletion and the retention sweep (`_version_keys`) cover them with no change. Retention: same class as the
version's other raw audio.

Python (`audio_analysis.separation`, import-light):

```python
SPLIT_VERSION = 1
MODEL = "htdemucs"
ROLES = ("drums", "bass", "vocals", "other")
SILENT_DBFS = -60.0                      # a part quieter than this (RMS) is dropped as silent
class SeparationError(Exception):        # .code is one of the error codes above
def interpreter() -> str                 # env SEPARATION_PYTHON or sys.executable
def unavailable(py: str | None = None) -> str | None     # None, or "not_installed"
def separate(wav_path, out_dir, *, timeout_s: int, threads: int, progress, should_stop) -> dict[str, Path]
def drop_silent(found: dict[str, Path]) -> tuple[dict[str, Path], list[str]]
```

## Implementation Blueprint

### Desired tree (★ new)

```
components/analysis/src/audio_analysis/separation/
  __init__.py ★            # the names above
  runner.py ★              # subprocess: build argv, tree-kill, poll loop, find_stems, exit-code mapping
components/analysis/tests/separation/
  fake_demucs.py ★         # a tiny script used as SEPARATION_PYTHON target: writes 4 FLACs, or sleeps, or exits 137
  test_runner.py ★
components/analysis/src/audio_analysis/phases/phase4_stems.py, phase5_reference.py, pipeline.py   # stem_source kwarg
components/analysis/tests/phases/test_phase4_separated.py ★
components/worker/app/
  separate_actor.py ★      # separate_stems(version_id, attempt) on queue "separate"
  separate_lib.py ★        # load / mark / store / fail helpers (short transactions)
  runlog/hooks.py          # @on_give_up("separate_stems") (new hunk)
  dramatiq_app.py          # import the actor; broker.declare_queue("separate")
  tasks_dramatiq.py, rerun_phase_actor.py   # pass stem_source to the pipeline
  verdict_lib/input_grounding.py, verdict_lib/triage.py, verdict_actor.py, arrange_lib/prep_inputs.py
components/worker/tests/test_separate_actor.py ★, test_separate_hooks.py ★, test_grounding_separated.py ★
components/worker/tests/test_actor_queues.py (+1), test_retention_sweep.py (+1), test_account_deletion.py (+1)
components/shared/aimusic_shared/models.py + shared/tests   # two columns
components/bff/src/Spectr.Data/Entities/SongVersion.cs + Migrations/<ts>_AddStemSplit.cs ★
components/bff/src/Spectr.Bff/Endpoints/StemSplitEndpoints.cs ★
components/bff/src/Spectr.Bff/Services/StemSplitAccess.cs ★     # flag, limits, effective state, replace-on-upload
components/bff/src/Spectr.Bff/Services/{CreditPricing,DramatiqQueues,DramatiqTasks}.cs, DTOs/VersionDtos.cs
components/bff/src/Spectr.Bff/Endpoints/VersionEndpoints.cs     # Delete keys; StemRawEntry.Source; stage → replace
components/bff/tests/Spectr.Bff.Tests/StemSplitEndpointsTests.cs ★, VersionDeleteStorageTests.cs ★
components/frontend-spectr-v2/src/features/stem-split/ ★
  api.ts, types.ts, copy.ts, StemSplitOffer.tsx, StemSplitNotice.tsx (+ .module.css), __tests__/
components/frontend-spectr-v2/src/features/results/…           # label wiring listed in Task 9
scripts/start-spectr.ps1, components/workerdash/workerdash/worker_ctl.py   # optional 4th pool
docs/STARTUP.md, docs/runbook.md, CLAUDE.md, components/worker/README.md, .env.example
infra/Dockerfile.worker-separate ★, infra/compose.prod.yml (profile)      # Task 11 only
```

### Ordered tasks

**Task 0. Set up the separation interpreter and re-measure (gate).**
Create `C:\Users\badmin\.venvs\spectr-separate` (Python 3.11), install CPU torch then `demucs>=4.1` (on Linux
use the CPU wheel index so no CUDA libraries are pulled). Set `SEPARATION_PYTHON`. Split the 8.8-minute
track above and the longest allowed length (600 s); record wall time and peak memory of the REAL
interpreter process (not the launcher) in this PRP. If peak memory at 600 s is above 3.5 GB, lower
`stem_split_max_seconds` so it is not, before going on.

**Task 1. `audio_analysis.separation`.**
```python
def separate(wav_path, out_dir, *, timeout_s, threads, progress, should_stop):
    py = interpreter()
    if unavailable(py): raise SeparationError("not_installed")
    env = {**os.environ, "OMP_NUM_THREADS": str(threads), "MKL_NUM_THREADS": str(threads)}
    argv = [py, "-m", "demucs", "-n", MODEL, "-d", "cpu", "--flac", "-o", str(out_dir), str(wav_path)]
    proc = Popen(argv, stdout=PIPE, stderr=STDOUT, text=True, encoding="utf-8", errors="replace",
                 env=env, **_new_group_kwargs())          # POSIX start_new_session; Windows CREATE_NEW_PROCESS_GROUP
    reader thread: keep the last 20 lines; on r"(\d+)%" call progress(int) inside try/except
    try:
        while proc.poll() is None:
            if should_stop():                    raise SeparationError("cancelled")
            if monotonic() - t0 > timeout_s:     raise SeparationError("timeout")
            sleep(1.0)
    finally:
        if proc.poll() is None: _kill_tree(proc)   # ALSO runs when TimeLimitExceeded lands here
    if proc.returncode in (-9, 137): raise SeparationError("out_of_memory")
    if proc.returncode != 0:         raise SeparationError("error", detail=" ".join(tail[-3:])[:300])
    return find_stems(out_dir)                      # all four must exist, else SeparationError("error")
```
`unavailable()` runs `[py, "-c", "import importlib.util,sys; sys.exit(0 if importlib.util.find_spec('demucs') else 3)"]`
with a 20 s timeout. `drop_silent` reads each file in blocks with soundfile and compares RMS to `SILENT_DBFS`.
Tests (`fake_demucs.py` stands in for the interpreter through `SEPARATION_PYTHON`): four stems found in the
4.0 and 4.1 folder layouts; a missing stem fails; exit 137 → `out_of_memory`; a sleeping child is killed at
the timeout and no process is left (assert by pid); `should_stop` kills it; a progress callback that raises
does not stop the run; a silent FLAC is dropped and named; `not_installed` when the probe exits 3.

**Task 2. Pipeline provenance and suppression (additive).**
- `run_pipeline(..., stem_source: str | None = None)` and the same kwarg on `rerun_single_phase`, passed to
  `phase4_stems.analyze` and `phase5_reference.compare`.
- In `_analyze_user_stems`, after the result dict is built and only when `stem_source == "separated"`
  and status is ok: set `source`, `separation`, `suppressed`; set `clash_matrix = []`; set the three
  stereo fields to `None` in every `per_stem` entry (and `per_stem_list` in per-stem mode).
- Phase 5: when separated, skip the `stereo_width` comparison and add `stem_source`.
- Default `None` changes nothing: assert the three goldens byte-identical. Add a new golden
  `phase4_separated_stems.json` built from the existing with-stems fixture.
- Tests: expected (keys present, values as specified); edge (per-stem mode; a role missing because it was
  silent); failure (stems status `failed` gets no provenance keys).

**Task 3. DB.** EF: `StemSource` (`stem_source`, MaxLength 16, null) and `StemSplit` (`stem_split`,
jsonb string, null) on `SongVersion`; migration `AddStemSplit` with two `AddColumn` and the four-flag
seed + `Down` delete (pattern `AddArrange.cs:196-225`). Mirror in `aimusic_shared/models.py`; extend the
shared ORM test.

**Task 4. Worker actor.**
```python
QUEUE = "separate"
def _timeout_s():  return int(os.environ.get("SEPARATION_TIMEOUT_S", "2400"))
def _threads():    return int(os.environ.get("SEPARATION_THREADS", str(max(1, (os.cpu_count() or 2) // 2))))

@dramatiq.actor(actor_name="separate_stems", queue_name=QUEUE, max_retries=0,
                time_limit=(_timeout_s() + 300) * 1000)
def separate_stems(version_id: str, attempt: int) -> None:
    job = lib.load_and_mark_processing(vid, attempt)
        # None when: version gone; stem_split.attempt != attempt (stale message); status not in
        # (pending, processing); stem_paths already set by an upload. → log and return.
    work = tempfile.mkdtemp(prefix="sep-")
    try:
        path, fetched = object_store.resolve_local(job.file_path, LOCAL_ROOT)
        wav = converters.to_wav(path)                              # 44.1 kHz WAV, as every phase does
        if duration(wav) > job.max_seconds: raise SeparationError("too_long")
        found = sep.separate(wav, work, timeout_s=_timeout_s(), threads=_threads(),
                             progress=lambda pct: lib.set_progress(vid, attempt, pct),   # every 5 points
                             should_stop=lambda: lib.is_cancelled(vid, attempt))         # checked every 10 s
        found, silent = sep.drop_silent(found)
        if not found: raise SeparationError("error")
        for role, f in found.items():                              # tmp + os.replace locally; put_file when S3 is on
            lib.store_object(f"audio/stems/{vid}/sep-s{sep.SPLIT_VERSION}-{role}.flac", f)
        lib.store_ready(vid, attempt, roles=list(found), silent=silent, wall_s=…)
            # ONE transaction: stem_paths_raw, stem_paths, stem_analysis_mode='grouped',
            # stem_source='separated', stem_split.status='ready'. If the row's status is no longer
            # 'processing' for this attempt (cancelled, or real stems staged meanwhile) → delete the
            # objects just written and leave the row alone.
    except sep.SeparationError as exc:
        lib.cleanup_objects(vid); lib.mark_failed(vid, attempt, exc.code, detail=exc.detail)   # 'cancelled' stays cancelled
    except Exception as exc:
        logger.exception(...); lib.cleanup_objects(vid); lib.mark_failed(vid, attempt, "error", detail=repr(exc)[:500])
    finally:
        object_store.cleanup_local(fetched); shutil.rmtree(work, ignore_errors=True); remove wav
```
- Give-up hook (new hunk in `runlog/hooks.py`): `@on_give_up("separate_stems")` → `lib.cleanup_objects`
  then `lib.mark_failed(vid, attempt, "timeout" if reason == REASON_TIMED_OUT else
  "worker_crashed" if reason == REASON_WORKER_CRASHED else "error")`, only if still non-terminal.
- `dramatiq_app.py`: import `separate_actor`; `broker.declare_queue("separate")` with a comment like the
  `arrange` one.
- `mark_failed` never refunds; the BFF does (Task 6), because the ledger is the BFF's.
- Tests (`fake` separation module, the conftest's dead DB pattern as in `tests/arrange/`): expected (four
  keys stored, both columns written together, status ready); edge (silent vocals → three roles +
  `silent_roles`; stale attempt → no-op; redelivery after `ready` → no-op; cancelled mid-run → objects
  deleted, row untouched); failure (each `SeparationError` code lands in `error_code`; unknown exception →
  `error`; hook marks `timeout` / `worker_crashed` and is a no-op on a terminal row). `test_actor_queues.py`:
  `"separate_stems": "separate"` and assert it is not on any analysis, `ai` or `coach` queue.

**Task 5. Tell every reader (worker side).**
- `tasks_dramatiq.py` (:274) and `rerun_phase_actor.py`: read `version.stem_source` and pass
  `stem_source=` to the pipeline.
- `input_grounding.py`: add `stems_source(analysis)` (`"separated"` | `"uploaded"` | `None`) from
  `phase4.stems.source`; add it to `input_provenance` as `stems_source`; in `grounding_preamble`, when
  stems are ok and separated, use this line instead of the current "YES" line:
  > "MACHINE-SEPARATED: the app split the stereo mix into drums, bass, vocals and other with a
  > source-separation model. The producer did not supply stems and has no such tracks in their project.
  > Per-part numbers are ESTIMATES that include bleed between parts: say 'estimated' when you cite one.
  > There is NO per-part stereo width, pan or mono data and NO clash data between parts; do not discuss
  > them. Only these four parts exist (no kick, snare, hats, lead, pad or fx). Phrase advice about the
  > element in the mix ('the bass'), never about a stem or a track."
  This one preamble reaches Triage, every specialist and the coach bundle (`coach_lib/context.py:98-99`).
- `triage.py`: `gate_separated_specialists(plan, analysis)` next to `gate_als_specialists`, removing
  `stem_stereo_width` when separated; call both.
- `verdict_actor.run_specialist`: `stem_stereo_width` on a separated analysis writes the existing
  fail-marker with the reason "Not available for stems split from a mix." and return.
- `arrange_lib/prep_inputs.py`: when `version.stem_source == "separated"` pass `stems=0` to `capability`
  (the Arranger must not believe the producer has stems).
- Prompts: one sentence in `StemBalance.md`, `StemReferenceDelta.md`, `StereoPhase.md`, `LowEnd.md`,
  `FrequencyBalance.md`, `FrequencyCollisionDetection.md` and `Triage.md` pointing at the preamble: "If the
  preamble says MACHINE-SEPARATED, follow it." Bump each prompt's frontmatter version (the verdict cache
  key includes them).
- No rule change is needed: `stem_clash` returns nothing for an empty `clash_matrix`; `stem_balance` reads
  `balance_flags`, which is empty on the live path. Add a test that says so for a separated analysis.
- Tests: preamble text for separated vs uploaded vs absent; triage gate strips the slug; `capability`
  stays `mix_only` / `als`.

**Task 6. BFF.**
- `StemSplitAccess` (scoped): `IsEnabledAsync(user)` (guest → false; config `StemSplit:Enabled` → flag →
  off, using `ArrangeAccess.Resolve`); limits from flags (`stem_split_daily_max`, `stem_split_max_seconds`);
  `Effective(version, now)`: a `pending` state older than `StemSplit:PendingGraceMinutes` (default 30)
  becomes `failed/worker_unavailable`, a `processing` state older than `StemSplit:StaleMinutes` (default
  60) becomes `failed/timeout`; `SettleAsync(version)`: persists that, and for any `failed`/`cancelled`
  state with `charged > 0 && !refunded` calls `RefundChargeAsync(userId, reference, refundKey)` and sets
  `refunded`. `ReplaceWithUploadAsync(version)`: deletes the `sep-*` objects, removes `source ==
  "separated"` entries, nulls `StemPaths`/`StemSource`, sets status `replaced`.
- `CreditPricing`: add `StemSplit` (`Credits:Prices:StemSplit` → `credit_cost_stem_split` → default 0);
  serve it wherever the other prices are served.
- `StemSplitEndpoints.cs` (group `/api/versions`, no guest markers):
  - `GET /{id}/stems/split`: owner else 404; flag else 404; `SettleAsync`; return the DTO.
  - `POST /{id}/stems/split`, in this order: owner; flag; version has stems (`StemPaths` set, or raw
    entries without `source == "separated"`) → 409 `stems_already_present`; state `pending`/`processing`
    → 409 `stem_split_busy`; `ready` → 409 `stem_split_done`; `attempt >= 3` → 409
    `stem_split_attempts_exhausted`; another of this user's versions `pending`/`processing` → 409
    `stem_split_active`; `usage_events` of type `stem_split` for this user in the last 24 h ≥ daily max →
    429 `stem_split_daily_limit`; duration from the version's newest analysis (`phase1.duration_seconds`)
    over the cap → 409 `stem_split_too_long` (no analysis yet → 409 `stem_split_needs_analysis`). Then
    charge (if price > 0) with reference `stemsplit:{versionId}:{attempt}` and key
    `spend:stemsplit:{versionId}:{attempt}` (402 `insufficient_credits` on failure), write the `pending`
    state + one `usage_events` row in one `SaveChanges`, enqueue `DramatiqTasks.SeparateStems`
    `[versionId, attempt]` on `DramatiqQueues.Separate`. Enqueue failure: mark `failed/worker_unavailable`,
    refund, return the shared queue-unavailable envelope (pattern `ArrangeEndpoints.Messages.cs:118-133`).
  - `POST /{id}/stems/split/cancel`: `pending`/`processing` → `cancelled`, refund; else 409.
- `VersionEndpoints.cs`: `StemRawEntry` gains `[JsonPropertyName("source")] public string? Source`.
  `StageStems`, `StageStemKeys` and the legacy `UploadStems` call `ReplaceWithUploadAsync` first when
  `StemSource == "separated"` (and refuse with 409 `stem_split_busy` while a split is running).
  `Delete` also deletes every key from `ExtractStemKeys(StemPathsRaw, StemPaths)` (make that helper
  internal and shared), the four `sep-*` keys when `StemSplit` is not null, `AlsFilePath` and
  `ReferencePath`, all through `DeleteUnlessSharedAsync`.
- `VersionDto`: add `string? StemSource = null`.
- Tests (`StemSplitEndpointsTests`, kit pattern from `ArrangeTestKit`, fake queue): the happy path (202,
  state, usage event, message on `separate`); every refusal above; guest POST → the GuestGuard refusal, guest GET → 404; flag user-list allows one
  user and 404s another; price set through `UseSetting("Credits:Prices:StemSplit","50")` charges once,
  a repeated POST after `failed` uses a new attempt key, refund on cancel and on lazy `worker_unavailable`;
  stale `processing` settles to `timeout`; staging real stems replaces split ones and deletes the objects.
  `VersionDeleteStorageTests`: deleting a version removes stem, .als and reference objects and keeps a
  shared `audio/demo/` key.

**Task 7. Dev pool.** `scripts/start-spectr.ps1`: when `$env:SEPARATION_PYTHON` is set and the probe
passes, open a fourth window `SPECTR Worker - separate` (`--threads 1 --queues separate`); otherwise
print one line saying the split pool is off. Same in `workerdash/worker_ctl.py`. The stop/sweep path also
kills stray `python -m demucs` processes (a hard-killed worker can leave one running).

**Task 8. Frontend: the job** (`features/stem-split/`).
- `api.ts`: `useStemSplit(versionId, enabled)` (GET; a 404 means "feature off" and is not an error;
  `terminalPoll` every 5 s while `pending`/`processing`, `maxPolls` 720), `useStartStemSplit`,
  `useCancelStemSplit`; both invalidate the query. Call `fetcher` with the id passed in, not a
  render-time closure (the stale-closure note in CLAUDE.md).
- `copy.ts`: every sentence in "What" as pure functions (`offerText`, `noticeText(state)`,
  `failureText(code, max)`, `etaMinutes(durationS)` = `Math.ceil(durationS * 1.5 / 60)`), unit-tested.
- `StemSplitOffer` rendered by `StemsUploadDialog` in the `pick` phase when the query returns a DTO with
  `hasStems == false` and status `none`/`failed`/`cancelled`.
- `StemSplitNotice` rendered by `ReportView` next to `FindingsStatusNotice` (two lines of wiring) for
  `pending`/`processing`/`ready`/`failed`. Ready state: four play buttons using
  `/api/versions/{id}/stems/{stemId}/audio?t=` (ids `sep-drums` …) and **Analyse the stems**, which calls
  the existing analyze mutation and navigates as `StemsUploadDialog.tsx:169` does. Hide the notice once
  the report on screen already has `phase4.stems.source == "separated"`.
- Tests: each state renders its sentence; 404 renders nothing; start posts once; cancel; the too-long and
  daily-limit lines; ready with a silent role.

**Task 9. Frontend: the labels** (each reads the REPORT's `phase4.stems.source`, never the version row):
- `stems-model.ts`: `parseStemsAnalysis` returns `source` and tolerates null width/pan/is_mono.
- `StemsTab.tsx`: the first-line notice, the "estimate" pill, no Width/Pan/MONO tiles, no Clashes list,
  no `OverlapGrid`; related findings (`dataTier === 'stems'`) get "from split stems (estimate)".
- `ReferenceTab.tsx` (:365-370): heading for split stems.
- `helpers/analyzed-inputs.ts` + `SongHeader.tsx`: chip label "Stems · split from mix".
- `helpers/analysisModalData.ts` (:392): "Split from your mix" instead of "Provided / auto-classified".
- `fix-board-helpers.ts` (:100): "the parts split from your mix" instead of "your uploaded stems".
- `helpers/specialists.ts`: `stem_stereo_width` gets `needsRealStems: true`; the four
  call sites of `needsStems` treat split stems as not satisfying it (roster shows "Needs stems exported
  from your project").
- `api/types.ts`: the new optional fields; fix the stale "Demucs-only" comment at :967.
- Tests: `stems-model.test.ts` (separated fixture), a `StemsTab` test for the hidden sections, the chip.

**Task 10. Docs.** `docs/STARTUP.md`: section 4 (the optional fourth worker and `SEPARATION_PYTHON`) and a
new problem entry "Split stuck on 'Waiting to split your mix'" (no separation pool → fails itself after 30
minutes; stray demucs process after a hard kill). `docs/runbook.md`: "Stem split switch" (flags, limits,
measured time and memory, how to turn it off, the licence note). `CLAUDE.md`: queue topology (`separate`),
the BFF routes, a short "Stem split" section, and correct "Demucs pre-loaded at worker startup".
`components/worker/README.md`: the same correction. `.env.example`: `SEPARATION_PYTHON`,
`SEPARATION_TIMEOUT_S`, `SEPARATION_THREADS`. `PRPs/analysis-data-contract.md`: the new keys.

**Task 11. Prod pool (write, do not deploy; needs Owner decision 2).**
`infra/Dockerfile.worker-separate`: `FROM` the worker image, create `/opt/sep-venv`, install CPU-only
torch and demucs there, pre-download the `htdemucs` weights into the image, `ENV
SEPARATION_PYTHON=/opt/sep-venv/bin/python`. `compose.prod.yml`: service `worker-separate` under
`profiles: ["separate"]` (so a plain `up -d` never starts it), `WORKER_QUEUES: "separate"`,
`WORKER_THREADS: "1"`, `mem_limit: 4g`, `SEPARATION_THREADS` = half the vCPUs. Not built by CI. The
runbook says: resize to 8 GB or more first, build and start the profile, then set the flag.

### Integration points

```yaml
QUEUES:   new "separate" (worker: separate_stems). BFF const DramatiqQueues.Separate; DramatiqTasks.SeparateStems.
FLAGS:    stem_split_enabled, credit_cost_stem_split, stem_split_daily_max, stem_split_max_seconds (60 s cache both sides).
CONFIG:   BFF  StemSplit:Enabled, StemSplit:PendingGraceMinutes (30), StemSplit:StaleMinutes (60), Credits:Prices:StemSplit
          worker env  SEPARATION_PYTHON, SEPARATION_TIMEOUT_S (2400), SEPARATION_THREADS
ROUTES:   GET|POST /api/versions/{id}/stems/split, POST /api/versions/{id}/stems/split/cancel (owner; closed to guests)
PIPELINE: beside it. Separation is its own actor (the Arrange prep precedent); run_pipeline only gains an
          optional stem_source kwarg whose default leaves every existing output byte-identical.
USAGE:    usage_events.event_type = "stem_split" (one per accepted request; the daily cap counts these).
```

## Validation Loop

```powershell
$py = 'C:\Users\badmin\.venvs\spectr-worker\Scripts\python.exe'; $env:SPECTR_PYTHON = $py
# Level 1
& $py -m ruff check components/analysis/src/audio_analysis/separation components/worker/app
& $py -m mypy components/worker/app --ignore-missing-imports
# Level 2
& $py -m pytest -q components/analysis/tests/separation components/analysis/tests/phases/test_phase4_separated.py `
    components/analysis/tests/integration/test_phase_snapshots.py
& $py -m pytest -q components/worker/tests/test_separate_actor.py components/worker/tests/test_separate_hooks.py `
    components/worker/tests/test_grounding_separated.py components/worker/tests/test_actor_queues.py `
    components/worker/tests/test_retention_sweep.py components/worker/tests/test_account_deletion.py `
    components/worker/tests/test_schema_contract_lints.py components/shared/tests
cd components/bff; dotnet build
dotnet test --filter "FullyQualifiedName~StemSplit|FullyQualifiedName~VersionDeleteStorage|FullyQualifiedName~GuestGuard|FullyQualifiedName~CreditPricing"
dotnet ef database update --project src/Spectr.Data --startup-project src/Spectr.Bff
cd ../frontend-spectr-v2; npx tsc -b; npm run lint
npx vitest run src/features/stem-split src/features/results/__tests__/stems-model.test.ts src/features/how-it-works
# Dev loop / checkpoint
cd ../..; ./scripts/test-changed.ps1; ./scripts/test-changed.ps1 -Full
```

Level 3, live (stack per `docs/STARTUP.md`, `SEPARATION_PYTHON` set, flag set to the owner's user id with
`UPDATE feature_flags SET value='<uuid>' WHERE name='stem_split_enabled'`):

1. Mix-only version → + Add stems → Split this mix → leave the page → return: the notice shows progress.
2. Ready → play the four parts → Analyse the stems → the report shows the labels in "What" §5; no width,
   pan or clash anywhere; ask the coach about the bass and check it says "estimated".
3. Kill the separate worker mid-split: after restart the run is footered `died`; a second kill ends in
   `failed` ("Splitting failed. Nothing was changed."); no `sep-*` files remain; no demucs process remains.
4. Stop the separate worker, request a split, wait 30 minutes: "Splitting isn't running right now."
5. Upload real stems to the split version: the split files are gone, the review step works as before.
6. Delete a split version: `data/audio/stems/<versionId>/` is empty.
7. The owner's listening check from Success Criteria.

## Final validation checklist

- [ ] Task 0 numbers recorded; the length cap matches them.
- [ ] Goldens unchanged; the new separated golden added.
- [ ] No `torch` / `demucs` import under `components/worker/app` or `audio_analysis/separation`
      (`grep -rn "import torch\|import demucs"` returns only `models.py`, `pre_demucs.py`, `phase4_stems.py`).
- [ ] `GuestGuardInventoryTests` passes without edits.
- [ ] All seven live steps done; the listening note written.
- [ ] STARTUP.md, runbook.md, CLAUDE.md, worker README, `.env.example`, data contract updated.
- [ ] `./scripts/test-changed.ps1 -Full` green.

## Anti-patterns to avoid

- Don't flip `USE_DEMUCS`, reuse `_demucs_analyze` or `models.get_model("demucs")`, or run separation
  inside `run_pipeline` or `analyze_audio_job`.
- Don't add torch or demucs to the worker requirements, the lock, or the shared worker image.
- Don't put `separate_stems` on `arrange`, `analysis-*`, `ai` or `coach`, and don't give its pool a
  second thread.
- Don't use `proc.wait()` or `proc.kill()` alone; poll, and kill the tree.
- Don't send exception text to the browser; the code picks the sentence.
- Don't show a split stem's width, pan, mono state or clashes anywhere, and don't let a prompt reason
  about them.
- Don't call the parts "your stems" in copy. They are "parts split from your mix".
- Don't open any of the three routes to guests, and don't add separation to the how-it-works figure.
- Don't refund from the worker; don't charge with a key that lacks the attempt number.
- Don't auto-start a split (on upload, on analysis, or for the demo song).

## Out of scope

- Running it on the current prod VM; a GPU or a hosted separation service.
- More than four parts (kick/snare/hats, lead/pad), the six-source model, or `htdemucs_ft`.
- Downloading the split stems, using them in Listen or Arrange, or exporting them to a DAW.
- Splitting uploaded references (the standing rule stays) and splitting at upload time.
- An email or notification when the split finishes.
- A "remove the split stems" button (uploading real stems replaces them; deleting the version removes them).
- A separation-quality measure (for example how far the four parts are from summing back to the mix).
- Per-user storage quotas (owned by `PRPs/public-launch-cost-safety.md`).

## Risks

- **Licence of the weights** (Owner decision 1). This alone can keep the flag off for everyone but the owner.
- **Estimates may mislead.** Bleed moves per-part levels by an unknown amount on dense electronic mixes.
  The listening check against the 46-real-stem version is the only evidence; if drums/bass levels differ
  by more than a few dB, keep the feature to the allow-list and say so in the post-execution note.
- **No prod home.** Until the VM grows, this is a dev-machine feature. That is deliberate.
- **Orphan child processes** after a hard worker kill on Windows; the launcher sweep covers the dev case.

## Confidence

**6/10** for one-pass success. The pieces are well-precedented (own-queue actor, give-up hooks, flag and
charge patterns, stems storage) and the separation call is a port of working code with measured numbers.
The score is held down by breadth (analysis, worker, BFF, three frontend areas, prompts), by the
process-tree and time-limit handling that only a live kill test proves, and by the two things tests cannot
settle: whether the estimates are good enough to show, and the licence.
