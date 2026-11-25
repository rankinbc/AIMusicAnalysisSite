using System.Security.Claims;
using Microsoft.EntityFrameworkCore;
using Spectr.Bff.Auth;
using Spectr.Data;
using Spectr.Data.Entities;

namespace Spectr.Bff.Services;

// SPECTR Arrange — who may use Arrange (flag resolution, PRP decision D4) and
// the owner-scoped row lookups every arrange endpoint goes through. Ownership
// always derives via song_versions -> songs.user_id (never arrangements.user_id),
// so another user's ids are indistinguishable from missing ones (404).
public sealed class ArrangeAccess(EntitlementService ents, IConfiguration config)
{
    public const string FlagName = "arrange_enabled";

    // Config override (env `Arrange__Enabled`) — wins over the feature_flags row
    // when set, same knob pattern as Credits:Enabled; the test suite uses it so
    // it never has to mutate the shared DB flag.
    public const string ConfigKey = "Arrange:Enabled";

    /// <summary>
    /// D4: "true" → every non-guest user; "false" / missing / blank → off;
    /// anything else → a comma-separated list of allowed user UUIDs.
    /// Guests are always off.
    /// </summary>
    public static bool Resolve(string? raw, Guid userId, bool isGuest)
    {
        if (isGuest || string.IsNullOrWhiteSpace(raw)) return false;
        var v = raw.Trim();
        if (v.Equals("true", StringComparison.OrdinalIgnoreCase)) return true;
        if (v.Equals("false", StringComparison.OrdinalIgnoreCase)) return false;
        foreach (var part in v.Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries))
        {
            if (Guid.TryParse(part, out var id) && id == userId) return true;
        }
        return false;
    }

    public async Task<bool> IsEnabledAsync(ClaimsPrincipal user, CancellationToken ct)
    {
        if (user.IsGuest()) return false;
        var raw = config[ConfigKey];
        if (string.IsNullOrWhiteSpace(raw))
        {
            // 60 s cached flag map (EntitlementService) — no per-request DB read.
            var flags = await ents.GetFlagsAsync(ct);
            flags.TryGetValue(FlagName, out raw);
        }
        return Resolve(raw, user.UserId(), isGuest: false);
    }

    // ── Owner-scoped lookups ────────────────────────────────────────────────

    public sealed record OwnedVersion(Guid VersionId, Guid SongId, string SongName);

    public static Task<OwnedVersion?> VersionAsync(AppDbContext db, Guid versionId, Guid userId, CancellationToken ct) =>
        (from v in db.SongVersions.AsNoTracking()
         join s in db.Songs.AsNoTracking() on v.SongId equals s.Id
         where v.Id == versionId && s.UserId == userId
         select new OwnedVersion(v.Id, s.Id, s.Name)).FirstOrDefaultAsync(ct);

    // Tracked (no AsNoTracking anywhere in the join) — callers write through it.
    public sealed record OwnedProposal(ArrangeProposal Proposal, Arrangement Arrangement, string SongName);

    public static async Task<OwnedProposal?> ProposalAsync(AppDbContext db, Guid proposalId, Guid userId, CancellationToken ct)
    {
        var row = await (
            from p in db.ArrangeProposals
            join a in db.Arrangements on p.ArrangementId equals a.Id
            join v in db.SongVersions on a.SongVersionId equals v.Id
            join s in db.Songs on v.SongId equals s.Id
            where p.Id == proposalId && s.UserId == userId
            select new { p, a, s.Name }).FirstOrDefaultAsync(ct);
        return row is null ? null : new OwnedProposal(row.p, row.a, row.Name);
    }

    // Tracked — cancel writes through it.
    public static Task<ArrangeMessage?> MessageAsync(AppDbContext db, Guid messageId, Guid userId, CancellationToken ct) =>
        (from m in db.ArrangeMessages
         join a in db.Arrangements on m.ArrangementId equals a.Id
         join v in db.SongVersions on a.SongVersionId equals v.Id
         join s in db.Songs on v.SongId equals s.Id
         where m.Id == messageId && s.UserId == userId
         select m).FirstOrDefaultAsync(ct);

    /// <summary>
    /// Every render object key under the given versions — collected BEFORE a
    /// version/song delete removes (cascades) the rows, then best-effort
    /// deleted from storage by the caller.
    /// </summary>
    public static Task<List<string>> RenderKeysForVersionsAsync(
        AppDbContext db, IReadOnlyCollection<Guid> versionIds, CancellationToken ct) =>
        (from r in db.ArrangeRenders.AsNoTracking()
         join p in db.ArrangeProposals.AsNoTracking() on r.ProposalId equals p.Id
         join a in db.Arrangements.AsNoTracking() on p.ArrangementId equals a.Id
         where versionIds.Contains(a.SongVersionId) && r.StorageKey != null && r.StorageKey != ""
         select r.StorageKey!).Distinct().ToListAsync(ct);
}
