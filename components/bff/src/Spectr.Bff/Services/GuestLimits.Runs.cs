using System.Security.Claims;
using Spectr.Bff.Auth;
using Spectr.Bff.Endpoints;

namespace Spectr.Bff.Services;

// Fix wave FW1 — on-demand specialist runs (final review C1) and guest coach
// messages (final review I2).
public sealed partial class GuestLimits
{
    // Outcome of ClaimSpecialistRunAsync. Enqueue=false with Error=null means
    // "an identical run is already in flight": the caller answers exactly
    // what a fresh dispatch answers, without enqueueing anything.
    public readonly record struct SpecialistRunClaim(bool Enqueue, IResult? Error, string? InflightToken);

    // 660 s outlives two full actor attempts: run_specialist declares
    // `max_retries=1` and a time limit of 2 x llm_timeout_s + 60 = 300 s in
    // production (components/worker/app/llm/settings.py
    // llm_actor_time_limit_ms), so one message can hold the LLM for at most
    // 2 x 300 s. Past that the worker has either written a verdict row (the
    // endpoint's "already has a verdict" 409 takes over) or died, and a fresh
    // POST may dispatch again.
    internal static readonly TimeSpan SpecialistInflightTtl = TimeSpan.FromSeconds(660);

    internal static string SpecialistInflightKey(Guid analysisId, string slug)
        => $"specialist_inflight:{analysisId}:{slug}";

    // Called by RunSpecialist for EVERY caller, after ownership and the
    // verdict-row check, before anything is enqueued. The run_specialist
    // actor has no "already running" check of its own, so without this every
    // POST before the worker finishes (a reload, a double click, a script)
    // dispatches another LLM run and another verdict row.
    //
    // Order matters: the in-flight SET NX comes FIRST, so a duplicate never
    // consumes one of a guest's runs; the guest cap is charged only when an
    // enqueue will actually follow.
    public async Task<SpecialistRunClaim> ClaimSpecialistRunAsync(
        ClaimsPrincipal user, Guid analysisId, string slug, CancellationToken ct)
    {
        var isGuest = user.IsGuest();
        var key = SpecialistInflightKey(analysisId, slug);
        string? token;
        try
        {
            // SET key <token> NX PX 600000 — the token value is never read.
            token = await distLock.TryAcquireAsync(key, SpecialistInflightTtl, ct);
        }
        catch (OperationCanceledException) { throw; }
        catch (Exception ex)
        {
            if (isGuest)
            {
                log.LogError(ex, "specialist in-flight marker unavailable — failing CLOSED for a guest");
                return new SpecialistRunClaim(false, DemoCapacityNeutral(), null);
            }
            // A real user's run must not break on a Redis blip: dispatch
            // without the dedupe, exactly as before this key existed.
            log.LogWarning(ex, "specialist in-flight marker unavailable — dispatching without dedupe");
            return new SpecialistRunClaim(true, null, null);
        }

        if (token is null) return new SpecialistRunClaim(false, null, null);

        if (isGuest && await CheckSpecialistRunAsync(user.UserId(), ct) is { } denied)
        {
            // Nothing will be enqueued — drop the marker, or the next POST
            // would answer "queued" for a run that never started.
            await ReleaseSpecialistRunAsync(analysisId, slug, token);
            return new SpecialistRunClaim(false, denied, null);
        }
        return new SpecialistRunClaim(true, null, token);
    }

    // Which of these specialists have a run in flight right now (dispatched,
    // no verdict yet). The verdicts list reports it so a page that did NOT
    // dispatch the runs itself — a reload, a second tab — still shows them as
    // running instead of looking finished. Callers pass only slugs with no
    // verdict row: a finished run keeps its key until the TTL. Best-effort:
    // a Redis error reads as "none" (the list must never fail over this).
    public async Task<IReadOnlyList<string>> SpecialistRunsInFlightAsync(
        Guid analysisId, IEnumerable<string> slugs, CancellationToken ct)
    {
        var running = new List<string>();
        try
        {
            foreach (var slug in slugs)
                if (await distLock.IsHeldAsync(SpecialistInflightKey(analysisId, slug), ct))
                    running.Add(slug);
        }
        catch (OperationCanceledException) { throw; }
        catch (Exception ex)
        {
            log.LogWarning(ex, "specialist in-flight markers unreadable — reporting none");
        }
        return running;
    }

    // Retry of a FAILED run: the failed attempt's in-flight key may still be
    // inside its TTL, and would make the retry answer "queued" with nothing
    // enqueued. The failure marker proves that attempt is over, so drop the
    // key. Best-effort: on a Redis error the claim below decides.
    public async Task ClearFinishedSpecialistRunAsync(Guid analysisId, string slug)
    {
        try
        {
            await distLock.ForceReleaseAsync(SpecialistInflightKey(analysisId, slug), CancellationToken.None);
        }
        catch (Exception ex)
        {
            log.LogWarning(ex, "could not clear the in-flight marker for a specialist retry");
        }
    }

    // Best-effort, only for a claim whose enqueue did NOT happen. A
    // successful dispatch keeps its key until it expires.
    public async Task ReleaseSpecialistRunAsync(Guid analysisId, string slug, string? token)
    {
        if (token is null) return;
        try
        {
            await distLock.ReleaseAsync(SpecialistInflightKey(analysisId, slug), token, CancellationToken.None);
        }
        catch (Exception ex)
        {
            log.LogWarning(ex, "specialist in-flight marker release failed — its TTL will reclaim it");
        }
    }

    // The guest's own specialist-run allowance. Same shape as
    // CheckFixRackAsync: atomic sliding window keyed per guest, window = the
    // guest TTL, fails CLOSED.
    public async Task<IResult?> CheckSpecialistRunAsync(Guid userId, CancellationToken ct)
    {
        if (string.Equals(cfg["RateLimits:Enabled"], "false", StringComparison.OrdinalIgnoreCase))
            return null;

        var key = $"guest_specialist:{userId}";
        try
        {
            var flags = await ents.GetFlagsAsync(ct);
            var max = Flag(flags, "guest_specialist_runs_max", 12);
            var verdict = await limiter.CheckAsync(
                key, key, "guest_specialist", max,
                TimeSpan.FromHours(Flag(flags, "guest_ttl_hours", 24)), ct);
            if (!verdict.Allowed)
                return GuestGuard.Restricted("specialist_limit",
                    $"A guest session includes {max} specialist reviews — create a free account for more.");
        }
        catch (OperationCanceledException) { throw; }
        catch (Exception ex)
        {
            log.LogError(ex, "guest specialist-run limiter unavailable — failing CLOSED");
            return DemoCapacityNeutral();
        }
        return null;
    }

    // Final review I2 — the race guard in front of the guest coach cap.
    // CoachCapService's usage_events count stays the displayed, source-of-
    // truth figure, but it is count-then-insert: N parallel POSTs all read
    // "under the cap" and all enqueue coach_reply onto the one coach worker.
    // This atomic window (same limit, window = the guest TTL) admits at most
    // `coach_guest_messages` of them. Called for guests in PostMessage after
    // the count check and BEFORE any row is written; fails CLOSED.
    //
    // No refund: past this point the only refusal is an enqueue failure, and
    // that path KEEPS its usage_event (the turn is stamped, not deleted), so
    // the source-of-truth count still includes it. Refunding here would put
    // the window below that count and let a later burst overrun the cap.
    public async Task<IResult?> CheckCoachMessageAsync(Guid userId, CancellationToken ct)
    {
        if (string.Equals(cfg["RateLimits:Enabled"], "false", StringComparison.OrdinalIgnoreCase))
            return null;

        var key = $"guest_coach:{userId}";
        try
        {
            var flags = await ents.GetFlagsAsync(ct);
            var max = Flag(flags, "coach_guest_messages", 20);
            var verdict = await limiter.CheckAsync(
                key, key, "guest_coach", max,
                TimeSpan.FromHours(Flag(flags, "guest_ttl_hours", 24)), ct);
            // The exact refusal a guest over the count gets (same code,
            // details grammar and copy), so the coach UI rolls the turn back
            // and shows its cap state instead of an error.
            if (!verdict.Allowed)
                return ErrorEnvelope.Build(StatusCodes.Status403Forbidden, "coach_cap_reached",
                    "Per-analysis follow-up limit reached.",
                    new { used = max, limit = max, scope = CoachCapService.ScopeAnalysis });
        }
        catch (OperationCanceledException) { throw; }
        catch (Exception ex)
        {
            log.LogError(ex, "guest coach-message limiter unavailable — failing CLOSED");
            return DemoCapacityNeutral();
        }
        return null;
    }
}
