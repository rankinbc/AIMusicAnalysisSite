using System.Security.Claims;
using System.Text.Json;
using Microsoft.EntityFrameworkCore;
using Spectr.Bff.Auth;
using Spectr.Bff.DTOs;
using Spectr.Bff.Services;
using Spectr.Data;
using Spectr.Data.Entities;

namespace Spectr.Bff.Endpoints;

// Manual edits + per-join re-render (PRP Task C4). No AI, no charge. The
// worker's render_arrangement validates the order (unit rule), builds the cut
// list, renders, scores joins and writes the DAW plan; the BFF only checks the
// request's shape and enqueues on `arrange`.
public static partial class ArrangeEndpoints
{
    private const int MaxOrderItems = 200;

    // POST /api/arrange/proposals/{id}/edits — body {order} → a NEW proposal
    // (source user_edit, parent = id, status pending) + render_arrangement.
    private static async Task<IResult> EditProposal(
        Guid proposalId, EditProposalRequest body, ClaimsPrincipal user, AppDbContext db,
        IJobQueue queue, ArrangeAccess access, CancellationToken ct)
    {
        var owned = await ArrangeAccess.ProposalAsync(db, proposalId, user.UserId(), ct);
        if (owned is null) return NotFound();
        if (!await access.IsEnabledAsync(user, ct)) return Disabled();
        if (body?.Order is not { } order) return Invalid("order is required.");
        if (ValidateOrder(order) is { } problem) return Invalid(problem);

        var prepReady = await db.ArrangePreps.AsNoTracking()
            .AnyAsync(p => p.SongVersionId == owned.Arrangement.SongVersionId && p.Status == "ready", ct);
        if (!prepReady) return NotReady("Your song is being prepared again — edit once it's ready.");

        var arrangementId = owned.Arrangement.Id;
        ArrangeProposal? created = null;
        for (var attempt = 0; attempt < 3 && created is null; attempt++)
        {
            var next = (await db.ArrangeProposals.Where(p => p.ArrangementId == arrangementId)
                .MaxAsync(p => (int?)p.Ordinal, ct) ?? 0) + 1;
            var row = new ArrangeProposal
            {
                ArrangementId = arrangementId,
                Ordinal = next,
                ParentId = proposalId,
                Source = "user_edit",
                Summary = "",
                Order = order.GetRawText(),
                Status = "pending",
            };
            db.ArrangeProposals.Add(row);
            try
            {
                await db.SaveChangesAsync(ct);
                created = row;
            }
            catch (DbUpdateException)
            {
                // A concurrent edit took this ordinal (unique per arrangement) — retry.
                db.Entry(row).State = EntityState.Detached;
            }
        }
        if (created is null) throw new InvalidOperationException("Could not allocate a proposal ordinal.");

        try
        {
            await queue.EnqueueAsync(DramatiqTasks.RenderArrangement,
                new object[] { created.Id.ToString() }, DramatiqQueues.Arrange, ct);
        }
        catch (Exception)
        {
            created.Status = "failed";
            created.Error = "queue_unavailable";
            await db.SaveChangesAsync(CancellationToken.None);
            return QueueUnavailable();
        }
        return Results.Accepted(value: new EditProposalResponse(created.Id));
    }

    /// <summary>Shape check only; the unit/cycle rule is the worker's (OrderError).</summary>
    internal static string? ValidateOrder(JsonElement order)
    {
        if (order.ValueKind != JsonValueKind.Array) return "order must be a list.";
        var n = order.GetArrayLength();
        if (n == 0) return "order can't be empty.";
        if (n > MaxOrderItems) return $"order can have at most {MaxOrderItems} pieces.";
        foreach (var item in order.EnumerateArray())
        {
            if (item.ValueKind != JsonValueKind.Object) return "Each order item must be an object.";
            if (!item.TryGetProperty("section", out var s) || s.ValueKind != JsonValueKind.String
                || string.IsNullOrWhiteSpace(s.GetString()) || s.GetString()!.Length > 16)
                return "Each order item needs a section id.";
            if (item.TryGetProperty("offset", out var o) && !IsWhole(o, min: 0))
                return "offset must be a whole number of bars ≥ 0.";
            if (item.TryGetProperty("bars", out var b) && !IsWhole(b, min: 1))
                return "bars must be a whole number ≥ 1.";
            if (item.TryGetProperty("reason", out var r)
                && (r.ValueKind is not (JsonValueKind.String or JsonValueKind.Null) || (r.GetString()?.Length ?? 0) > 500))
                return "reason must be a short string.";
        }
        return null;
    }

    private static bool IsWhole(JsonElement e, int min) =>
        e.ValueKind == JsonValueKind.Number && e.TryGetInt32(out var v) && v >= min;

    // POST /api/arrange/proposals/{id}/joins — body {joinIndex, settings} →
    // re-render THIS proposal (new render row) with one join overridden. The
    // worker applies the override to the stored cut_list (args
    // [proposalId, joinIndex, {crossfade_ms?, tail_beats?, tail_gain_db?, reverse_swell?}]).
    private static async Task<IResult> OverrideJoin(
        Guid proposalId, JoinOverrideRequest body, ClaimsPrincipal user, AppDbContext db,
        IJobQueue queue, ArrangeAccess access, CancellationToken ct)
    {
        var owned = await ArrangeAccess.ProposalAsync(db, proposalId, user.UserId(), ct);
        if (owned is null) return NotFound();
        if (!await access.IsEnabledAsync(user, ct)) return Disabled();
        var p = owned.Proposal;

        var cut = ArrangeProjection.Parse(p.CutList);
        if (cut is not { ValueKind: JsonValueKind.Object } c
            || !c.TryGetProperty("joins", out var joins) || joins.ValueKind != JsonValueKind.Array)
            return NotReady("This proposal hasn't been rendered yet.");
        if (p.Status is "pending" or "rendering")
            return ErrorEnvelope.Build(409, "arrange_busy", "This proposal is still rendering.");
        if (body?.JoinIndex is not { } idx || idx < 0 || idx >= joins.GetArrayLength())
            return Invalid($"joinIndex must be between 0 and {joins.GetArrayLength() - 1}.");

        var s = body.Settings;
        var settings = new Dictionary<string, object>();
        if (s?.CrossfadeMs is { } xf)
        {
            if (!double.IsFinite(xf) || xf < 10 || xf > 30) return Invalid("crossfadeMs must be 10–30.");
            settings["crossfade_ms"] = xf;
        }
        if (s?.TailBeats is { } tb)
        {
            if (!double.IsFinite(tb) || tb < 0 || tb > 4) return Invalid("tailBeats must be 0–4.");
            settings["tail_beats"] = tb;
        }
        if (s?.TailGainDb is { } tg)
        {
            if (!double.IsFinite(tg) || tg < -24 || tg > 0) return Invalid("tailGainDb must be −24–0 dB.");
            settings["tail_gain_db"] = tg;
        }
        if (s?.ReverseSwell is { } rs) settings["reverse_swell"] = rs;
        if (settings.Count == 0) return Invalid("settings must change at least one join setting.");

        var previous = p.Status;
        // 'pending' = queued for render_arrangement (the worker flips it to
        // rendering → ready/failed); cut_list is left alone — the worker applies the override.
        p.Status = "pending";
        p.Error = null;
        await db.SaveChangesAsync(ct);
        try
        {
            await queue.EnqueueAsync(DramatiqTasks.RenderArrangement,
                new object[] { p.Id.ToString(), idx, settings }, DramatiqQueues.Arrange, ct);
        }
        catch (Exception)
        {
            p.Status = previous; // the last render is still the one served
            await db.SaveChangesAsync(CancellationToken.None);
            return QueueUnavailable();
        }
        return Results.Accepted(value: new EditProposalResponse(p.Id));
    }
}
