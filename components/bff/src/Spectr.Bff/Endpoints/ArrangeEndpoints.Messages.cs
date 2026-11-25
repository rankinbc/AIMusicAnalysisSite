using System.Security.Claims;
using Microsoft.EntityFrameworkCore;
using Spectr.Bff.Auth;
using Spectr.Bff.DTOs;
using Spectr.Bff.Services;
using Spectr.Data;
using Spectr.Data.Entities;

namespace Spectr.Bff.Endpoints;

// Arranger chat (PRP Task C4). Mirrors the Coach send path: credit charge
// first (its own transaction, key spend:arrange:{userMessageId}), then the
// user row + PENDING assistant row + usage_events `arrange_message` in ONE
// SaveChanges, then enqueue run_arranger(assistantMessageId) on `ai`. Every
// failure after the charge refunds exactly that charge.
public static partial class ArrangeEndpoints
{
    private const int MaxMessageLength = 1000;
    private static readonly string[] Modes = ["concise", "qa", "teach"];

    internal const string UnavailableReply = "Arranging is unavailable right now.";

    private static string RefundKey(Guid userMessageId) => $"reversal:arrange:{userMessageId}";

    // POST /api/versions/{id}/arrange/messages
    private static async Task<IResult> PostMessage(
        Guid versionId, SendArrangeMessageRequest body, ClaimsPrincipal user, AppDbContext db,
        IJobQueue queue, ArrangeAccess access, EntitlementService ents, CreditLedgerService credits,
        CancellationToken ct)
    {
        var userId = user.UserId();
        if (await ArrangeAccess.VersionAsync(db, versionId, userId, ct) is null) return NotFound();
        if (!await access.IsEnabledAsync(user, ct)) return Disabled();

        var content = body?.Content?.Trim() ?? "";
        if (content.Length == 0 || content.Length > MaxMessageLength)
            return ErrorEnvelope.Build(400, "arrange_message_invalid",
                $"A message must be 1–{MaxMessageLength} characters.");
        var mode = body!.Mode ?? "qa";
        if (!Modes.Contains(mode))
            return ErrorEnvelope.Build(400, "arrange_message_invalid", "mode must be concise, qa or teach.");

        var prepStatus = await db.ArrangePreps.AsNoTracking()
            .Where(p => p.SongVersionId == versionId).Select(p => p.Status).FirstOrDefaultAsync(ct);
        if (prepStatus != "ready") return NotReady("Your song isn't ready for the Arranger yet.");

        var arrangement = await GetOrCreateArrangementAsync(db, versionId, userId, ct);
        if (await db.ArrangeMessages.AsNoTracking()
                .AnyAsync(m => m.ArrangementId == arrangement.Id && m.Status == "pending", ct))
            return ErrorEnvelope.Build(409, "arrange_busy", "The Arranger is still working on your last message.");

        if (body.AnswerTo is { } answerTo
            && !await db.ArrangeMessages.AsNoTracking().AnyAsync(m =>
                m.Id == answerTo && m.ArrangementId == arrangement.Id && m.Role == "assistant" && m.Question != null, ct))
            return ErrorEnvelope.Build(400, "arrange_message_invalid", "answerTo must be an Arranger question in this session.");

        var now = DateTimeOffset.UtcNow;
        var userRow = new ArrangeMessage
        {
            ArrangementId = arrangement.Id, Role = "user", Status = "complete", Mode = mode,
            Content = content, AnswerTo = body.AnswerTo, CreatedAt = now, CompletedAt = now,
        };
        var assistantRow = new ArrangeMessage
        {
            ArrangementId = arrangement.Id, Role = "assistant", Status = "pending", Mode = mode,
            Content = "",
            // One tick later so the ASC ordering always surfaces the user row first.
            CreatedAt = now.AddMilliseconds(1),
        };

        // Charge before any row is tracked: ChargeAsync's own SaveChanges would
        // otherwise flush them in its transaction.
        var (price, _) = await MessagePriceAsync(user, ents, ct);
        var charged = false;
        if (price > 0)
        {
            try
            {
                charged = await credits.ChargeAsync(userId, price, userRow.Id.ToString(),
                    $"spend:arrange:{userRow.Id}", null, ct) is not null;
                ents.InvalidateAsync(userId);
            }
            catch (InsufficientCreditsException ex)
            {
                return ErrorEnvelope.Build(402, "insufficient_credits",
                    "Not enough credits to ask the Arranger.",
                    new { required = ex.Required, balance = ex.CurrentBalance });
            }
        }

        db.ArrangeMessages.Add(userRow);
        db.ArrangeMessages.Add(assistantRow);
        db.UsageEvents.Add(new UsageEvent
        {
            UserId = userId,
            EventType = "arrange_message",
            BillingPeriod = now.ToString("yyyy-MM"),
            Reference = userRow.Id.ToString(),
        });
        try
        {
            await db.SaveChangesAsync(ct);
        }
        catch (Exception)
        {
            if (charged)
            {
                db.ChangeTracker.Clear();
                try { await credits.RefundChargeAsync(userId, userRow.Id.ToString(), RefundKey(userRow.Id), CancellationToken.None); }
                catch (Exception) { /* surface the original failure */ }
                ents.InvalidateAsync(userId);
            }
            throw;
        }

        try
        {
            await queue.EnqueueAsync(DramatiqTasks.RunArranger,
                new object[] { assistantRow.Id.ToString() }, DramatiqQueues.Ai, ct);
        }
        catch (Exception)
        {
            assistantRow.Status = "failed";
            assistantRow.Content = UnavailableReply;
            assistantRow.Error = "queue_unavailable";
            assistantRow.CompletedAt = DateTimeOffset.UtcNow;
            await db.SaveChangesAsync(CancellationToken.None);
            if (charged)
            {
                await credits.RefundChargeAsync(userId, userRow.Id.ToString(), RefundKey(userRow.Id), CancellationToken.None);
                ents.InvalidateAsync(userId);
            }
            return QueueUnavailable();
        }

        return Results.Accepted(value: new SendArrangeMessageResponse(assistantRow.Id, userRow.Id));
    }

    // POST /api/arrange/messages/{id}/cancel — the PENDING assistant row (the
    // `messageId` the send returned) → cancelled + refund of its turn's charge.
    // The worker re-checks status before persisting, so cancel wins.
    private static async Task<IResult> CancelMessage(
        Guid messageId, ClaimsPrincipal user, AppDbContext db, EntitlementService ents,
        CreditLedgerService credits, CancellationToken ct)
    {
        var userId = user.UserId();
        var msg = await ArrangeAccess.MessageAsync(db, messageId, userId, ct);
        if (msg is null) return NotFound();
        if (msg.Status == "cancelled") return Results.NoContent();
        if (msg.Role != "assistant" || msg.Status != "pending")
            return ErrorEnvelope.Build(409, "arrange_not_pending", "Only a message the Arranger is still working on can be cancelled.");

        msg.Status = "cancelled";
        msg.CompletedAt = DateTimeOffset.UtcNow;
        await db.SaveChangesAsync(ct);

        // The turn's charge reference is its user row: the latest user message
        // at/before this assistant row (only one turn can be pending at a time).
        var userMessageId = await db.ArrangeMessages.AsNoTracking()
            .Where(m => m.ArrangementId == msg.ArrangementId && m.Role == "user" && m.CreatedAt <= msg.CreatedAt)
            .OrderByDescending(m => m.CreatedAt)
            .Select(m => (Guid?)m.Id)
            .FirstOrDefaultAsync(ct);
        if (userMessageId is { } um)
        {
            // Nothing charged → no-op (never mints credits); idempotent on the key.
            if (await credits.RefundChargeAsync(userId, um.ToString(), RefundKey(um), ct) is not null)
                ents.InvalidateAsync(userId);
        }
        return Results.NoContent();
    }

    // POST /api/arrange/proposals/{id}/keep — sets arrangements.kept_proposal_id
    // (older proposals are never deleted).
    private static async Task<IResult> KeepProposal(
        Guid proposalId, ClaimsPrincipal user, AppDbContext db, ArrangeAccess access, CancellationToken ct)
    {
        var owned = await ArrangeAccess.ProposalAsync(db, proposalId, user.UserId(), ct);
        if (owned is null) return NotFound();
        if (!await access.IsEnabledAsync(user, ct)) return Disabled();
        if (owned.Proposal.Status == "failed")
            return ErrorEnvelope.Build(409, "arrange_proposal_failed", "A proposal that failed to render can't be kept.");
        owned.Arrangement.KeptProposalId = owned.Proposal.Id;
        owned.Arrangement.UpdatedAt = DateTimeOffset.UtcNow;
        await db.SaveChangesAsync(ct);
        return Results.NoContent();
    }
}
