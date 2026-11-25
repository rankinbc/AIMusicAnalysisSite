using System.Security.Claims;
using System.Text;
using System.Text.Json;
using Microsoft.EntityFrameworkCore;
using Spectr.Bff.Auth;
using Spectr.Bff.DTOs;
using Spectr.Bff.Services;
using Spectr.Data;

namespace Spectr.Bff.Endpoints;

// Proposal media + Take-to-DAW exports (PRP Task C4). Owner-only, not
// flag-gated (a user who lost the flag can still take their work away).
// The render route ends in /audio so <audio src> can authenticate via ?t=
// (Program.cs OnMessageReceived whitelists /api/arrange/proposals/*/audio).
public static partial class ArrangeEndpoints
{
    // GET /api/arrange/proposals/{id}/audio — latest READY render, Range-enabled
    // (local-first proxy, else 302 to a short-lived presigned GET).
    private static async Task<IResult> StreamRender(
        Guid proposalId, ClaimsPrincipal user, AppDbContext db, IFileStorage storage,
        IMultipartObjectStore objectStore, HttpResponse response, CancellationToken ct)
    {
        if (await ArrangeAccess.ProposalAsync(db, proposalId, user.UserId(), ct) is null) return NotFound();
        var key = await db.ArrangeRenders.AsNoTracking()
            .Where(r => r.ProposalId == proposalId && r.Status == "ready" && r.StorageKey != null && r.StorageKey != "")
            .OrderByDescending(r => r.CreatedAt)
            .Select(r => r.StorageKey)
            .FirstOrDefaultAsync(ct);
        if (key is null) return NotFound();
        return await MediaDelivery.ServeAsync(
            storage, objectStore, key, MediaDelivery.AudioContentType(key), response, ct);
    }

    // GET /api/arrange/proposals/{id}/daw-plan?format=md|txt — attachment.
    private static async Task<IResult> GetDawPlan(
        Guid proposalId, string? format, ClaimsPrincipal user, AppDbContext db, CancellationToken ct)
    {
        var fmt = string.IsNullOrEmpty(format) ? "md" : format.ToLowerInvariant();
        if (fmt is not ("md" or "txt")) return Invalid("format must be md or txt.");
        var owned = await ArrangeAccess.ProposalAsync(db, proposalId, user.UserId(), ct);
        if (owned is null) return NotFound();
        var p = owned.Proposal;
        var plan = ArrangeProjection.Parse(p.DawPlan);
        if (plan is not { ValueKind: JsonValueKind.Array } steps) return NotFound();

        var stats = ArrangeProjection.Parse(p.Stats);
        var cut = ArrangeProjection.Parse(p.CutList);
        var seconds = ArrangeProjection.Number(stats, "new_seconds") ?? ArrangeProjection.Number(cut, "seconds");
        var bars = ArrangeProjection.Number(stats, "new_bars") ?? ArrangeProjection.Number(cut, "total_bars");
        var kept = owned.Arrangement.KeptProposalId == p.Id;

        var title = $"{owned.SongName} — Proposal {p.Ordinal}";
        var meta = new List<string>();
        if (kept) meta.Add("kept");
        // Truncated like every on-screen length (frontend fmtTime floors) so the
        // export header never disagrees with the dialog it came from (8:46.97 → 8:46).
        if (seconds is { } sec) meta.Add(ArrangeProjection.MinSec(sec));
        if (bars is { } b) meta.Add($"{(int)b} bars");

        var sb = new StringBuilder();
        sb.Append(fmt == "md" ? "# " : "").Append(title).Append('\n');
        if (meta.Count > 0) sb.Append(fmt == "md" ? "\n" : "").Append(string.Join(" · ", meta)).Append('\n');
        sb.Append('\n');
        var i = 0;
        foreach (var step in steps.EnumerateArray())
        {
            i++;
            var n = Int(step, "n") ?? i;
            var text = step.ValueKind == JsonValueKind.Object && step.TryGetProperty("text", out var tv)
                && tv.ValueKind == JsonValueKind.String ? tv.GetString() : null;
            if (string.IsNullOrWhiteSpace(text)) continue;
            sb.Append(n).Append(". ").Append(text!.ReplaceLineEndings(" ")).Append('\n');
        }
        if (i == 0) sb.Append(fmt == "md" ? "_No changes — this proposal is the original order._\n" : "No changes — this proposal is the original order.\n");

        var name = $"arrange-{ArrangeProjection.Slug(owned.SongName)}-p{p.Ordinal}.{fmt}";
        var type = fmt == "md" ? "text/markdown; charset=utf-8" : "text/plain; charset=utf-8";
        return Results.File(Encoding.UTF8.GetBytes(sb.ToString()), type, name);
    }

    // GET /api/arrange/proposals/{id}/sections.txt — DAW locator list, one
    // line per cut-list piece: "{dst_bar+1}\t{label}\t{m:ss of dst_bar*bar_s}".
    private static async Task<IResult> GetSectionList(
        Guid proposalId, ClaimsPrincipal user, AppDbContext db, CancellationToken ct)
    {
        var owned = await ArrangeAccess.ProposalAsync(db, proposalId, user.UserId(), ct);
        if (owned is null) return NotFound();
        var cut = ArrangeProjection.Parse(owned.Proposal.CutList);
        if (cut is not { ValueKind: JsonValueKind.Object } c
            || !c.TryGetProperty("pieces", out var pieces) || pieces.ValueKind != JsonValueKind.Array)
            return NotFound();

        var prep = await db.ArrangePreps.AsNoTracking()
            .Where(x => x.SongVersionId == owned.Arrangement.SongVersionId)
            .Select(x => new { x.SongMap, x.UserEdits })
            .FirstOrDefaultAsync(ct);
        var map = ArrangeProjection.OverlaySongMap(prep?.SongMap, prep?.UserEdits);
        var barS = ArrangeProjection.Number(Song(map), "bar_s") ?? 0;
        var labels = new Dictionary<string, string>(StringComparer.Ordinal);
        if (map is { ValueKind: JsonValueKind.Object } m && m.TryGetProperty("sections", out var secs)
            && secs.ValueKind == JsonValueKind.Array)
        {
            foreach (var s in secs.EnumerateArray())
            {
                if (s.ValueKind == JsonValueKind.Object && s.TryGetProperty("id", out var id)
                    && id.ValueKind == JsonValueKind.String)
                    labels[id.GetString()!] = s.TryGetProperty("label", out var l) && l.ValueKind == JsonValueKind.String
                        ? l.GetString()! : id.GetString()!;
            }
        }

        var sb = new StringBuilder();
        foreach (var piece in pieces.EnumerateArray())
        {
            if (Int(piece, "dst_bar") is not { } dst) continue;
            var sid = piece.TryGetProperty("section", out var sv) && sv.ValueKind == JsonValueKind.String ? sv.GetString()! : "?";
            var label = labels.GetValueOrDefault(sid, sid).Replace('\t', ' ');
            sb.Append(dst + 1).Append('\t').Append(label).Append('\t')
              .Append(ArrangeProjection.MinSec(dst * barS)).Append('\n');
        }
        var name = $"arrange-{ArrangeProjection.Slug(owned.SongName)}-p{owned.Proposal.Ordinal}-sections.txt";
        return Results.File(Encoding.UTF8.GetBytes(sb.ToString()), "text/plain; charset=utf-8", name);
    }

    // PATCH /api/arrange/proposals/{id}/ticks — body {ticks:[n…]}: the DAW-plan
    // step numbers (`n` of daw_plan[]) ticked off; replaces the stored set.
    private static async Task<IResult> PatchTicks(
        Guid proposalId, DawTicksRequest body, ClaimsPrincipal user, AppDbContext db, CancellationToken ct)
    {
        var owned = await ArrangeAccess.ProposalAsync(db, proposalId, user.UserId(), ct);
        if (owned is null) return NotFound();
        if (body?.Ticks is not { } ticks) return Invalid("ticks is required.");

        var plan = ArrangeProjection.Parse(owned.Proposal.DawPlan);
        if (plan is not { ValueKind: JsonValueKind.Array } steps)
            return NotReady("This proposal has no DAW plan yet.");
        var valid = new HashSet<int>();
        var i = 0;
        foreach (var step in steps.EnumerateArray())
        {
            i++;
            valid.Add(Int(step, "n") ?? i);
        }
        if (ticks.Any(t => !valid.Contains(t)))
            return Invalid(valid.Count == 0 ? "This DAW plan has no steps." : $"ticks must be step numbers 1–{valid.Count}.");

        owned.Proposal.DawTicks = ticks.Distinct().Order().ToArray();
        await db.SaveChangesAsync(ct);
        return Results.NoContent();
    }

    private static int? Int(JsonElement obj, string prop) =>
        obj.ValueKind == JsonValueKind.Object && obj.TryGetProperty(prop, out var v)
            && v.ValueKind == JsonValueKind.Number && v.TryGetInt32(out var i) ? i : null;
}
