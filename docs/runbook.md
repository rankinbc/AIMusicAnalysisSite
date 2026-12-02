# SPECTR Operations Runbook

Operational checklists the architecture references (architecture.md "Repo
additions"). Sections land with the story that creates the concern.
Launch gates live in `docs/launch-checklist.md` (story 10.8).

## Stuck job (story 10.8 / NFR31)

Symptoms: job pinned at `processing`, user report, or the failure-spike
alert.

1. Triage: `GET /api/health/worker` — heartbeat age + queue depth.
   Heartbeat stale = the worker POOL is down; depth climbing with a fresh
   heartbeat = jobs are slow, not stuck.
2. Worker down? `docker compose -f compose.prod.yml logs --tail 100
   worker-paid worker-free worker-guest-ai` → `./deploy.sh redeploy` restarts the stack.
   Queued jobs SURVIVE (redis AOF; NFR16) and resume on restart.
3. Single stuck job: the reaper (3.5) auto-fails jobs whose worker
   heartbeat went stale (`error_code=worker_unavailable`). Credits are
   NOT auto-refunded on this code (deliberate — only `invalid_file`
   reverses); if a credits-tier user lost a spend to an outage, refund
   manually: `POST /api/admin/refunds {"userId":…,"credits":1,"reason":…}`.
   Give the reaper its interval before intervening.
4. Dead letters: `docker compose exec redis redis-cli KEYS 'dramatiq:*.XQ'`
   then `LRANGE <key> 0 5` — messages land here after max_retries
   (7-day TTL is dramatiq's DEFAULT, not configured — re-verify on
   dramatiq upgrades).
   Re-run via the product (re-analyze) rather than raw requeue: dispatch
   re-checks entitlements/abuse arms.
5. Still wedged: per-phase re-run buttons (AnalysisTab) re-run a single
   phase in place; `POST /api/versions/{id}/analyze` re-runs the pipeline.

## Webhook backlog (story 10.8)

The `spectr-webhook-failures` alert (10.4) fires on rows stuck >15 m or
errored in 30 m.

1. Inspect: `SELECT id, event_type, received_at, processing_error FROM
   webhook_events WHERE processed_at IS NULL OR processing_error IS NOT
   NULL ORDER BY received_at DESC LIMIT 20;`
2. `processing_error` set → the handler threw: check BFF logs for the
   event id, fix the cause. The dedupe skip is conditional on
   `processed_at IS NOT NULL`, so a **Stripe dashboard → resend** of the
   same event RE-PROCESSES it (this is the designed recovery path).
3. `processed_at IS NULL` with no error → the event never finished
   dispatch (crash mid-handler): resend from the Stripe dashboard
   (Developers → Events → Resend). Resend/svix (email webhooks) retry
   automatically on 5xx — a 503 from an unconfigured secret self-heals
   once the secret lands.
4. Backlog cleared but state drifted (missed period)? The billing
   reconciliation sweep is DETECT-ONLY (logs `ReconciliationDrift`
   warnings; it never writes, and it re-runs on BFF restart — there is
   no force trigger). Correction = resend the missed webhook from the
   Stripe dashboard, or align `subscriptions` manually against the
   dashboard as a last resort.

## LLM budget breach (story 10.8 / FR16)

The `spectr-llm-budget-80` alert fires at 80% of
`feature_flags.llm_budget_global_usd`.

1. Where is it going? `SELECT tier, purpose, count(*),
   round(sum(cost_usd), 2) AS usd FROM llm_calls WHERE created_at >=
   date_trunc('month', now() AT TIME ZONE 'utc') GROUP BY 1, 2 ORDER BY
   4 DESC;`
2. Legitimate growth → raise the ceiling (audited, no deploy):
   `PUT /api/admin/flags/llm_budget_global_usd {"value":"400","reason":"…"}`.
3. Abuse-shaped (one tier, coach-heavy) → the 10.6 play: tighten
   `dispatch_per_ip_hourly`, check the billing trail, ban.
4. At 100% (API transport) the gateway HARD-STOPS: analyses complete with
   rule-engine verdicts + a degradation banner instead of LLM specialists
   — the product degrades, it doesn't break. Coach returns its offline
   copy. Nothing to restart; service resumes when the month rolls or the
   ceiling rises.

## Turning credits on (credit economy rollout)

Credits are seeded OFF (`credits_enabled='false'`: everyone premium, no
charges, no labels). To launch the economy (prices: PRPs/archive/2026-10-01_credit-economy.md):

0. **Pre-flip: convert legacy balances.** Before this economy, one credit was
   one analysis (packs of 5 and 10). Now an analysis costs 100 credits, so any
   existing balance would be devalued 100x. Count the affected buyers first:
   ```sql
   SELECT user_id, count(*) AS purchases, sum(amount) AS purchased_credits
   FROM credit_ledger
   WHERE reason = 'purchase' AND amount IN (5, 10)
   GROUP BY user_id;
   ```
   If this returns rows, convert each such user's balance BEFORE flipping
   `credits_enabled`: multiply their current balance
   (`SELECT sum(amount) FROM credit_ledger WHERE user_id = ...`) by the
   old-to-new ratio (x100; analysis price 100 vs. the old 1) with a
   compensating, keyed `adjustment` ledger entry of `balance * 99` credits
   (the ledger is append-only — never UPDATE). If it returns nothing,
   there is nothing to convert.
1. Stripe Dashboard: create three one-time USD Prices — 500 credits / $4,
   1,500 / $10, 5,000 / $30. Set `STRIPE_PRICE_CREDITS_500`,
   `STRIPE_PRICE_CREDITS_1500`, `STRIPE_PRICE_CREDITS_5000` in the prod
   `.env` (compose maps them to `Stripe__CreditPackPrices__*`), then
   `./deploy.sh redeploy`.
2. Raise `LLM_BUDGET_GLOBAL_USD` / the `llm_budget_global_usd` flag (prod
   default is $10/month; see "LLM budget breach") and confirm
   `llm_budget_credits_usd` is set.
3. Flip the flags (BFF cache <= 60 s, no restart). The sign-up bonus replaces
   the free allowance:
   ```sql
   UPDATE feature_flags SET value='0' WHERE name IN ('free_analyses_per_month','coach_free_followups');
   UPDATE feature_flags SET value='true' WHERE name='credits_enabled';
   ```
4. **Wait > 60 s after step 3** (the BFF flag cache), then grant the sign-up
   bonus to already-verified accounts (idempotent, safe to re-run; header per
   "Admin surface"). Run too early it silently returns `granted: 0` because the
   cached `credits_enabled` is still false (seen in the 2026-10-01 rollout). A reason is required and is written to
   `audit_log`:
   `curl -X POST -H "X-Admin-Key: $ADMIN_API_KEY" -H "Content-Type: application/json" -d '{"reason":"credit economy rollout"}' https://<host>/api/admin/credits/backfill-signup-bonus`
5. Watch `llm_calls` cost per analysis for a week and retune the
   `credit_cost_*` flags.

Note on worker LLM lanes: while `credits_enabled` is off the BFF stamps every
job `tier='pro'` (everyone is premium), so worker LLM spend (triage,
specialists, coach) meters in the **pro** budget lane, not the free one. This
is intended — it is the same premium experience the kill switch promises. Once
credits are on, jobs are stamped with the real tier again.

Kill switch back: `UPDATE feature_flags SET value='false' WHERE name='credits_enabled';`

## Turning Arrange on (PRPs/archive/2026-11-25_arrange-m1-m3.md)

Arrange is behind the `arrange_enabled` flag, seeded `'false'`. Values:
`'false'` (off), `'true'` (every non-guest user), or a comma-separated list of
user UUIDs (early access). It propagates within 60 s with no restart.

1. **Deploy the `worker-arrange` service first** (infra/compose.prod.yml: same
   image, `WORKER_QUEUES "arrange"`, `WORKER_THREADS 1`). Without it every
   song prep and proposal render queues forever (STARTUP.md #3c). The
   Structure card on reports depends on it too: it reads the same song prep,
   and preps are enqueued after every versioned analysis whatever the flag says.
2. One account first:
   `UPDATE feature_flags SET value='<user uuid>' WHERE name='arrange_enabled';`
3. Watch cost per proposal before widening:
   `SELECT count(*), avg(cost_usd), max(cost_usd) FROM llm_calls WHERE purpose='arrange' AND created_at > now() - interval '7 days';`
   The per-message credit price is `credit_cost_arrange` (default 3), only
   charged while `credits_enabled` is on.
4. Renders are FLAC under `audio/arrange/{versionId}/{proposalId}/`. Version,
   song and account deletion remove them. Renders of never-kept proposals
   are not swept yet (follow-up).

Off again: `UPDATE feature_flags SET value='false' WHERE name='arrange_enabled';`

## Prompt rollback (story 1.1 mechanism / 10.5 writer)

No deploy, effective ≤60 s (worker pin TTL):
`PUT /api/admin/prompts/{slug} {"pinnedVersion":"1.2.0","reason":"…"}` —
serves `prompts/experts/versions/{Name}@{version}.md`. `null` unpins back
to the live file. Slugs = the specialist catalog; versions must match
`^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$`. Audited (`prompt_pin`).

## Production deploy & rollback (story 10.1)

Topology (AR29): single VPS, `infra/compose.prod.yml` — caddy (auto-TLS,
SPA/funnel statics, `/api` + crawler-UA proxy), bff, worker-paid (W1:
coach + analysis-paid), worker-free (W2: analysis-free + maintenance),
postgres:16, redis:7 (AOF on — the queue IS durable state). Only caddy
publishes ports; the BFF has no direct ingress (which is what makes
`ForwardedHeaders__Enabled=true` safe).

### First-time VPS setup

1. Docker + compose plugin; `mkdir -p /opt/spectr`.
2. Copy `infra/{compose.prod.yml,deploy.sh,backup.sh,restore-test.sh}` (CI
   re-ships all four on every deploy); `chmod +x *.sh`.
3. Create `/opt/spectr/.env` — **chmod 600** (AR31). Required keys are
   listed in the compose header; generate signing keys with
   `openssl rand -base64 48`. `SPECTR_REQUIRE_STRIPE=1` and
   `SPECTR_REQUIRE_EMAIL=1` are baked into the compose — boot fails on
   missing billing/email config by design.
3b. **GHCR pull auth** — the images are private by default:
   `docker login ghcr.io -u <github-user> -p <read-only PAT (read:packages)>`
   once on the VPS (credentials persist in ~/.docker). Without this the
   first `deploy.sh` dies at `pull` with `denied`.
4. Point DNS at the VPS; `SPECTR_DOMAIN` drives Caddy's auto-ACME.
5. GitHub repo secrets: `VPS_HOST`, `VPS_USER`, `VPS_SSH_KEY` (deploy key,
   `/opt/spectr` writable). Until set, CI pushes images and skips the
   deploy step gracefully.
6. First boot applies EF migrations automatically
   (`Migrations__ApplyAtBoot=true`, advisory-lock-serialized).

### Deploy + rollback (NFR29)

- CI on master: gates → images pushed to GHCR (`spectr-{bff,worker,web}`,
  `:sha` + `:latest`) → trivy CRITICAL scan → SSH →
  `/opt/spectr/deploy.sh <sha>` (pin, pull, up, `/healthz` verify with
  AUTO-rollback on failure).
- Manual rollback — one command: `ssh <vps> '/opt/spectr/deploy.sh rollback'`
  (repins the previous image set from `.deploy-state`).
- Image retention — after a healthy deploy or rollback, `deploy.sh` removes
  every app image except the current and previous tags (each tag is ~2.3 GB;
  unpruned, 13 deploys filled the 30 GB disk on 2026-10-05). If a pull ever
  fails with `no space left on device`: `df -h /`, then `docker rmi` the old
  `spectr-*` tags by hand, keeping the two in `.deploy-state`.
- Prompt rollback needs NO deploy: flip the `prompt_versions` flag row.

### Destructive-migration rule (architecture L189)

A migration that DROPS or rewrites data requires: (1) a runbook entry
below describing the change, (2) a confirmed fresh backup (10.2's
`backup.sh`) BEFORE merging to master. No exceptions — boot-time
migration means merge == deploy == applied.

### Prod R2 checklist (the 3.x deferrals)

- [ ] Bucket CORS: `PUT/GET/HEAD` from `https://<domain>`, `ExposeHeaders:
      ETag` (mirror of the minio-init dev rule — multipart Complete needs it).
- [ ] TWO scoped API tokens (AR21): BFF token (`R2_BFF_*`) and a separate
      worker token (`R2_WORKER_*`) — never share.
- [ ] Lifecycle: NO blanket prefix expiry (paid content is age-unbounded —
      3.4's lesson). Optional tag-based rule: expire objects tagged
      `spectr-purge-residue` after 30 d once the sweep starts tagging
      failed deletes (future).
- [ ] `backups/` prefix: 30-day expiry (10.2 wires the nightly pg_dump).

### Structure detection switch (2026-12-02)

Song-structure mapping (Phase 7's arrangement grade) runs `allin1` in a Docker
container, started by the worker as a second background job. It is controlled
by one worker env var:

| `STRUCTURE_DETECTION_ENABLED` | What happens |
|---|---|
| unset / `0` (default, **prod**) | Phase 7 is written as `unavailable` in the first result. No `detect_structure_job` is enqueued and no second `analysis_jobs` row is created. The page says "Structure mapping isn't available on this server". |
| `1` (dev laptop) | The background job runs. It ends as `scored`, or as `failed` with `arrangement_error_code` = `out_of_memory` / `timeout` / `too_long` / `error`. |

Prod is off because the worker containers cannot start Docker containers, so
before this switch every upload created a structure job that then failed
(8 of the 14 `failed` rows in `analysis_jobs` on 2026-12-02). Do not turn it on
in prod until the worker has a detector it can run; when it does, set
`STRUCTURE_DETECTION_ENABLED=1` in `/opt/spectr/.env` and redeploy.

Related knobs (all optional): `ALLIN1_CPUS` (default half the cores),
`ALLIN1_MAX_SECONDS` (longer tracks settle as `too_long` without starting the
container), `ALLIN1_CACHE_VOLUME` (model-weight cache, default
`spectr-allin1-cache`), `ALLIN1_MEMORY_LIMIT` (below).

**Measured on the dev laptop, 2026-12-02** (12 cores, Docker VM 15.6 GiB,
`ALLIN1_MEMORY_LIMIT=8g`, `--cpus 6`, a 614 s MP3):

| | |
|---|---|
| Container memory, sampled every ~8 s | 1.1–2.9 GiB (peak 2.92 GiB) — far below the cap |
| CPU | 1–5.5 cores |
| Wall time | 16 min 16 s, **did not finish** |
| Outcome | the Docker engine itself stopped (Postgres and Redis exited 255 with it; the container reported exit 125). Not an out-of-memory kill. Full test suites were running on the host at the same time, so the cause is not isolated. |

Reading: on CPU a 10-minute track needs well over 16 minutes and is not safe
to run next to the rest of the stack; memory was not the limit this time (the
earlier 4 GiB OOM kill of the same track was — its peak is evidently bursty).
Until someone repeats this on an idle machine, keep the switch off, and if you
turn it on for a test set `ALLIN1_MAX_SECONDS=300` so long tracks settle as
`too_long` instead. If the engine dies mid-run the structure job row is left
`processing` and Phase 7 `pending` (the worker cannot reach the DB to settle
them); `scripts/start-spectr.ps1` recovers stale jobs after 30 minutes.

`final_json.phases[7].data.arrangement_error` now only ever holds one of four
fixed sentences. Rows written before 2026-12-02 may still hold raw exception
text; the frontend never renders that field (copy comes from
`arrangement_error_code`).

Two things that look like bugs and are not:
- Structure and per-phase re-run jobs are "vehicle" rows in `analysis_jobs`
  (no tier, no `analyses` row). `GET /api/jobs` and the Reports page hide them.
- A failed AI specialist can be re-run with
  `POST /api/reports/{jobId}/verdicts/run/{slug}?retry=true`. Only a FAILED
  specialist is replaced; any credit charged for the failed run is refunded
  first, then the run is charged as normal.

### Sizing the structure-detection memory cap (G4 fix1)

`ALLIN1_MEMORY_LIMIT` (optional, `.env`) caps the `allin1` structure-detection
container's `--memory`/`--memory-swap` (equal, so it OOM-kills instead of
paging the VM to death — an uncapped container took a 15.6 GiB dev VM down
three times on a single 9-minute track). Only `worker-free` needs it
(`infra/compose.prod.yml`) — it's the only prod service whose `WORKER_QUEUES`
includes `analysis-paid`/`analysis-free`, i.e. the only one that can ever run
`analyze_audio_job` and therefore launch the container. Compose defaults it to
`1g` if unset.

Sizing rule of thumb: ≤ 40% of host RAM, and never more than host RAM minus
4 GB headroom for everything else on the box — on the documented prod VM
(`Standard_D2als_v7`, 2 vCPU / 4 GB RAM, 2 GB swap;
`docs/azure-deploy-remaining-work.md`) the "minus 4 GB" rule computes to zero
(it assumes a host bigger than 4 GB), so the 40% ceiling (~1.6 GB) governs;
`1g` was chosen because the idle stack plus one ordinary analysis already use
roughly 3 GB of the 4 GB total (`PRPs/archive/2026-09-30_azure-deploy-spectr.md`), leaving little
room for anything else. As of this writing the prod worker image has no
`docker` CLI installed and this compose mounts no `docker.sock`
(`components/worker/Dockerfile`), so the container cannot actually launch in
prod at all — structure detection already reports "not assessed" there
independent of this cap. The env var is set anyway, defensively, for if/when
prod gains Docker access. `""` / `"0"` return to the pre-cap "no limit" state
(warns on every container launch — see `docs/STARTUP.md` #2d).

## Observability (story 10.3 / AR32 / NFR30)

- **.env additions with 10.3** (all have safe defaults — nothing
  deploy-blocks): `SENTRY_DSN_BFF`, `SENTRY_DSN_WORKER`,
  `GRAFANA_ADMIN_PASSWORD` (defaults to `changeme` — tunnel-only, but SET
  IT), `GRAFANA_PG_PASSWORD`.
- **Grafana read-only DB role — run BEFORE first up** (or the 5 Postgres
  panels error until you do; they self-heal after, no restart needed):
  see the SQL block below.
- **Sentry** (all optional, DSN-gated): create 3 projects → set
  `SENTRY_DSN_BFF`, `SENTRY_DSN_WORKER` in `.env`; `VITE_SENTRY_DSN` as a
  CI repo secret (baked into the web bundle at build). Correlation tags:
  the ANALYZE lane correlates by **job id**, the verdict/triage/rerun
  lanes by **analysis id** — every event carries BOTH where known
  (`correlation_id` + the `job_id`/`analysis_id` stitch tag; coach adds
  `analysis_id` to its conversation-id correlation), so search either id
  to assemble the full upload → job → actors → LLM → render trace.
  `llm_calls.correlation_id` stores the analysis id on verdict lanes.
- **Prometheus** (internal-only): scrapes BFF `:5000/metrics`
  (prometheus-net HTTP metrics + `spectr_queue_depth{queue}` — LIST + .DQ
  delay queue, all four lanes; `spectr_queue_depth_scrape_errors_total`
  rising = the gauge is stale) and both workers `:9191` (dramatiq
  middleware + `spectr_job_duration_seconds`, `spectr_llm_cost_usd_total`,
  `spectr_verdict_validation_rejects_total`). 30 d retention.
  `PROMETHEUS_MULTIPROC_DIR` MUST stay in the worker compose env — set
  after import it's ignored and `:9191` serves an empty registry. Note:
  in dev the BFF listens on localhost:5000 with `/metrics` anonymous
  (prod: port unpublished, caddy never routes it — the catch-all serves
  the SPA shell for `/metrics`).
- **Grafana**: `127.0.0.1:3000` only — reach it with
  `ssh -L 3000:localhost:3000 <vps>`. Login admin / `GRAFANA_ADMIN_PASSWORD`.
  The `SPECTR / SPECTR Ops` dashboard is file-provisioned. Top section
  **Usage** (real visitors from `analytics_events` + product use): visitors
  today/7d/30d, uploads, sign-ups, last real visit, daily visitors & actions,
  funnel, sources, top pages, recent activity, analyses/coach/LLM cost per
  day. It excludes the internal accounts listed in the hidden `internal_ids`
  dashboard variable (showcase, Resend test, owner accounts — edit the JSON's
  `templating` block to change it) and any tab session that requested a
  `.xml`/`.php`/`.txt` path (JS-running crawlers probing sitemaps). Anonymous
  visits by the owner can't be told apart (no IP stored). Section
  **Operations**: queue depth, job p90, success rate, hourly outcomes, LLM
  spend vs budget, spend rate, helpful/wrong, validation rejects, MRR proxy,
  HTTP p95.
- **Grafana read-only DB role** — DONE on prod 2026-12-02 (before that the
  datasource failed auth and every Postgres panel was empty). Least
  privilege: only the tables the dashboard reads, and on `users` only
  non-PII columns. A new panel reading another table needs its own GRANT.
  Password lives in `/opt/spectr/.env` as `GRAFANA_PG_PASSWORD`; Grafana
  reads it at container start (`IMAGE_TAG=<current sha> docker compose -f
  compose.prod.yml up -d --no-deps grafana` after changing it).
  ```sql
  CREATE ROLE grafana LOGIN PASSWORD '<GRAFANA_PG_PASSWORD>' CONNECTION LIMIT 5;
  ALTER ROLE grafana SET default_transaction_read_only = on;
  GRANT CONNECT ON DATABASE spectr TO grafana;
  GRANT USAGE ON SCHEMA public TO grafana;
  GRANT SELECT ON analysis_jobs, analytics_events, coach_messages, conversations,
    feature_flags, llm_calls, subscriptions, verdict_user_state TO grafana;
  GRANT SELECT (id, is_guest, created_at) ON users TO grafana;
  ```
- **PostHog** (EU): project key = CI secret `VITE_POSTHOG_KEY`. Product
  events: `upload_completed` (attachment flags), `report_viewed`,
  `coach_message_sent`, `verdict_feedback`. Story 6.5 adds the acquisition-
  funnel events (all PII-free): `landing_viewed`, `analyze_started` +
  `analyze_completed` (`{job_id}` — TTFI pair), `report_claimed`
  (`{job_id, source?}` — device→user claim + inbound attribution),
  `pricing_viewed`, `checkout_started` (`{cadence}`), `resume_shown` /
  `resume_clicked` (`{status}` — 6.4 return-visitor). Device→user identity
  stitch is `AuthContext.identifyUser` on auth-resolve.
  F1 adds the sign-up and purchase edges: `signup_completed`
  (`{path: direct|guest, pending}` — fires on the "check your inbox" branch
  too), `email_verified` (`{session}`), `purchase_completed` (`{product}` —
  browser-side, once per checkout; the Stripe webhook stays the revenue
  record), and `checkout_started` now also fires for credit packs
  (`{product: 'credits'}`). The acquisition funnel to chart is
  `landing_viewed` → `guest_upload_started` → `report_viewed` →
  `signup_completed` → `email_verified` → `purchase_completed`.
- **First-party analytics** (F1b — the PRIMARY path; needs no key): every
  frontend `capture()` is also POSTed to `POST /api/events` and stored in
  `analytics_events` (event, per-tab `session_id`, `user_id` when signed in,
  path with ids collapsed, small props, first-touch attribution). No IP
  address, user agent or email is stored. The endpoint is anonymous,
  write-only, always 204, rate-limited to 120/min per IP, and drops any event
  name not in `EventEndpoints.KnownEvents` (kept in step with the frontend
  `EventName` union by a vitest parity test). `page_viewed` fires on every
  route change. PostHog stays optional: with `VITE_POSTHOG_KEY` unset (the
  current state) nothing is sent to a third party. Rows are deleted with the
  account; there is no time-based purge yet.
  Funnel by source, last 30 days (one row per visitor = `user_id` when known,
  else the tab session):
  ```sql
  WITH e AS (
    SELECT COALESCE(user_id::text, session_id) AS who, event,
           COALESCE(source, referrer, 'direct') AS src
    FROM analytics_events
    WHERE occurred_at >= now() - interval '30 days'
  )
  SELECT src,
         COUNT(DISTINCT who) FILTER (WHERE event = 'landing_viewed')       AS landed,
         COUNT(DISTINCT who) FILTER (WHERE event = 'guest_upload_started') AS uploaded,
         COUNT(DISTINCT who) FILTER (WHERE event = 'report_viewed')        AS saw_report,
         COUNT(DISTINCT who) FILTER (WHERE event = 'signup_completed')     AS signed_up,
         COUNT(DISTINCT who) FILTER (WHERE event = 'email_verified')       AS verified,
         COUNT(DISTINCT who) FILTER (WHERE event = 'purchase_completed')   AS purchased
  FROM e GROUP BY src ORDER BY landed DESC;
  ```
  A visitor is counted under their tab session until they upload (which
  mints the guest account), so `landed` and later steps are comparable as
  counts per step, not as one tracked person. Revenue truth stays the
  `users.signup_source` query below.
- **Attribution** (F1): the frontend captures the FIRST touch at boot
  (`utm_source/medium/campaign`, `?via=`, `?ref=`, referring host; 30-day
  first-touch-wins stash) and (a) registers it as PostHog super properties
  `spectr_source` / `spectr_medium` / `spectr_campaign` / `spectr_referrer`
  on every event, (b) sends it on register, guest mint and guest convert,
  where the BFF sanitizes it and writes `users.signup_source` /
  `signup_medium` / `signup_campaign` / `signup_referrer` (never
  overwritten). Tag every outbound link:
  `https://spectrmix.com/?utm_source=<channel>&utm_medium=<type>&utm_campaign=<name>`.
  Acquisition by source, last 30 days (guests that never converted are
  purged, so this counts accounts; divide channel spend by `payers` for
  cost per paying customer):
  ```sql
  SELECT COALESCE(u.signup_source, u.signup_referrer, 'direct') AS source,
         COUNT(*)                                               AS signups,
         COUNT(u.email_verified_at)                             AS verified,
         COUNT(*) FILTER (WHERE s.user_id IS NOT NULL
                             OR p.user_id IS NOT NULL)          AS payers
  FROM users u
  LEFT JOIN (SELECT DISTINCT user_id FROM subscriptions) s ON s.user_id = u.id
  LEFT JOIN (SELECT DISTINCT user_id FROM credit_ledger
             WHERE reason = 'purchase') p ON p.user_id = u.id
  WHERE NOT u.is_guest AND u.created_at >= now() - interval '30 days'
  GROUP BY 1 ORDER BY signups DESC;
  ```
- **KPI table → source mapping** (PRD Measurable Outcomes):

| KPI row | Source |
|---|---|
| Time-to-first-insight | `analysis_jobs` timestamps (+ `report_viewed`) |
| Free→paid conversion | Stripe + PostHog signup cohorts (Epic 6 funnel) |
| Same-track re-analysis | SQL: `song_versions` per user |
| Paid churn | Stripe dashboard |
| Verdict helpful/wrong | `verdict_user_state.feedback` (Grafana panel 7) |
| Coach follow-up rate | `coach_message_sent` + `coach_messages` rows |
| .als attach rate | `upload_completed.als_attached` |
| LLM cost / analysis | `llm_calls` (Grafana panel 5) |
| Acquisition by source | `users.signup_source` SQL above + PostHog `spectr_source` (F1) |
| Failed-payment recovery | `subscriptions.next_payment_attempt` + Stripe |

## Admin surface (story 10.5 / FR46 / NFR7)

Elevated auth = `X-Admin-Key` header (env `ADMIN_API_KEY`, generate with
`openssl rand -base64 48`; ≥32 chars boot-enforced outside Development).
UNSET = every `/api/admin/*` route 404s (surface invisible). Rotation:
edit `.env` → `./deploy.sh redeploy`. curl console (no UI in v1):

```bash
# Keep the key OUT of argv/history: put it in a file once.
printf 'header = "X-Admin-Key: %s"\n' "$ADMIN_API_KEY" > ~/.spectr-admin; chmod 600 ~/.spectr-admin
A() { curl -sK ~/.spectr-admin "$@"; }
# Billing trail (id or email) — the refund-decision evidence
A https://<domain>/api/admin/users/user@example.com/billing | jq
# Refund: credits back and/or a FULL Stripe payment-intent refund
# (ownership-checked against the user's Stripe customer; idempotent per intent)
A -X POST https://<domain>/api/admin/refunds -H 'Content-Type: application/json' \
  -d '{"userId":"<uuid>","credits":2,"paymentIntentId":"pi_...","reason":"double charge #1234"}'
# Ban / unban
A -X POST https://<domain>/api/admin/users/<uuid>/ban -H 'Content-Type: application/json' -d '{"reason":"scripted abuse"}'
# Feature flag (BFF cache evicted instantly; worker TTL <=60s; llm_budget_* must be numeric)
A -X PUT https://<domain>/api/admin/flags/llm_budget_global_usd -H 'Content-Type: application/json' -d '{"value":"250","reason":"raise ceiling"}'
# Prompt rollback without redeploy (worker pin TTL <=60s; null = live version)
A -X PUT https://<domain>/api/admin/prompts/low_end -H 'Content-Type: application/json' -d '{"pinnedVersion":"1.2.0","reason":"v1.3 regression"}'
# The evidence trail
A "https://<domain>/api/admin/audit?target=<uuid>" | jq
```

- Every mutation REQUIRES a reason (≤300 chars) and writes an `audit_log`
  row (actor `00000000-…` = the operator sentinel) in the same transaction.
- **Bans**: live sessions die ≤60 s for current tokens (≤15 min worst case
  for pre-4.6 tokens without the tver claim, until they age out); login +
  refresh return 403 `account_banned`.
- **Refund 5xx**: retry the IDENTICAL call — the Stripe leg is idempotent
  per intent (≈24 h key lifetime); the CREDITS leg is NOT — check the
  trail endpoint before retrying a credits refund. Stripe refunds are
  full-amount only in v1. Credits are capped at 1000/call (the ledger is
  append-only; correct a mistake with a compensating entry, never a purge).
- **One human per key era**: the audit actor is a shared sentinel — if a
  second person ever gets the key, rotate to per-person keys first or the
  trail can't attribute actions.
- `audit_log` and `credit_ledger` are TRIGGER-enforced append-only
  (UPDATE, DELETE, and TRUNCATE all raise). Deliberate escape hatch for a
  court-ordered purge: `SET spectr.allow_purge = '1'` in the session
  first (greppable act). NEVER set `No Reset On Close=true` on the Npgsql
  connection string — the pool's session reset is what confines the hatch.
- `webhook_events` carries no user_id (payload hashes only) — the trail
  endpoint returns the user's Stripe ids + recent events for correlation.
- Exposure posture: the surface rides the public edge, protected by the
  key alone (404-invisible unconfigured, ≥32-char boot gate,
  constant-time compare). For defense-in-depth add a Caddy IP allowlist:
  `@adminOutside { path /api/admin/* not remote_ip <your-ip>/32 }` +
  `handle @adminOutside { respond 403 }` — deliberately NOT shipped by
  default (a moving operator IP would lock you out mid-incident).

## Measurement conformance (story 10.7)

LUFS/dBTP are proven against synthesized EBU Tech 3341 vectors on every
CI run (`components/analysis/tests/conformance/`) — a regression fails
the build and blocks deploy. Conformance statement + documented limits:
`components/analysis/README.md` § Measurement conformance. Never market
a number (LRA, momentary) as authoritative without adding its vectors
there first.

## Abuse response (story 10.6 / FR47 / J6)

The layers (all fail-open — abuse controls must never take down signup):

| Layer | Mechanism | Knob (feature flag) |
|---|---|---|
| Registration burst | 5/min/IP register arm (4.3) | fixed |
| Disposable-domain registration | second, tighter per-IP arm | `disposable_register_per_hour_ip` (2) |
| Disposable free account | reduced analysis cap at dispatch | `disposable_free_analyses` (1) |
| Cross-account scripting | per-IP dispatch ceiling, free tier only | `dispatch_per_ip_hourly` (10) |
| Per-account cap | `free_analyses_per_month` (3) | existing |
| Second-analysis verify gate | 403 until email verified (4.3) | fixed |
| Operator ban | 10.5 admin surface (sessions die ≤60 s) | — |

**Known gaps** (open, tracked): per-phase re-run (`POST /reports/{id}/phases/{n}/rerun`)
and reference analysis enqueue worker compute WITHOUT these arms — a free
user with one completed analysis can loop re-runs (10.7/10.8 follow-up).
Domain matching is EXACT: `x@sub.mailinator.com` evades `mailinator.com` —
when adding an incident domain, add the subdomains you see in the logs too.

**Mid-incident play** (all via the 10.5 admin flags API, audited, no deploy):
1. New disposable domain? Append it:
   `PUT /api/admin/flags/disposable_extra_domains {"value":"newdomain.tld,mail.newdomain.tld","reason":"J6 incident"}`
   (comma-separated, exact match; effective ≤60 s).
2. Tighten the ceilings: `dispatch_per_ip_hourly` → 3;
   `disposable_register_per_hour_ip` → 1. (Numeric floors: the readers
   treat 0/garbage as unset — the ZERO mechanism is the ban, step 3.)
3. Ban the accounts (see Admin surface above) — sessions die ≤60 s.
4. Watch containment on the Grafana queue-depth + failure panels.
IPv6 note: the dispatch arm buckets v6 to /64 — one household = one budget.

Paid tiers are exempt from the per-IP dispatch ceiling (they pay per unit;
a paying "abuser" is a customer). VPN/NAT users share the 10/h dispatch
budget — raise the flag if support tickets say a studio LAN is hitting it.

## Alerting & status (story 10.4 / FR49 / NFR16)

**Phone pushes**: install the ntfy app, subscribe to a PRIVATE topic
(`ntfy.sh/<long-random-string>` — the topic name IS the secret), set
`NTFY_URL=https://ntfy.sh/<topic>` in `.env`. Grafana's provisioned
contact point + the backup/restore scripts all push there.

**The six FR49 conditions**:

| Condition | Mechanism |
|---|---|
| Job failure spike (>3 failed / 15 m) | Grafana rule `spectr-failure-spike` (prom) |
| LLM budget ≥80% (global, month) | Grafana rule `spectr-llm-budget-80` (SQL vs `feature_flags.llm_budget_global_usd`; a missing/NULL flag keeps it silent — set the flag row, env-fallback ceilings aren't DB-visible) |
| Billing/email webhook failures | Grafana rule `spectr-webhook-failures` (stuck >15 m or errored, 30 m window) |
| Verdict wrong-rate >10% (7 d, n≥10) | Grafana rule `spectr-wrong-rate` |
| Disk >80% | Grafana rule `spectr-disk-80` via node_exporter (noData = ALERTING — exporter down is an incident). `--path.rootfs=/host` strips the prefix, so the host root is `mountpoint="/"` — first-boot sanity: `node_filesystem_avail_bytes{mountpoint="/"}` must return a sample or this rule pages permanently |
| Backup missed | healthchecks.io dead-man check — `backup.sh` pings `HEALTHCHECKS_BACKUP_URL` on success; a missing ping alerts EXTERNALLY (a dead cron can't report itself) |

**healthchecks.io setup** (independent of the VPS by construction):
1. Check "spectr-backup": period 24 h, grace 3 h → copy the ping URL into
   `.env` as `HEALTHCHECKS_BACKUP_URL`.
2. Uptime probe on `https://<domain>/healthz` (healthchecks.io supports
   scheduled HTTP checks via cronless monitors; UptimeRobot free tier is
   the fallback) → alert on non-200 / body ≠ `{"status":"ok"}`.
3. Point both integrations at the same ntfy topic (healthchecks.io has a
   native ntfy integration) — one buzz channel.

**Status page (NFR16)**: template at `infra/status/index.html`. Publish it
OUTSIDE the VPS: create public repo `spectr-status`, copy the file as
`index.html`, enable GitHub Pages (main branch, root). Incident procedure:
edit the status card + incident log, commit — from any device. Never serve
the status page from the VPS.

**Tuning**: rules live in `infra/grafana/provisioning/alerting/rules.yml`
(re-provisioned on every deploy — edit in the repo, not the UI; UI edits
to provisioned rules don't persist). CAUTION: deploys `scp -r` OVER the
VPS copy — a deleted/renamed rule file lingers there and Grafana keeps
provisioning it (renamed uid = zombie duplicate). When removing a rule,
also delete the stale file on the VPS (or add a `deleteRules:` entry).

**execErrState = Error everywhere**: a broken datasource (wrong grafana
DB password, revoked grant) pushes a DatasourceError notification —
alerting failing must itself alert, with an honest label.

## Backups & restore proof (story 10.2 / AR31 / NFR15)

Nightly `pg_dump` → R2 `backups/` (30 d retention, script-side prune +
bucket lifecycle belt-and-braces). Weekly restore test into a THROWAWAY
postgres:16 container with schema/data assertions + a staleness gate
(newest dump older than 30 h = the nightly silently died = failure).
Failures exit non-zero and push to `NTFY_URL` when configured (10.4
formalizes alerting).

### Setup (VPS)

1. Create a THIRD R2 token `R2_BACKUP_*` scoped to `backups/` ONLY —
   dumps contain the entire database; the BFF/worker tokens must never
   read them. Add to `/opt/spectr/.env` (+ optional `NTFY_URL`).
2. Cron (as the deploy user):
   ```
   15 03 * * *  cd /opt/spectr && ./backup.sh >> backup.log 2>&1
   30 04 * * 0  cd /opt/spectr && ./restore-test.sh >> restore-test.log 2>&1
   ```
3. R2 lifecycle rule: `backups/` prefix, expire after 30 d (the script
   prunes too — either alone suffices, together they're safe).
4. Knobs (optional, in `.env`): `RETENTION_DAYS` (default 30),
   `AGE_HOURS_MAX` (staleness gate, default 30). Add logrotate for
   `backup.log`/`restore-test.log` or truncate quarterly — cron `>>` grows
   unbounded.

### Restore drill (the launch gate, NFR15)

Procedure (identical to what `restore-test.sh` automates — run manually
once pre-launch and log it below):

1. `./restore-test.sh` on the VPS — fetches newest dump, restores into a
   scratch container, asserts `__EFMigrationsHistory` ≥ 1, tables ≥ 20,
   `users` queryable.
2. For a REAL disaster restore (all commands from `/opt/spectr`):
   ```
   docker compose -f compose.prod.yml --env-file .env down
   docker volume rm spectr_postgres_data     # verify name: docker volume ls
   IMAGE_TAG=$(sed -n 's/^CURRENT_TAG=//p' .deploy-state) \
     docker compose -f compose.prod.yml --env-file .env up -d postgres
   gunzip -c dump.sql.gz | docker compose -f compose.prod.yml --env-file .env \
     exec -T postgres psql -U spectr -d spectr -v ON_ERROR_STOP=1
   ./restore-test.sh --dump dump.sql.gz      # prove it before serving traffic
   ./deploy.sh redeploy                      # bring the full stack back
   ```
   Dumps are `--clean --if-exists` — idempotent replay.
3. Log the drill:

| Date | Dump | Result | Notes |
|------|------|--------|-------|
| 2026-07-03 | spectr-20260703-222012.sql.gz (dev-stack drill) | PASS — 40 migrations, 42 tables, users queryable | Full cycle: backup.sh → minio → restore-test.sh scratch container. VPS drill pending first deploy (10.8 gate). |

## Email deliverability (story 4.2 / NFR25)

The email pathway: producer → `IEmailSender` (BFF: template render +
suppression check) → `send_email` dramatiq actor (`maintenance` queue,
3 retries) → Resend HTTP API. Without `RESEND_API_KEY` the actor logs
instead of sending (dev default).

### Resend account setup

1. Create the Resend account; generate an API key (`re_...`).
   - Worker env: `RESEND_API_KEY=re_...`
   - BFF env: `Resend__ApiKey=re_...` (gating/visibility only — the BFF never
     calls Resend directly).
2. Add the sending domain in Resend (Domains → Add). Until DNS verifies,
   keep the default `Resend__FromAddress` (`onboarding@resend.dev` sandbox —
   sends only to the account owner's address).

### DNS checklist (SPF / DKIM / DMARC — complete BEFORE launch)

Resend shows the exact records under Domains → your domain. Verify each:

- [ ] **SPF**: TXT on the Resend-provided `send` subdomain, value
      `v=spf1 include:amazonses.com ~all` (Resend rides SES). Verify:
      `nslookup -type=TXT send.<domain>`
- [ ] **DKIM**: the `resend._domainkey.<domain>` TXT record (p=... public key).
      Verify: `nslookup -type=TXT resend._domainkey.<domain>`
- [ ] **DMARC**: TXT at `_dmarc.<domain>`, start with
      `v=DMARC1; p=none; rua=mailto:<ops-address>` and tighten to
      `p=quarantine` after 2 clean weeks of reports.
- [ ] Resend dashboard shows the domain **Verified** (it checks SPF+DKIM).
- [ ] Send a test through the pipeline (`send_email` actor with a real key)
      to a Gmail address; confirm `PASS` for SPF, DKIM, and DMARC in the
      "show original" headers.
- [ ] Update `Resend__FromAddress` to the real domain sender
      (e.g. `SPECTR <noreply@spectr.app>`) in prod env only.

### Bounce/complaint webhook

1. Resend dashboard → Webhooks → Add endpoint:
   `https://<prod-host>/api/email/webhook`, events `email.bounced`,
   `email.complained`.
2. Copy the signing secret (`whsec_...`) → BFF env `Resend__WebhookSecret`.
   Unconfigured secret → the endpoint answers 503 and Resend retries.
3. Suppressions land in the `email_suppressions` table; `QueueEmailSender`
   skips suppressed addresses at enqueue time. Rows are never auto-deleted —
   remove manually only with the user's explicit re-consent.

### Prod boot gate

Set `SPECTR_REQUIRE_EMAIL=1` on BOTH services in prod:
- BFF: boot fails unless `Resend__ApiKey` AND `Resend__WebhookSecret` are set.
- Worker: dramatiq startup fails unless `RESEND_API_KEY` is set — the worker
  is the component that actually sends; without this gate a configured-BFF /
  unconfigured-worker deploy silently stubs every email.

### Operational notes

- **Dead letters**: after `max_retries=3` transient failures, dramatiq moves
  the message to the `dramatiq:maintenance.XQ` dead-letter queue (7-day TTL).
  A lost dunning/retention email is recoverable from there — check XQ depth
  when Resend has an outage. (Monitoring hook: 10.2.)
- **Latency**: `send_email` shares the maintenance lane with `sweep_retention`
  on a 1-process worker — an email enqueued mid-sweep waits. Fine for today's
  producers (retention warnings); REVISIT before 4.3 puts time-sensitive
  reset links ("expires in N minutes") on this lane.
- **Queue payload visibility**: enqueued messages carry recipient + rendered
  HTML in Redis until consumed, and dramatiq failure logs include actor args.
  Today's producers embed no secrets; 4.3 (verification/reset links) must
  either accept short-token-expiry exposure or move to an outbox-reference
  pattern. Decision recorded in story 4.2 review.
- **Suppressed = unreachable**: a suppressed address silently receives
  NOTHING — including password resets. Support diagnosis: check
  `email_suppressions` for the user's address; removal only with the user's
  explicit re-consent (complaints especially).

## GDPR: export, deletion, and the retention policy (story 4.6)

- **Export**: `GET /api/me/export` — synchronous JSON (account, songs,
  versions, reports, verdicts, conversations) + media manifest with 15-min
  presigned links. Rate-limited 2/hour per user.
- **Deletion**: `POST /api/me/delete` (password re-auth; typed confirmation
  in the UI). Synchronous: audit row (`audit_log`, action=account_delete),
  token-version bump, refresh/auth-token revocation, user-row delete (fires
  the social FK cascades). Asynchronous: the `delete_account_data` actor
  (maintenance queue) removes the content subtree + storage objects —
  idempotent, safe to replay by re-enqueuing with the user id.
- **Active subscription**: deletion cancels the Stripe subscription
  IMMEDIATELY (no refund for the remaining period) and only after the user
  explicitly confirms (409 → confirmCancel round-trip).
- **RETENTION POLICY (the "detached per policy" definition)**: Stripe-side
  customer/invoice records are RETAINED (Tax/NFR23 — financial records,
  legitimate interest). Local billing tables — `subscriptions`,
  `credit_ledger`, `usage_events`, `webhook_events`, `llm_calls` — are
  RETAINED keyed by the orphaned user id, which is pseudonymous once the
  user row is gone (no PII in those tables). `audit_log` rows are permanent.
  Everything content-shaped (audio, stems, .als, reports, verdicts, chats,
  reference library, social rows) deletes.
- **Token-versioning**: `users.token_version` + the `tver` JWT claim.
  Password reset and account deletion bump it; OnTokenValidated rejects
  stale tokens within a 60 s cache window (instant same-process). A support
  "kill all sessions for user X" = bump the column manually.

## Secret rotation (story 10.1 expansion)

All prod secrets live in `/opt/spectr/.env` (chmod 600). Rotation =
edit `.env` → `./deploy.sh redeploy` (re-applies the CURRENT image tag —
`IMAGE_TAG` is deploy-state-managed, never in `.env`, so a bare
`docker compose up -d` would refuse on the `:?` substitution).

- `JWT_KEY` (`Jwt__Key`): invalidates all access tokens (≤15 min blast
  radius); refresh tokens are DB-hashed and unaffected. For a
  kill-all-sessions instead, bump `users.token_version` (4.6).
- `ANON_SIGNING_KEY`: rotation orphans anon device + reviewer cookies —
  anon analyses in their 72 h window become unclaimable. Rotate only on
  suspected compromise.
- `STRIPE_SECRET_KEY` / `STRIPE_WEBHOOK_SECRET`: create the new key in the
  dashboard first, swap, then revoke the old (webhook secret: roll the
  endpoint secret in Stripe → update env → restart — a mismatch window
  5xxes webhooks, which Stripe retries).
- `ANTHROPIC_API_KEY`: rotate freely; only the workers read it.
- `R2_BFF_*` / `R2_WORKER_*`: create replacement token, swap, revoke.
  Presigned URLs signed by the old token die at revocation (≤2 h upload /
  ≤15 min read windows).
- `RESEND_API_KEY` / `RESEND_WEBHOOK_SECRET`: rotate freely; update env and
  restart worker + BFF.
