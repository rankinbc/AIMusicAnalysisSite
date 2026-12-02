using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Caching.Memory;
using Spectr.Bff.Auth;
using Spectr.Bff.DTOs;
using Spectr.Bff.Services;
using Spectr.Data;
using Spectr.Data.Entities;
using System.Security.Claims;
using System.Text.Json;

namespace Spectr.Bff.Endpoints;

public static class VerdictEndpoints
{
    // Fix round 1 item 1 (CRITICAL): an analysis is "ready" once triage
    // EITHER produced a routing plan OR terminally degraded (budget
    // exhausted / LLM down) — a degraded analysis never gets a routing
    // plan, but it IS a terminal state, not "still working". Shared with
    // CoachBriefEndpoints so the two never drift: treating "no plan" alone
    // as "not ready" 409s the coach brief forever for exactly the analyses
    // the template-fallback brief exists to serve.
    internal static bool IsReadyForCoach(string? routingPlan, string? degradationNotice)
        => routingPlan is not null || degradationNotice is not null;

    public static IEndpointRouteBuilder MapVerdictEndpoints(this IEndpointRouteBuilder app)
    {
        var g = app.MapGroup("/reports/{jobId:guid}/verdicts").WithTags("verdicts").RequireAuthorization();
        g.MapGet("/", ListVerdicts);
        g.MapPost("/run/{specialist}", RunSpecialist).AllowGuest(); // Task D6 (spec D4)
        g.MapGet("/stream", StreamVerdicts);

        var per = app.MapGroup("/verdicts/{verdictId}").WithTags("verdicts").RequireAuthorization();
        per.MapPost("/dismiss", (string verdictId, ClaimsPrincipal user, AppDbContext db, CancellationToken ct) =>
            UpsertUserState(verdictId, user, db, ct, set: s => s.Dismissed = true)).AllowGuest();
        per.MapPost("/applied", (string verdictId, ClaimsPrincipal user, AppDbContext db, CancellationToken ct) =>
            UpsertUserState(verdictId, user, db, ct, set: s => s.Applied = true)).AllowGuest();
        per.MapPost("/feedback", SubmitFeedback).AllowGuest();

        return app;
    }

    // GET /api/reports/{jobId}/verdicts/
    private static async Task<IResult> ListVerdicts(
        Guid jobId,
        ClaimsPrincipal user,
        AppDbContext db,
        IJobQueue queue,
        IMemoryCache cache,
        CreditLedgerService credits,
        GuestLimits guestLimits,
        CancellationToken ct)
    {
        var userId = user.UserId();

        // Resolve analysis by job, enforcing ownership. We also need the
        // routing-plan JSONB so we can surface Triage suggestions in one
        // round-trip; project it alongside the id.
        var analysisRow = await db.Analyses.AsNoTracking()
            .Where(a => a.JobId == jobId && a.UserId == userId)
            .Select(a => new { a.Id, a.RoutingPlan, a.DegradationNotice })
            .FirstOrDefaultAsync(ct);
        if (analysisRow is null) return Results.NotFound();
        var analysisId = (Guid?)analysisRow.Id;

        // Lazy-fire Triage: if no plan persisted yet, enqueue `run_triage`
        // so the next ListVerdicts poll picks it up. Fire-and-forget — the
        // actor itself is idempotent (writes only when column IS NULL), so
        // concurrent polls double-enqueueing is harmless.
        //
        // Story 1.4: skip the lazy-fire if the analysis is already degraded —
        // the worker would just re-trip the same budget/breaker exception
        // and waste a queue dispatch. The worker actors are also idempotent
        // on degraded analyses (degraded.py helpers no-op when state is set).
        //
        // Wave-1 hardening (E5.3): throttle the lazy-fire per analysis (10 min,
        // per-instance IMemoryCache). The degradation notice stops the loop for
        // terminal worker failures; this guards the crash-BEFORE-write loop the
        // notice can't catch. Spend throttle, not correctness — the throttle is
        // only stamped after a successful enqueue so a queue blip still retries.
        if (!IsReadyForCoach(analysisRow.RoutingPlan, analysisRow.DegradationNotice)
            && !cache.TryGetValue($"triage:{analysisRow.Id}", out _))
        {
            try
            {
                await queue.EnqueueAsync(
                    DramatiqTasks.RunTriage,
                    new object[] { analysisRow.Id.ToString() },
                    // Fix round 1 item 1: guests ride the free lane.
                    GuestLimits.AiQueueFor(user), // interactive LLM lane (guests: ai-guest) — never behind batch DSP
                    ct);
                cache.Set($"triage:{analysisRow.Id}", true, TimeSpan.FromMinutes(10));
            }
            catch
            {
                // Don't block the response on queue health — verdicts still
                // render without the plan.
            }
        }

        // LEFT JOIN verdict_user_state on (verdict_id, current_user_id).
        var rows = await (
            from v in db.Verdicts.AsNoTracking()
            where v.AnalysisId == analysisId.Value
            join us in db.VerdictUserStates.AsNoTracking()
                on new { vid = v.Id, uid = userId }
                equals new { vid = us.VerdictId, uid = us.UserId } into gj
            from us in gj.DefaultIfEmpty()
            select new { Verdict = v, State = us }
        ).ToListAsync(ct);

        var verdictDtos = rows
            .OrderByDescending(r => r.Verdict.PriorityScore)
            .Select(r => ToDto(r.Verdict, r.State))
            .ToList();

        var slugsWithVerdict = rows.Select(r => r.Verdict.Specialist).ToHashSet(StringComparer.Ordinal);
        // A fail-marker verdict is recognizable by headline "Specialist failed"
        // (set by the Python actor on exception).
        var failedSlugs = rows
            .Where(r => r.Verdict.Headline == FailMarkerHeadline)
            .Select(r => r.Verdict.Specialist)
            .ToHashSet(StringComparer.Ordinal);

        // Credit economy — a specialist that ended as a fail-marker gets its
        // credits back (no-op when it was never charged; idempotent per slug).
        foreach (var failedSlug in failedSlugs)
        {
            await credits.RefundChargeAsync(userId,
                $"specialist:{analysisRow.Id}:{failedSlug}",
                $"reversal:specialist:{analysisRow.Id}:{failedSlug}", ct);
        }

        var statuses = SpecialistCatalog.Slugs
            .Select(slug => new SpecialistStatus(
                slug,
                failedSlugs.Contains(slug) ? "failed"
                    : slugsWithVerdict.Contains(slug) ? "cached"
                    : "idle"))
            .ToList();

        var plan = ParseRoutingPlan(analysisRow.RoutingPlan);
        var degradation = ParseDegradationNotice(analysisRow.DegradationNotice);

        // Routed specialists with no verdict yet: are any still in flight?
        var unsettledRouted = (plan?.SpecialistsToRun ?? [])
            .Select(e => e.Name)
            .Where(slug => !slugsWithVerdict.Contains(slug))
            .Distinct(StringComparer.Ordinal)
            .ToList();
        var inFlight = unsettledRouted.Count == 0
            ? null
            : await guestLimits.SpecialistRunsInFlightAsync(analysisRow.Id, unsettledRouted, ct);

        return Results.Ok(new VerdictsListResponse(
            verdictDtos, statuses, plan, degradation,
            inFlight is { Count: > 0 } ? inFlight : null));
    }

    // The Python actor writes `routing_plan` and `degradation_notice` as
    // snake_case JSONB. EF gives us the raw string; deserialize into our
    // PascalCase records with a property-naming policy.
    private static readonly JsonSerializerOptions RoutingPlanJsonOpts = new()
    {
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower,
    };

    private static RoutingPlanDto? ParseRoutingPlan(string? raw)
    {
        if (string.IsNullOrEmpty(raw)) return null;
        try
        {
            return JsonSerializer.Deserialize<RoutingPlanDto>(raw, RoutingPlanJsonOpts);
        }
        catch (JsonException)
        {
            // Corrupt JSONB — treat as "no plan yet" rather than 500'ing
            // the whole endpoint.
            return null;
        }
    }

    private static DegradationNoticeDto? ParseDegradationNotice(string? raw)
    {
        if (string.IsNullOrEmpty(raw)) return null;
        try
        {
            return JsonSerializer.Deserialize<DegradationNoticeDto>(raw, RoutingPlanJsonOpts);
        }
        catch (JsonException)
        {
            // Corrupt JSONB — better to show a healthy report than 500.
            return null;
        }
    }

    // POST /api/reports/{jobId}/verdicts/run/{specialist}
    // Headline of the worker's fail-marker verdict (verdict_actor._persist_fail_marker).
    internal const string FailMarkerHeadline = "Specialist failed";

    private static async Task<IResult> RunSpecialist(
        Guid jobId,
        string specialist,
        ClaimsPrincipal user,
        AppDbContext db,
        IJobQueue queue,
        GuestLimits guestLimits,
        EntitlementService ents,
        CreditLedgerService credits,
        CancellationToken ct,
        [FromQuery(Name = "retry")] bool retry = false)
    {
        if (!SpecialistCatalog.SlugSet.Contains(specialist))
            return Results.BadRequest(new { error = "Unknown specialist slug." });

        var userId = user.UserId();

        var analysis = await db.Analyses.AsNoTracking()
            .Where(a => a.JobId == jobId && a.UserId == userId)
            .Select(a => new { a.Id, a.RoutingPlan })
            .FirstOrDefaultAsync(ct);
        if (analysis is null) return Results.NotFound();

        var existing = await db.Verdicts.AsNoTracking()
            .Where(v => v.AnalysisId == analysis.Id && v.Specialist == specialist)
            .Select(v => new { v.Id, v.Headline })
            .ToListAsync(ct);
        if (existing.Count > 0)
        {
            // `?retry=true` re-runs a specialist that FAILED (its rows include
            // the worker's fail-marker). It is explicit on purpose: the
            // frontend's auto-run must never re-dispatch a failed specialist on
            // every page load. A specialist that produced real verdicts is
            // never re-run.
            var failed = existing.Any(v => v.Headline == FailMarkerHeadline);
            if (!(retry && failed))
                return Results.Conflict(new
                {
                    error = failed
                        ? "This specialist didn't finish. Retry it to run it again."
                        : "Specialist already has a verdict for this analysis.",
                    status = failed ? "failed" : "exists",
                });

            // The failed attempt's charge (if any) is refunded before its
            // marker goes — the list endpoint refunds lazily off the marker,
            // so deleting it first could strand the charge. Idempotent.
            await credits.RefundChargeAsync(userId,
                $"specialist:{analysis.Id}:{specialist}",
                $"reversal:specialist:{analysis.Id}:{specialist}", ct);

            // Clear the failed attempt entirely (marker + any partial rows it
            // wrote before failing) so the worker's "verdict exists" guard
            // lets the new run through and nothing is duplicated.
            var ids = existing.Select(v => v.Id).ToList();
            await db.VerdictUserStates.Where(s => ids.Contains(s.VerdictId)).ExecuteDeleteAsync(ct);
            await db.Verdicts.Where(v => ids.Contains(v.Id)).ExecuteDeleteAsync(ct);
            await guestLimits.ClearFinishedSpecialistRunAsync(analysis.Id, specialist);
        }

        // Credit economy — the analysis price already covers the specialists
        // triage routed; any other specialist costs credits (Pro: included).
        var charged = false;
        if (!user.IsGuest())
        {
            var flags = await ents.GetFlagsAsync(ct);
            if (ents.CreditsEnabled(flags))
            {
                var ent = await ents.ForAsync(userId, ct);
                var routed = ParseRoutingPlan(analysis.RoutingPlan)?.SpecialistsToRun
                    .Any(e => string.Equals(e.Name, specialist, StringComparison.Ordinal)) ?? false;
                if (ent.Tier != "pro" && !routed)
                {
                    var price = (await ents.GetPricesAsync(ct)).Specialist;
                    try
                    {
                        charged = await credits.ChargeAsync(userId, price,
                            $"specialist:{analysis.Id}:{specialist}",
                            $"spend:specialist:{analysis.Id}:{specialist}", null, ct) is not null;
                        ents.InvalidateAsync(userId);
                    }
                    catch (InsufficientCreditsException ex)
                    {
                        return ErrorEnvelope.Build(402, "insufficient_credits",
                            "Not enough credits to run this specialist.",
                            new { required = ex.Required, balance = ex.CurrentBalance });
                    }
                }
            }
        }

        // Fix wave FW1 (C1) — per-(analysis, slug) in-flight dedupe for every
        // caller, then the guest's run cap. A run already in flight answers
        // the same 202 "queued" a fresh dispatch does, with nothing enqueued.
        var claim = await guestLimits.ClaimSpecialistRunAsync(user, analysis.Id, specialist, ct);
        if (claim.Error is not null) return claim.Error;

        if (claim.Enqueue)
        {
            try
            {
                await queue.EnqueueAsync(
                    DramatiqTasks.RunSpecialist,
                    new object[] { analysis.Id.ToString(), specialist, userId.ToString() },
                    // Fix round 1 item 1: guests ride the free lane.
                    GuestLimits.AiQueueFor(user), // interactive LLM lane (guests: ai-guest) — never behind batch DSP
                    ct);
            }
            catch
            {
                // Never enqueued — free the marker so a retry can dispatch.
                await guestLimits.ReleaseSpecialistRunAsync(analysis.Id, specialist, claim.InflightToken);
                if (charged)
                    await credits.RefundChargeAsync(userId, $"specialist:{analysis.Id}:{specialist}",
                        $"reversal:specialist:{analysis.Id}:{specialist}", ct);
                throw;
            }
        }

        return Results.Accepted(value: new RunSpecialistResponse("queued"));
    }

    // POST /api/verdicts/{verdictId}/feedback
    private static async Task<IResult> SubmitFeedback(
        string verdictId,
        FeedbackRequest req,
        ClaimsPrincipal user,
        AppDbContext db,
        CancellationToken ct)
    {
        if (req.Feedback is not ("helpful" or "wrong" or "unclear"))
            return Results.BadRequest(new { error = "feedback must be one of: helpful, wrong, unclear" });
        return await UpsertUserState(verdictId, user, db, ct, set: s => s.Feedback = req.Feedback);
    }

    // ── Upsert helper for the three state-mutation endpoints. ────────────────
    private static async Task<IResult> UpsertUserState(
        string verdictId,
        ClaimsPrincipal user,
        AppDbContext db,
        CancellationToken ct,
        Action<VerdictUserState> set)
    {
        var userId = user.UserId();

        // Enforce ownership: the verdict's analysis must belong to this user.
        var owned = await (
            from v in db.Verdicts.AsNoTracking()
            join a in db.Analyses.AsNoTracking() on v.AnalysisId equals a.Id
            where v.Id == verdictId && a.UserId == userId
            select v.Id
        ).AnyAsync(ct);
        if (!owned) return Results.NotFound();

        var row = await db.VerdictUserStates
            .FirstOrDefaultAsync(s => s.VerdictId == verdictId && s.UserId == userId, ct);

        if (row is null)
        {
            row = new VerdictUserState
            {
                VerdictId = verdictId,
                UserId = userId,
            };
            db.VerdictUserStates.Add(row);
        }
        set(row);
        row.UpdatedAt = DateTimeOffset.UtcNow;
        await db.SaveChangesAsync(ct);
        return Results.NoContent();
    }

    // ── DTO mapper ───────────────────────────────────────────────────────────
    private static VerdictDto ToDto(Verdict v, VerdictUserState? state)
    {
        var us = new VerdictUserStateDto(
            Dismissed: state?.Dismissed ?? false,
            Applied: state?.Applied ?? false,
            Feedback: state?.Feedback);

        return new VerdictDto(
            Id: v.Id,
            AnalysisId: v.AnalysisId,
            Specialist: v.Specialist,
            PromptVersion: v.PromptVersion,
            Model: v.Model,
            Severity: v.Severity,
            Category: v.Category,
            Confidence: v.Confidence,
            PriorityScore: v.PriorityScore,
            Impact: v.Impact,
            ChartType: v.ChartType,
            Headline: v.Headline,
            Summary: v.Summary,
            Body: v.Body,
            MetricLine: v.MetricLine,
            WhyItMatters: v.WhyItMatters,
            PresetName: v.PresetName,
            Evidence: ParseJsonOrEmpty(v.Evidence),
            Fix: TryParseJson(v.Fix),
            Sources: ParseJsonOrEmpty(v.Sources),
            ProblemId: v.ProblemId,
            Kind: v.Kind,
            Source: v.Source,
            DataTier: v.DataTier,
            Fixable: v.Fixable,
            Suspected: v.Suspected,
            Where: TryParseJson(v.Where),
            Refines: v.Refines,
            PriorityBase: v.PriorityBase,
            PriorityCategoryWeight: v.PriorityCategoryWeight,
            PriorityScopeMultiplier: v.PriorityScopeMultiplier,
            Scope: v.Scope,
            CreatedAt: v.CreatedAt,
            UserState: us);
    }

    private static JsonElement ParseJsonOrEmpty(string raw)
    {
        try
        {
            using var doc = JsonDocument.Parse(raw);
            return doc.RootElement.Clone();
        }
        catch (JsonException)
        {
            using var fallback = JsonDocument.Parse("[]");
            return fallback.RootElement.Clone();
        }
    }

    private static JsonElement? TryParseJson(string? raw)
    {
        if (string.IsNullOrEmpty(raw)) return null;
        try
        {
            using var doc = JsonDocument.Parse(raw);
            return doc.RootElement.Clone();
        }
        catch (JsonException)
        {
            return null;
        }
    }

    // GET /api/reports/{jobId}/verdicts/stream (SSE)
    //
    // Polls the verdicts table every 2s and emits one `event: verdict` per
    // new row plus `event: complete` once polling stops. Same temporary
    // poll-based shape as job-status streaming; swap for pubsub later.
    private static async Task StreamVerdicts(
        Guid jobId,
        ClaimsPrincipal user,
        AppDbContext db,
        HttpContext httpCtx,
        CancellationToken ct)
    {
        var userId = user.UserId();
        var analysisId = await db.Analyses.AsNoTracking()
            .Where(a => a.JobId == jobId && a.UserId == userId)
            .Select(a => (Guid?)a.Id)
            .FirstOrDefaultAsync(ct);
        if (analysisId is null)
        {
            httpCtx.Response.StatusCode = 404;
            return;
        }

        httpCtx.Response.Headers["Content-Type"] = "text/event-stream";
        httpCtx.Response.Headers["Cache-Control"] = "no-cache";
        httpCtx.Response.Headers["X-Accel-Buffering"] = "no";

        var seen = new HashSet<string>(StringComparer.Ordinal);
        // Stop after ~3 minutes of no new verdicts; specialists usually finish
        // inside 60s so this is a generous safety net rather than a target.
        var deadline = DateTime.UtcNow.AddMinutes(3);

        while (!ct.IsCancellationRequested && DateTime.UtcNow < deadline)
        {
            var newRows = await db.Verdicts.AsNoTracking()
                .Where(v => v.AnalysisId == analysisId.Value)
                .OrderBy(v => v.CreatedAt)
                .Select(v => new
                {
                    v.Id,
                    v.Specialist,
                    v.Severity,
                    v.Category,
                    v.Confidence,
                    v.PriorityScore,
                    v.Headline,
                    v.Summary,
                    v.MetricLine,
                    v.CreatedAt,
                })
                .ToListAsync(ct);

            foreach (var row in newRows)
            {
                if (!seen.Add(row.Id)) continue;
                var payload = System.Text.Encoding.UTF8.GetBytes(
                    $"event: verdict\ndata: {JsonSerializer.Serialize(row)}\n\n");
                await httpCtx.Response.Body.WriteAsync(payload, ct);
                await httpCtx.Response.Body.FlushAsync(ct);
                // Push deadline forward each time a new verdict arrives so the
                // stream stays alive as long as the pipeline is making progress.
                deadline = DateTime.UtcNow.AddMinutes(3);
            }

            try { await Task.Delay(2000, ct); }
            catch (TaskCanceledException) { break; }
        }

        var doneBytes = System.Text.Encoding.UTF8.GetBytes("event: complete\ndata: {}\n\n");
        try
        {
            await httpCtx.Response.Body.WriteAsync(doneBytes, ct);
            await httpCtx.Response.Body.FlushAsync(ct);
        }
        catch { /* client likely disconnected */ }
    }
}
