# SPECTR — Startup, Restart & Troubleshooting Guide

**This is the canonical document for starting, stopping, and restarting the local
dev stack.** It is written so that an AI agent (or a human on a bad day) can bring
the stack up reliably without rediscovering old problems. If startup guidance here
conflicts with another doc, this file wins; fix the other doc.

Related docs (do not duplicate their content here):
- `docs/runbook.md` — production operations (deploy.sh, VPS, prod compose)
- `docs/launch-checklist.md` — go/no-go gates for launch
- `CLAUDE.md` — component architecture, gotchas, validation gates

---

## 1. Stack map

| Service | What | Port | Entry point |
|---|---|---|---|
| Postgres 16 | Docker container | 5432 | `docker/docker-compose.yml` service `postgres` |
| Redis 7 | Docker container (dramatiq broker) | 6379 | `docker/docker-compose.yml` service `redis` |
| BFF | .NET 10 minimal API | 5000 | `components/bff/src/Spectr.Bff` — `dotnet run` |
| Workers (×3) | Python dramatiq consumers: an **interactive** worker (`coach ai`, 4 threads), an **analysis** (batch, 1 thread) worker, and an **arrange** worker (`arrange`, 1 thread — Arrange song prep + proposal renders) — see problems #3b and #3c | none | `components/worker` — commands in section 4 |
| Frontend v2 | Vite dev server (React 19) | 5174 | `components/frontend-spectr-v2` — `npm run dev` |
| allin1 | One-shot `docker run` per track (structure detection) | none | image `allin1:latest` (built from `docker/allin1`) |
| MinIO (optional) | S3-compatible storage, off by default | 9000/9001 | compose service `minio` |

Legacy v1 (being phased out, NOT part of normal startup): FastAPI `api` on :8000
(`cd components/api && uvicorn app.main:app --reload --port 8000`) and vanilla
`frontend-spectr` (also binds :5174 — see problem #12). Do not start these unless
explicitly working on v1.

Startup order matters: **Docker infra first** (postgres + redis healthy), then
migrations, then BFF / worker / frontend in any order. All three apps are
DB/Redis-dependent at boot.

---

## 2. The one command (use this)

From the repo root, in PowerShell:

```powershell
./scripts/start-spectr.ps1
```

This is a full **restart**: it stops anything already running first, so it is safe
to run at any time and is the default answer to "start the app", "restart the
app", or "the stack is in a weird state".

What it does, in order:
1. **Stop apps** — BFF by port 5000 + `dotnet run` host by cmdline; worker via
   tree-kill of dramatiq masters + sweep of orphaned `multiprocessing-fork`
   children (see problem #3); frontend by port 5174.
2. **Start infra** — `docker compose up -d postgres redis` ONLY (never the
   compose app services, which need `JWT_KEY` + image builds). Waits up to 60 s
   for both healthchecks.
3. **Preflight** — Docker reachable + TCP probes to localhost:5432 and :6379
   from the host. On failure the apps are NOT launched (exit code 1).
4. **EF migrations** — `dotnet ef database update` (BFF owns the schema).
5. **Job recovery** — `scripts/recover-jobs.ps1` fails jobs the killed worker
   abandoned (`processing` → `failed`, `error_code=worker_unavailable`).
   `pending` jobs are left alone — their Redis messages resume on worker start.
6. **Launch** BFF, worker, frontend, each in its own `-NoExit` PowerShell window
   with live logs. Close a window to stop that one service.

Flags:

| Flag | Effect |
|---|---|
| `-StopOnly` | Stop apps + infra, don't relaunch. The clean "shut it all down". |
| `-SkipInfra` | Don't touch Docker (preflight still validates ports 5432/6379) |
| `-RecreateInfra` | `compose down` (volumes preserved) then `up -d` — fresh containers |
| `-SkipMigrations` | Skip `dotnet ef database update` |
| `-SkipRecovery` | Skip orphaned-job recovery |

Environment overrides: `$env:SPECTR_PYTHON` — absolute path to a specific
`python.exe` (e.g. a venv's); the launcher uses it for BOTH the dependency
import check and the worker window. Set it when the PATH `python` is not the
one with the worker deps installed.

Exit code 0 = clean; 1 = at least one component failed (details printed in red).

---

## 3. Fresh machine / first run

Prerequisites: Docker Desktop, .NET 10 SDK + `dotnet tool install --global dotnet-ef`,
Node 20+, Python 3.11 (venv strongly recommended).

One-time installs (order matters — `shared` first):

```bash
pip install -e components/shared
pip install -e components/analysis
pip install -r components/worker/requirements.txt
cd components/frontend-spectr-v2 && npm install
```

Install into the interpreter the launcher will use (the PATH `python`, or set
`$env:SPECTR_PYTHON`). The launcher refuses to start the worker if that
interpreter cannot `import dramatiq, audio_analysis` — and prints the fix.

Optional but recommended for full analysis output: build the allin1 image
(~10 min, ~4 GB) — without it, phase-1 structure detection is unavailable and
Phase 7 arrangement stays "not assessed" (see problem #10):

```bash
docker build -t allin1:latest docker/allin1
```

---

## 4. Manual boot (when you need one component at a time)

```powershell
# 1. Infra — postgres + redis only
docker compose -f docker/docker-compose.yml up -d postgres redis

# 2. Schema (run with the BFF stopped — file locks)
cd components/bff
dotnet ef database update --project src/Spectr.Data --startup-project src/Spectr.Bff

# 3. BFF (:5000) — Development env is REQUIRED (see problem #11)
cd components/bff/src/Spectr.Bff
$env:ASPNETCORE_ENVIRONMENT='Development'; dotnet run

# 4. Workers — THREE terminals, same split as prod (problems #3b, #3c). Always
#    pass the full flags; short forms drop the queue set.
cd components/worker
python -m dramatiq app.dramatiq_app --processes 1 --threads 4 --queues coach ai ai-guest
#    ...in a second terminal:
cd components/worker
python -m dramatiq app.dramatiq_app --processes 1 --threads 1 --queues analysis-paid analysis-free maintenance
#    ...and in a third (Arrange prep + renders; seconds of CPU each):
cd components/worker
python -m dramatiq app.dramatiq_app --processes 1 --threads 1 --queues arrange

# 5. Frontend (:5174)
cd components/frontend-spectr-v2
npm run dev
```

### Worker watchdog (recommended — stops the recurring silent worker deaths)

The worker historically dies silently (OpenMP fork abort after heavy audio
work, memory pressure from stems analyses) and leaves no logs because its
console dies with it. The `workerdash` component ships a supervisor:

```powershell
cd components/workerdash
python -m workerdash.watchdog     # keep this window open (or schedule at login)
```

- Probes process pair + dramatiq heartbeat every 30 s; two consecutive
  dead/half-dead checks → tree-kill (masters + orphaned forks, per the rule
  above) + relaunch with stdout/stderr redirected to
  `data/logs/worker-<stamp>.log` — post-crash evidence at last.
- Crash-loop guard: 3 restarts in 10 min → the watchdog STOPS restarting,
  writes `halted: true` to `data/logs/watchdog-status.json`, and the
  workerdash page (127.0.0.1:5999) shows a red crash-loop banner. Fix the
  cause, and supervision resumes on the next healthy probe.
- If you run the watchdog, let IT own the worker: don't also start a manual
  worker window. Before `./scripts/start-spectr.ps1 -StopOnly`, close the
  watchdog first — otherwise it resurrects the worker you just stopped.

To stop components manually, prefer `./scripts/start-spectr.ps1 -StopOnly`.
If you must kill the worker by hand, NEVER just kill the process whose cmdline
contains "dramatiq" — that orphans its fork (problem #3). Tree-kill instead:

```powershell
Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
  Where-Object { $_.CommandLine -match 'dramatiq' } |
  ForEach-Object { taskkill /F /T /PID $_.ProcessId }
# then sweep orphans from previous bad kills:
Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
  Where-Object { $_.CommandLine -match 'multiprocessing-fork' -and
                 -not (Get-Process -Id $_.ParentProcessId -ErrorAction SilentlyContinue) } |
  Stop-Process -Force
```

---

## 5. Verifying the stack is actually up

Do all of these before declaring success — several failure modes look "up":

1. **Frontend**: `curl -f http://localhost:5174` (or open it).
2. **BFF**: `curl -f http://localhost:5000/healthz` (liveness) and
   `http://localhost:5000/openapi/v1.json` (Development only — `MapOpenApi()`
   is gated behind `IsDevelopment()`; this local-dev check is fine, but the
   route 404s outside Development, including in prod). Dev-only aggregate:
   `GET /api/health/full` (DB, Redis, storage, worker heartbeat).
   In the BFF boot log, eyeball `S3 configured: {bool}` and the resolved
   `Storage:LocalRoot` (must point at the repo's `data/`, not `components/data/`).
3. **Workers**: there are THREE windows (`SPECTR Worker - interactive`,
   `SPECTR Worker - analysis` and `SPECTR Worker - arrange`). In each, find the single `Boot config:` line —
   check redis host:port, the queues (the line lists every DECLARED queue; the
   window title + `--queues` decide what it consumes: `coach ai ai-guest` in one;
   `analysis-paid`, `analysis-free`, `maintenance` in another; `arrange` in the third), and `storage_root=` (must be
   the repo `data/` path — NEVER `/data` on a native run, problem #7). Process
   check: 3 dramatiq masters + 3 `--multiprocessing-fork` children.
4. **Worker is CONSUMING, not just alive**: a fresh heartbeat does not prove
   consumption (problem #3). If jobs are queued, confirm the queue is draining:

   ```powershell
   docker compose -f docker/docker-compose.yml exec redis redis-cli LLEN dramatiq:analysis-paid
   docker compose -f docker/docker-compose.yml exec redis redis-cli LLEN dramatiq:analysis-free
   docker compose -f docker/docker-compose.yml exec redis redis-cli LLEN dramatiq:ai
   docker compose -f docker/docker-compose.yml exec redis redis-cli LLEN dramatiq:arrange
   ```

   Numbers should trend to 0 within seconds. `GET /api/health/worker` reports
   heartbeat age only, and ANY live worker keeps it fresh — it can be fooled by
   a half-dead worker, and by one pool being down while the other is up.
5. **End-to-end**: upload a track; a healthy worker takes an ~8-min track
   through all phases in ~75 s (structure detection continues in background).
6. Frontend shell shows the DevHealthDot (dev builds) — red means a probe failed.

### Where worker evidence lives (check this FIRST when a worker misbehaves)

Every worker process writes to `data/logs/worker/` (prod: `/data/logs/worker/`;
override with `WORKER_LOG_DIR`), independent of its console window:

| File | What |
|---|---|
| `runs/<date>/<HHMMSS-mmm>_<actor>_<message_id>.log` | ONE file per message attempt: header (actor, args, pool, pid, git sha, retry #), every log line of that run, footer `=== END status=ok\|failed\|timed_out\|skipped\|died` + traceback |
| `pool-<pool>.log` | Rolling log of the whole process (10 MB × 5) — boot lines, sweeps, everything |
| `crash-<pool>.log` | `faulthandler` native stack dumps that happened between runs (+ a line per process boot) |

- **`status=died`** = the process exited mid-run with no Python unwinding
  (native crash e.g. #8, OOM kill, or a forced stop/restart). Written by the
  NEXT boot of the same pool. If the crash was native, the faulthandler stack
  is in that run file right above the footer.
- **No footer** = the run is still in progress, or its pool hasn't restarted yet.
- A run that hangs inside C code past its time limit + 60 s gets an all-threads
  stack dump in its file even though dramatiq's interrupt can't fire.
- **Poison guard**: a message whose earlier attempts died
  `WORKER_CRASH_MAX_ATTEMPTS` times (default 2) is skipped and parked in the
  dead-letter queue, and its job is failed with `error_code=worker_crashed`,
  instead of crash-looping the worker.
- workerdash → **Run logs** tab lists/filters them (and the Operations
  drill-down shows a job's runs). Retention: `WORKER_LOG_RETENTION_DAYS` (14).

---

## 6. Common problems (all previously encountered — check here FIRST)

### #1 Bare `docker` silently no-ops in PowerShell
A 0-byte extensionless `C:\WINDOWS\system32\docker` shadows the real CLI on this
box. In a pipeline, bare `docker …` is treated as a document and does nothing
(`$LASTEXITCODE` unset; or "Cannot run a document in the middle of a pipeline").
**Fix**: resolve explicitly — `$d = (Get-Command docker.exe).Source; & $d compose …`.
`start-spectr.ps1` already does this; do the same in any ad-hoc command.

### #2 Ports 5000/5432/6379 squatted by a dead PID → reboot
When the WSL2/Docker Desktop backend wedges, a dead `wslrelay.exe` leaves zombie
`[::1]:<port>` LISTEN sockets on 5000/5432/6379 (one dead PID owns all three;
`Get-NetTCPConnection` shows a LISTEN whose PID `Get-Process` can't find).
Nothing clears them — not `wsl --shutdown`, not killing WSLService, not bouncing
WinNAT. **Only a reboot fixes it.** Docker is ALSO down in this state, so IPv4
workarounds are pointless (Postgres/Redis are gone too). Recovery: reboot →
start Docker Desktop → `./scripts/start-spectr.ps1`.

### #2b Live `wslrelay.exe` on `[::1]:5432`/`[::1]:6379` while Docker is healthy — IPv4 fix (no reboot)
A different variant of #2: here Docker Desktop IS healthy and the containers
ARE up, but a live `wslrelay.exe` process is still listening on `[::1]:5432`
and `[::1]:6379` from an earlier session. `localhost` resolves to `::1` first
on this machine, so connections land on the relay, get accepted, and are
never answered. Symptoms: the BFF test suite mass-skips/fails at host
startup, and the Python worker test suite HANGS in `psycopg2` (an indefinite
hang, not an error). IPv4 (`127.0.0.1`) works fine throughout. **Fix without a
reboot** — point every consumer at `127.0.0.1` explicitly:
- BFF / `dotnet ef` / `dotnet test`: env `ConnectionStrings__Postgres="Host=127.0.0.1;..."` and `Redis__ConnectionString=127.0.0.1:6379`. The BFF test helper `TestDb.RedisEndpoint()` honors `Redis__ConnectionString`.
- Worker: set `REDIS_URL` / `DATABASE_URL` in `components/worker/.env` to `127.0.0.1`.
- pytest: `DATABASE_URL=postgresql+psycopg2://u:p@127.0.0.1/test` and `REDIS_URL=redis://127.0.0.1:6379/0`.
A reboot also clears the stray relay (like #2), but isn't required once
everything points at IPv4.
**Since 2026-11-25 `start-spectr.ps1` does the BFF half itself** (`Use-IPv4Infra`): unless you exported
them, it sets `ConnectionStrings__Postgres` (appsettings' string with `Host=127.0.0.1`) and
`Redis__ConnectionString=127.0.0.1:6379` for `dotnet ef database update` and the BFF window. Before
that, every launch on this machine logged "dotnet ef database update failed … The operation has timed
out", and a BFF started with `localhost` could exit during boot. The worker still reads its own `.env`.

**Related launcher fix (same day): stale Vite servers.** `Get-NetTCPConnection` can miss Vite's `[::1]`
listener, so the stop step said "Frontend: nothing running" while one was serving, and each new Vite
started on :5175, :5176, … (five stale ones were found), outside the BFF's CORS allow-list. Stop-Apps
now also kills `node … frontend-spectr-v2 … viteinite.js` by command line (vitest is untouched), and
`Spectr.Bff.exe` by image name.

### #2d Docker engine gone mid-session: `docker-desktop` WSL distro `Stopped`, Docker Desktop still open — restart Docker, no reboot
Seen THREE times on 2026-09-20 (21:13, 22:31, 23:04 local). Symptoms: everything that needs Postgres/Redis hangs or times out
(`/healthz` never answers, `dotnet ef database update` → `Npgsql … timed out`,
BFF tests mass-skip with "Postgres unreachable"); `docker.exe ps` hangs for
minutes then fails with `… dockerDesktopLinuxEngine … EOF`; `wsl -l -v` shows
**both** `docker-desktop` and `Ubuntu` as `Stopped` while the Docker Desktop
processes are still running. Ports 5432/6379 are still LISTENING — but the
owner is a LIVE `com.docker.backend` PID (that is how you tell it from #2,
where the owner PID no longer exists).

What happened (from `%LOCALAPPDATA%\Docker\log\host\com.docker.backend.exe.log`):
the whole WSL utility VM was torn down underneath Docker —
`Wsl/Service/0x80072746` ("connection forcibly closed"), then
`engine stopped unexpectedly` / `wsl-bootstrap: exit status 1`. Windows' Hyper-V
logs show an ORDERLY pause + NIC delete at the same second and no crash event,
no WSL package update and no WSLService restart. Nothing in this repo runs
`wsl --shutdown`.

**Most likely cause (strong correlation, mechanism not proven): allin1 structure
detection on a LONG track.** The engine had been up 12.5 h. The first death came
6 minutes after a 9-minute MP3 was uploaded; that version had a second job stuck
in `processing` at phase `Arrangement` = the `docker run allin1:latest` container
(4 GB image, CPU, 30-minute timeout, **no `--memory` limit at the time** —
`audio_analysis/structure/docker_allin1.py`). It was re-run after each stack
restart and the VM went down again 35 and 19 minutes later. After that job was
marked `failed` the engine stayed up.

**Fixed (G4):** the container now runs with `--memory` and `--memory-swap` both
set to `ALLIN1_MEMORY_LIMIT` (default `4g` on a dev laptop — G4 fix1 lowered
this from the original `6g`; prod sets its own value explicitly, see
`docs/runbook.md` "Sizing the structure-detection memory cap"; equal, not
higher, swap so it can't page the host to death). Docker OOM-kills the
container instead, and the analysis still completes — arrangement comes back
"not assessed" rather than the VM going down. If a long track now reports
arrangement as "not assessed" instead of a score, raise `ALLIN1_MEMORY_LIMIT`
and give WSL more RAM in `.wslconfig`. G4 fix1 also validates the value: a
malformed one (a typo, not a docker size like `3g`/`512m`) logs a loud ERROR
and falls back to the default instead of silently disabling structure
detection on every analysis. Setting it to `""` or `"0"` is still the
intentional escape hatch, but now WARNS on every container launch — it
returns to the pre-cap state in which a long track can take the whole VM
down, exactly as it did three times before this fix. The "avoid
analysing long tracks on this machine" caution is lifted once this has been
verified against a real long track. Until then, treat "Docker died a few
minutes after uploading a long track" as this history, and before restarting
the workers fail the stuck job so it cannot run again:
```sql
select id, status, current_phase from analysis_jobs where status = 'processing';
update analysis_jobs set status = 'failed', error_code = 'structure_detection_killed_docker' where id = '<that id>';
```
(Also seen while diagnosing: BFF integration tests enqueue real
`analyze_audio_job` messages into the dev Redis; the live worker dead-letters
them — 475 had piled up in `dramatiq:analysis-free.XQ`. Harmless, but noisy.)

**Fix (about 2 minutes, no reboot):**
```powershell
& 'C:\Program Files\Docker\Docker\resources\bin\docker.exe' desktop restart
# wait until `docker.exe ps` answers, then:
./scripts/start-spectr.ps1        # with the 127.0.0.1 overrides from #2b / #2c
```
The launcher re-creates the containers (Postgres data survives — it is a
volume), applies pending migrations and marks any job stranded in `processing`
as a re-runnable failure. Anything that was mid-test must be re-run: results
from the outage window are skips/timeouts, not passes. If `docker desktop
restart` itself hangs, fall back to #2 (reboot).

### #2c Running the stack from a git worktree
A fresh `git worktree` checkout has none of the git-ignored files the main
checkout carries: `.env`, `components/worker/.env`, `docker/.env` (compose
needs `JWT_KEY` from it — see #14). Copy them over from the main checkout
first. The worktree's own `data/` directory is empty (uploads/models live in
the main checkout's `data/`) — export `Storage__LocalRoot=<main checkout
path>/data` before launching the BFF (the BFF reads NO `.env`, per section 7 —
env var only) and set `STORAGE_LOCAL_ROOT` in the worktree's
`components/worker/.env` to the same path. Editable Python installs
(`pip install -e components/shared`, `pip install -e components/analysis`)
bind ONE checkout machine-wide — whichever ran `pip install -e` last. Do NOT
re-run `pip install -e` from a worktree to "fix" that: it silently rebinds
every other checkout's (and other sessions') worker to yours. Instead the
launcher puts the launching checkout's `components/shared` and
`components/analysis/src` first on `PYTHONPATH` for the worker windows and the
import pre-flight (PYTHONPATH wins over editable installs), and prints the
path it used. A worker started by hand needs the same:
`$env:PYTHONPATH = "<checkout>\components\shared;<checkout>\components\analysis\src"`.
Symptom of getting it wrong (seen 2026-10-01): the worker imports another
checkout's `aimusic_shared`, missing that branch's new columns — e.g. every
LLM call logs "metering write failed" for absent `llm_calls` cache-token
columns. Check with
`python -c "import aimusic_shared, audio_analysis; print(aimusic_shared.__file__, audio_analysis.__file__)"`.
Caveat: the workerdash restart button / watchdog launch workers through
`worker_ctl.py`, which does not set this PYTHONPATH — restart a worktree's
worker with the launcher.

### #3 Half-dead worker: heartbeat fresh, queue not draining
The dramatiq worker is TWO processes: a master (`python -m dramatiq …`) and a
child forked via multiprocessing whose cmdline contains `--multiprocessing-fork`
but NOT "dramatiq". Killing only the master orphans the child, which keeps
refreshing `dramatiq:__heartbeats__` while consuming nothing. Symptoms: uploads
stuck at "pending 0%" forever; fix-rack GET returns 204 forever; health endpoint
says healthy. **Fix**: `./scripts/start-spectr.ps1` (its stop phase tree-kills
masters and sweeps orphans), or the manual tree-kill in section 4. The restarted
worker recovers the unacked backlog automatically.

### #3b Coach reply / Triage hangs for minutes while an analysis is running
A batch worker is ONE process with ONE thread (`--processes 1 --threads 1` — Demucs
and the pipeline are memory-heavy), and Dramatiq has no cross-queue priority
(`--queues` is an unordered set; equal-priority messages run in arbitrary
order). With a single all-queues worker, a `coach_reply` — ~20 s of real work —
waits behind whatever batch job holds the thread: a ~10-minute
`analyze_audio_job`, a multi-minute allin1 structure run, then triage, 40–90 s
specialists and the fix rack. Seen 2026-09-19: replies asked during an upload
sat `pending` for 4–14 minutes, the chat showed an empty "Coach" bubble, and
the BFF's 30 s SSE idle fallback made the stream look broken. Diagnose: `coach`
rows in `coach_messages` stuck `pending` with no matching `purpose='coach'` row
in `llm_calls`, while `dramatiq:coach.msgs` HLEN > 0 and the worker's fork has a
long-running child (`docker run … allin1`, or the pipeline). The same thing
hit Triage after the coach got its own worker (seen 2026-10-01): `run_triage`,
`run_specialist` and `generate_fix_rack` were on `analysis-paid`, drained by the
batch worker, so opening a report right after an analysis showed no
recommended specialists and none auto-ran until the allin1 run finished.
**Fix (current topology)**: an INTERACTIVE worker consuming `coach ai ai-guest` with 4
threads, plus a one-thread batch worker on `analysis-paid analysis-free
maintenance`. `ai` carries run_triage / run_specialist / generate_fix_rack —
I/O-bound LLM calls, no DSP — so threads let a coach reply run alongside a
60 s specialist (thread-safety: the gateway's per-loop semaphores are
thread-local and its circuit breaker is locked; DB sessions are per call).
Prod: `worker-paid` = `WORKER_QUEUES "coach ai"` + `WORKER_THREADS 4`;
`worker-free` = the batch set + `WORKER_THREADS 1` (infra/compose.prod.yml).
Guests' AI work is routed to its own `ai-guest` lane (`GuestLimits.AiQueueFor`)
so demo traffic never takes the interactive threads nor waits behind batch
work: prod runs it as a separate one-thread service `worker-guest-ai`
(`WORKER_QUEUES "ai-guest"`, `WORKER_THREADS 4`); dev folds it into the
interactive worker (no 4th window). The launcher, the workerdash
restart button and the watchdog all launch this split (`WORKER_POOLS` /
`pool_threads` in `components/workerdash/workerdash/worker_ctl.py`). Never
"simplify" back to one all-queues worker, and never raise `--threads` on the
BATCH worker (two analyses would then run at once). Messages enqueued on
`analysis-paid` for the three AI actors before the move still dispatch by
`actor_name` and drain on the batch worker. To rescue replies already stuck
behind a busy all-queues worker without killing its job: start the interactive
worker, then `RPUSH dramatiq:coach <message_id>` for each id in
`HKEYS dramatiq:coach.msgs` — `coach_reply` is idempotent (a second delivery
no-ops on `status != 'pending'`).

### #3c Arrange stuck on "Getting your song ready…" / proposal row shimmers forever
Arrange's DSP (`prepare_arrangement` — grid, sections, energy per version, and
`render_arrangement` — one FLAC per proposal) rides its own `arrange` queue,
consumed ONLY by the one-thread `SPECTR Worker - arrange` window (prod:
`worker-arrange`). It is deliberately not on the analysis pool (it would wait
minutes behind an analysis + allin1 run) nor the interactive pool (it would
hold threads meant for chat). If that window is closed or half-dead (#3), every
prep stays `pending` (`arrange_preps.status`) and proposals stay `pending` /
`rendering`, while the Arranger chat itself (`run_arranger`, on `ai`) still
replies. Diagnose: `LLEN dramatiq:arrange` > 0 and not draining. Fix: restart
the stack (or just that worker with the section-4 command). Both actors are
idempotent per row, and their give-up hooks fail a timed-out row instead of
leaving it in progress.

**Arranger reply takes minutes in dev (`USE_CLAUDE_CLI=1`).** The CLI
transport runs every LLM call in the process one at a time (`_cli_lock` in
`llm/gateway.py`). So an Arranger turn sent while a report's specialists are
running waits behind each of them (30–130 s apiece). One turn can also make
two calls (rule/schema retry). Seen 2026-11-24: a turn took ~4 min, and with
the original 180 s actor limit it timed out ("Arranging is unavailable right
now"). The limit is now `2 × TIMEOUT_S + 180 s`. Prod uses the API with
parallel calls and is not affected. The worker run log line
`run_arranger …: retrying — <rule>` says why a turn needed a second call.

### #4 Uploads stuck at `pending`, empty `final_json` → worker not running
If a new job sits at `status: pending`, `current_phase: ""`, the worker is down
or half-dead (#3). Confirm: `LLEN dramatiq:analysis-paid` / `analysis-free`
non-zero and NOT draining. Restart via the launcher. Note tier routing:
pro/credits jobs → `analysis-paid`, free/anon → `analysis-free`.

### #5 `dotnet build` fails: file lock on `Spectr.Bff.exe`
A BFF instance is still running and holds `bin/Debug/net10.0/Spectr.Bff.exe`.
**Fix**: `./scripts/start-spectr.ps1 -StopOnly` (kills by port AND the
`dotnet run` host by cmdline), then build.

### #6 Launcher refuses to start the worker (import check)
`python` on PATH cannot `import dramatiq, audio_analysis` (the system python
typically can't). **Fix**: install the deps into that interpreter (section 3),
or point `$env:SPECTR_PYTHON` at the prepared venv's `python.exe`. The launcher
intentionally fails loud here rather than opening a worker window that dies
instantly.

### #7 Every job fails file resolution / uploads "vanish"
The worker's `storage_root` is wrong. `/data` is valid ONLY inside the compose
container; a native Windows run must resolve the repo's `data/` directory.
The built-in default resolves it from the repo checkout automatically; pin it
only if your layout differs, via `STORAGE_LOCAL_ROOT=<absolute path to your
clone>/data` in `components/worker/.env`. Check the worker's boot
`storage_root=` line; it warns if the directory doesn't exist.

### #8 Worker fork dies silently after audio work (OpenMP abort)
Evidence: the run shows `status=died` in `data/logs/worker/runs/` with a
faulthandler `Fatal Python error: Aborted` stack above the footer (section 5).
librosa (numba) and torch/demucs each ship an OpenMP runtime; loading both in
one process aborts it ("OMP: Error #15 … libiomp5md.dll already initialized") —
no traceback, master left half-alive, queue stops draining (looks like #3).
**Fix (already in `components/worker/.env` — do not remove)**:
`KMP_DUPLICATE_LIB_OK=TRUE`, `OMP_NUM_THREADS=1`, `MKL_NUM_THREADS=1`,
`NUMBA_NUM_THREADS=1`.

### #9 Old Redis backlog replays on worker start
After a dead-worker period the dev Redis can hold hundreds of stale messages
that all replay at once. The launcher's recovery step fails orphaned
`processing` jobs; if you need a full purge (dev only — destroys ALL queued
jobs): `docker compose -f docker/docker-compose.yml exec redis redis-cli FLUSHDB`.

### #10 Analysis output thin / arrangement stuck "analyzing" or "not assessed"
Structure detection runs allin1 in a Docker container (`allin1:latest`), not
in-process. If Docker is down or the image isn't built, Phase 7 arrangement is
"not assessed" (non-fatal, rest of the analysis is fine). Build:
`docker build -t allin1:latest docker/allin1`. CPU runs take ~6-7 min per full
track in the background (deferred — doesn't block the main pipeline); timeout is
env-tunable via `ALLIN1_TIMEOUT` (default 1800 s). `ALLIN1_USE_GPU=1` for GPU.

### #11 BFF must run with `ASPNETCORE_ENVIRONMENT=Development`
`appsettings.json` deliberately carries no signing keys; dev keys live in
`appsettings.Development.json`. Non-Development environments refuse to boot
without real keys, and dev-only endpoints (e.g. `/api/auth/dev-login`) 404.
`dotnet run` picks Development up from `Properties/launchSettings.json`, but
**passing `--urls` on the command line bypasses the launch profile and flips
you to Production** — if you need a custom URL, set `$env:ASPNETCORE_URLS`
plus `$env:ASPNETCORE_ENVIRONMENT='Development'` instead.

### #12 Port 5174 collision: legacy frontend vs v2
Legacy `components/frontend-spectr` ALSO binds 5174 (proxying to :8000). If the
wrong frontend answers on 5174, you'll see the old UI or dead `/api` calls.
Only one can run; the launcher's stop phase kills whatever holds 5174. Don't
start the legacy frontend unless working on v1.

### #13 Coach shows "offline" while using the Claude CLI
With `USE_CLAUDE_CLI=1` (subscription auth, dev-only) the LLM spend gate is
bypassed, but a stale `analyses.degradation_notice` with `reason='tier_budget'`
makes the BFF return `coach_offline` before the worker is touched. Diagnose:
`SELECT degradation_notice::text, count(*) FROM analyses WHERE degradation_notice IS NOT NULL GROUP BY 1`.
Clear stale rows:
`UPDATE analyses SET degradation_notice = NULL WHERE degradation_notice->>'reason'='tier_budget'`.
Also note: coach STREAMING is SDK-only — it needs a real `ANTHROPIC_API_KEY`
even in CLI mode; specialist verdicts work via the CLI.

### #14 Compose refuses even `down` without JWT_KEY
The compose file substitutes `${JWT_KEY}` for its app services, so bare
`docker compose -f docker/docker-compose.yml down` can fail on a machine with
no root `.env`. **Fix**: root `.env` (from `.env.example`) or prefix inline:
`$env:JWT_KEY='devkey'; docker compose -f docker/docker-compose.yml down`.
The launcher avoids this entirely by naming `postgres redis` explicitly.

### #15 `dotnet ef database update` warns `PendingModelChangesWarning`
Entity edits exist with no migration scaffolded yet. The applied schema is
current; EF just refuses to validate the drifted model. Non-fatal — the
launcher warns and continues. Scaffold when ready:
`dotnet ef migrations add <Name> --project src/Spectr.Data --startup-project src/Spectr.Bff`.

### #16 Legacy uvicorn orphans holding :8000 (v1 only)
`uvicorn --reload` spawns a child via `multiprocessing.spawn`; killing the
parent leaves the child on the port, and `Get-Process` can't see spawn workers.
Use `tasklist` + WMI (`Get-CimInstance Win32_Process`) to find and kill both.

---

## 7. Environment / config reality map

A fresh clone boots with working defaults; `.env` files are only needed for
non-default settings. Who reads what:

| Consumer | Reads | Notes |
|---|---|---|
| BFF | `appsettings.json` + `appsettings.Development.json` + `Properties/launchSettings.json` | Does NOT read any `.env`. Shell env vars in double-underscore form (`Jwt__Key`, `Storage__LocalRoot`) override. |
| Worker | `components/worker/.env` (dotenv, loaded by `app/dramatiq_app.py`) | This repo has a committed one: machine-specific `STORAGE_LOCAL_ROOT` (#7), OpenMP stability block (#8), `USE_CLAUDE_CLI=1` + `LLM_FAKE=0` (dev LLM via Claude CLI subscription). `LLM_FAKE=1` = canned replies, zero spend. |
| docker compose | root `.env` (`${VAR}` substitution) | `JWT_KEY` etc. Needed for compose app services and even `down` (#14). Root `.env.example` is the canonical secret inventory. |
| Frontend v2 | `.env.local` (optional) | All optional in dev. |

Other startup-relevant env: `$env:SPECTR_PYTHON` (launcher's worker
interpreter), `TORCH_HOME=data/models` (model cache location),
`ALLIN1_TIMEOUT` / `ALLIN1_USE_GPU` (#10).

Dev conveniences already on in Development: `Auth:DevAutoVerify` (registration
auto-verifies; verification links also print to the BFF console).

**Guest demo sandbox (`/demo`).** Gated by the `demo_enabled` feature flag
(seeded `false`; flip live in the `feature_flags` table, no restart —
`docs/azure-deploy-remaining-work.md`, "Guest demo and guest uploads"). A dev
snapshot lives at `<storage root>/audio/demo/snapshot/` (dev storage root
resolves to repo `data/`, so `data/audio/demo/snapshot/snapshot.json` plus
its per-export asset subdirectories) and is exported locally the same way as
prod: `POST /api/admin/demo/snapshot {"versionId": "<id>", "reason": "..."}`
with the `X-Admin-Key` header (`AdminEndpoints.cs`). Without a snapshot
installed, a fresh registration/`/demo` falls back to the seeded sine-tone
"Demo: Sample Report". The committed `components/worker/.env` sets
`USE_CLAUDE_CLI=1` + `LLM_FAKE=0` (real Claude CLI replies). For free,
deterministic smokes set BOTH `LLM_FAKE=1` AND `USE_CLAUDE_CLI=0` in the shell
BEFORE running `./scripts/start-spectr.ps1` — `USE_CLAUDE_CLI` takes
precedence over `LLM_FAKE` (`components/worker/app/llm/settings.py`), so
`LLM_FAKE=1` alone still makes real CLI calls (confirmed 2026-09-22: the
`llm_calls` table showed `model = claude-cli` rows). Env vars set in the
launching shell reach the worker windows and win over the `.env` file
(dotenv never overrides a variable already set). Check with
`SELECT model FROM llm_calls ORDER BY created_at DESC LIMIT 5;` — fake mode
writes no `claude-cli` rows. Restart without both variables to get real
replies back.

**MinIO / S3 is strictly optional.** Default is local-disk storage: with all
`Storage__S3__*` unset the BFF answers 501 `presigned_unavailable` and the
frontend transparently uses the proxy upload path. To exercise the presigned
path: `docker compose -f docker/docker-compose.yml up -d minio` and set the
`Storage__S3__*` vars (root `.env.example`; `ServiceUrl` is the on/off switch).
S3 configured but MinIO down returns a typed 503 `storage_unreachable` and the
client falls back to the proxy path — uploads keep working, but you're then
testing the proxy path, not the presigned one.

---

## 8. Production

Not covered here — see `docs/runbook.md` (`./deploy.sh <sha>` / `redeploy` /
`rollback`, `infra/compose.prod.yml`, boot-time EF migrations, two-pool worker
topology W1 `worker-paid` / W2 `worker-free` / W3 `worker-guest-ai`). Note `docker/docker-compose.prod.yml`
is only a DEV prod-parity overlay for the queue split — the real prod stack is
`infra/compose.prod.yml`.
