using System.Security.Claims;
using Microsoft.EntityFrameworkCore;
using Spectr.Bff.Auth;
using Spectr.Bff.DTOs;
using Spectr.Bff.Services;
using Spectr.Data;
using Spectr.Data.Entities;

namespace Spectr.Bff.Endpoints;

// SPECTR Arrange (PRPs/archive/2026-11-25_arrange-m1-m3.md, "BFF endpoints"). All routes are
// owner-scoped via songs.user_id; guests are closed by GuestGuard's default
// deny (NO .AllowGuest() anywhere in this group). Flag gate (D4, 403
// arrange_disabled) on everything except enabled / map / prepare / cancel /
// audio / daw-plan / sections.txt / ticks — the measured Structure card (map +
// prepare) is never flag-gated.
//   ArrangeEndpoints.cs          group, enabled, map, prepare, prep-edits, session
//   ArrangeEndpoints.PrepEdits.cs prep-edits body validation
//   ArrangeEndpoints.Messages.cs messages, cancel, keep, edits, joins
//   ArrangeEndpoints.Media.cs    audio, daw-plan, sections.txt, ticks
public static partial class ArrangeEndpoints
{
    public static IEndpointRouteBuilder MapArrangeEndpoints(this IEndpointRouteBuilder app)
    {
        var v = app.MapGroup("/versions/{versionId:guid}/arrange").WithTags("arrange").RequireAuthorization();
        v.MapGet("", GetSession);
        v.MapGet("/map", GetMap);
        v.MapPost("/prepare", Prepare);
        v.MapPost("/prep-edits", PostPrepEdits);
        v.MapPost("/messages", PostMessage);

        var a = app.MapGroup("/arrange").WithTags("arrange").RequireAuthorization();
        a.MapGet("/enabled", GetEnabled);
        a.MapPost("/messages/{messageId:guid}/cancel", CancelMessage);
        a.MapPost("/proposals/{proposalId:guid}/keep", KeepProposal);
        a.MapPost("/proposals/{proposalId:guid}/edits", EditProposal);
        a.MapPost("/proposals/{proposalId:guid}/joins", OverrideJoin);
        a.MapGet("/proposals/{proposalId:guid}/audio", StreamRender);
        a.MapGet("/proposals/{proposalId:guid}/daw-plan", GetDawPlan);
        a.MapGet("/proposals/{proposalId:guid}/sections.txt", GetSectionList);
        a.MapPatch("/proposals/{proposalId:guid}/ticks", PatchTicks);
        return app;
    }

    internal static IResult NotFound() =>
        ErrorEnvelope.Build(StatusCodes.Status404NotFound, "not_found", "Not found.");

    internal static IResult Disabled() =>
        ErrorEnvelope.Build(StatusCodes.Status403Forbidden, "arrange_disabled", "Arrange is not enabled for this account.");

    internal static IResult Invalid(string message) =>
        ErrorEnvelope.Build(StatusCodes.Status400BadRequest, "arrange_request_invalid", message);

    internal static IResult QueueUnavailable() =>
        ErrorEnvelope.Build(StatusCodes.Status503ServiceUnavailable, "arrange_queue_unavailable",
            "Arranging is unavailable right now. Please try again.");

    // GET /api/arrange/enabled — {enabled} per D4 (guests → false).
    private static async Task<IResult> GetEnabled(ClaimsPrincipal user, ArrangeAccess access, CancellationToken ct)
        => Results.Ok(new ArrangeEnabledDto(await access.IsEnabledAsync(user, ct)));

    // GET /api/versions/{id}/arrange/map — prep state + overlaid song map; 404
    // when no prep row. Used by the Structure card AND the page. Not flag-gated.
    private static async Task<IResult> GetMap(Guid versionId, ClaimsPrincipal user, AppDbContext db, CancellationToken ct)
    {
        if (await ArrangeAccess.VersionAsync(db, versionId, user.UserId(), ct) is null) return NotFound();
        var prep = await db.ArrangePreps.AsNoTracking().FirstOrDefaultAsync(p => p.SongVersionId == versionId, ct);
        return prep is null ? NotFound() : Results.Ok(ArrangeProjection.MapDto(prep));
    }

    // POST /api/versions/{id}/arrange/prepare — idempotent: an existing
    // pending/processing/ready row is returned untouched; a missing row is
    // created and a failed one reset, then prepare_arrangement is enqueued.
    private static async Task<IResult> Prepare(
        Guid versionId, ClaimsPrincipal user, AppDbContext db, IJobQueue queue, CancellationToken ct)
    {
        if (await ArrangeAccess.VersionAsync(db, versionId, user.UserId(), ct) is null) return NotFound();
        var (prep, error) = await EnsurePrepAsync(db, queue, versionId, user.UserId(), resetFailed: true, ct);
        if (error is not null) return error;
        if (prep!.Status == "failed" && prep.Error == QueueDownError) return QueueUnavailable();
        return Results.Ok(ArrangeProjection.MapDto(prep));
    }

    private const string QueueDownError = "Couldn't start preparing — the arrange queue is unavailable.";

    internal static IResult NeedsAnalysis() =>
        ErrorEnvelope.Build(StatusCodes.Status409Conflict, "arrange_needs_analysis",
            "Arrange needs this version's analysis first.");

    /// <summary>
    /// Get-or-create the version's prep row; enqueue prepare_arrangement when
    /// the row is new (or failed and <paramref name="resetFailed"/> — the
    /// explicit POST /prepare retry; the polled session GET never resets, or
    /// a song that can't be prepared would re-prep on every poll). 409 arrange_needs_analysis when the
    /// version has no completed analysis. A queue failure terminalizes the row
    /// as failed (the page shows Retry) instead of leaving it pending forever.
    /// </summary>
    internal static async Task<(ArrangePrep? Prep, IResult? Error)> EnsurePrepAsync(
        AppDbContext db, IJobQueue queue, Guid versionId, Guid userId, bool resetFailed, CancellationToken ct)
    {
        var prep = await db.ArrangePreps.FirstOrDefaultAsync(p => p.SongVersionId == versionId, ct);
        if (prep is not null && (prep.Status != "failed" || !resetFailed)) return (prep, null);

        // analyses rows are written only when an analysis completes.
        var analyzed = await db.Analyses.AsNoTracking()
            .AnyAsync(a => a.VersionId == versionId && a.UserId == userId, ct);
        if (!analyzed) return (null, NeedsAnalysis());

        var now = DateTimeOffset.UtcNow;
        if (prep is null)
        {
            prep = new ArrangePrep { SongVersionId = versionId, Status = "pending", CreatedAt = now, UpdatedAt = now };
            db.ArrangePreps.Add(prep);
            try
            {
                await db.SaveChangesAsync(ct);
            }
            catch (DbUpdateException)
            {
                // A concurrent twin created it (unique song_version_id) — it enqueued.
                db.ChangeTracker.Clear();
                var winner = await db.ArrangePreps.FirstAsync(p => p.SongVersionId == versionId, ct);
                return (winner, null);
            }
        }
        else
        {
            prep.Status = "pending";
            prep.Error = null;
            prep.UpdatedAt = now;
            await db.SaveChangesAsync(ct);
        }

        await EnqueuePrepareAsync(db, queue, prep, ct);
        return (prep, null);
    }

    internal static async Task EnqueuePrepareAsync(AppDbContext db, IJobQueue queue, ArrangePrep prep, CancellationToken ct)
    {
        try
        {
            await queue.EnqueueAsync(DramatiqTasks.PrepareArrangement,
                new object[] { prep.SongVersionId.ToString() }, DramatiqQueues.Arrange, ct);
        }
        catch (Exception)
        {
            prep.Status = "failed";
            prep.Error = QueueDownError;
            prep.UpdatedAt = DateTimeOffset.UtcNow;
            await db.SaveChangesAsync(CancellationToken.None);
        }
    }

    // GET /api/versions/{id}/arrange — the whole session. Creates the
    // arrangements row lazily, and (so the page always has a prep to show)
    // starts the prep exactly like POST /prepare when none exists yet.
    private static async Task<IResult> GetSession(
        Guid versionId, ClaimsPrincipal user, AppDbContext db, IJobQueue queue,
        ArrangeAccess access, EntitlementService ents, CancellationToken ct)
    {
        var userId = user.UserId();
        if (await ArrangeAccess.VersionAsync(db, versionId, userId, ct) is null) return NotFound();
        if (!await access.IsEnabledAsync(user, ct)) return Disabled();

        var (prep, error) = await EnsurePrepAsync(db, queue, versionId, userId, resetFailed: false, ct);
        if (error is not null) return error;
        var arrangement = await GetOrCreateArrangementAsync(db, versionId, userId, ct);

        var proposals = await db.ArrangeProposals.AsNoTracking()
            .Where(p => p.ArrangementId == arrangement.Id)
            .OrderBy(p => p.Ordinal)
            .ToListAsync(ct);
        var proposalIds = proposals.Select(p => p.Id).ToList();
        var renders = await db.ArrangeRenders.AsNoTracking()
            .Where(r => proposalIds.Contains(r.ProposalId))
            .OrderByDescending(r => r.CreatedAt)
            .ToListAsync(ct);
        // The served render = latest READY one; else the latest attempt (failed).
        var renderBy = renders.GroupBy(r => r.ProposalId).ToDictionary(
            g => g.Key, g => g.FirstOrDefault(r => r.Status == "ready") ?? g.First());

        var messages = await db.ArrangeMessages.AsNoTracking()
            .Where(m => m.ArrangementId == arrangement.Id)
            .OrderBy(m => m.CreatedAt).ThenBy(m => m.Id)
            .ToListAsync(ct);

        var (price, creditsOn) = await MessagePriceAsync(user, ents, ct);
        return Results.Ok(new ArrangeSessionDto(
            new ArrangementRefDto(arrangement.Id, versionId, arrangement.KeptProposalId),
            ArrangeProjection.MapDto(prep!),
            proposals.Select(p => ArrangeProjection.Proposal(p, renderBy.GetValueOrDefault(p.Id))).ToList(),
            messages.Select(ArrangeProjection.Message).ToList(),
            price,
            creditsOn));
    }

    internal static async Task<Arrangement> GetOrCreateArrangementAsync(
        AppDbContext db, Guid versionId, Guid userId, CancellationToken ct)
    {
        var existing = await db.Arrangements.FirstOrDefaultAsync(a => a.SongVersionId == versionId, ct);
        if (existing is not null) return existing;
        var row = new Arrangement { SongVersionId = versionId, UserId = userId };
        db.Arrangements.Add(row);
        try
        {
            await db.SaveChangesAsync(ct);
            return row;
        }
        catch (DbUpdateException)
        {
            db.Entry(row).State = EntityState.Detached;
            return await db.Arrangements.FirstAsync(a => a.SongVersionId == versionId, ct);
        }
    }

    /// <summary>
    /// What THIS user pays per Arranger message, mirroring the Coach Mix
    /// (FixRack) decision: credits on + not a guest + tier ≠ pro → the
    /// `Arrange` price; otherwise 0 (Pro included / credits switched off).
    /// </summary>
    internal static async Task<(int Price, bool CreditsEnabled)> MessagePriceAsync(
        ClaimsPrincipal user, EntitlementService ents, CancellationToken ct)
    {
        var flags = await ents.GetFlagsAsync(ct);
        var creditsOn = ents.CreditsEnabled(flags);
        if (!creditsOn || user.IsGuest()) return (0, creditsOn);
        var tier = (await ents.ForAsync(user.UserId(), ct)).Tier;
        if (tier == "pro") return (0, creditsOn);
        return ((await ents.GetPricesAsync(ct)).Arrange, creditsOn);
    }
}
