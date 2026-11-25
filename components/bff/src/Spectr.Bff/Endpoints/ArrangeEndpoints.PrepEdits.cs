using System.Security.Claims;
using System.Text.Json;
using System.Text.Json.Nodes;
using Microsoft.EntityFrameworkCore;
using Spectr.Bff.Auth;
using Spectr.Bff.Services;
using Spectr.Data;

namespace Spectr.Bff.Endpoints;

// POST /api/versions/{id}/arrange/prep-edits — body (camelCase, every field
// optional; an ABSENT field is left unchanged, an explicit null clears it):
//   {renames?: {id: label}, best?: id|null, locked?: [id], boundaries?: [bar]|null,
//    grid?: {tempo, downbeatS}|null}
// renames/best/locked are stored only (an overlay applied on read — no
// re-prep). boundaries/grid are stored (grid as {tempo, downbeat_s}) and the
// prep is reset to pending + prepare_arrangement re-enqueued.
public static partial class ArrangeEndpoints
{
    private const int MaxLabelLength = 40;
    private const int MaxIds = 200;

    private static async Task<IResult> PostPrepEdits(
        Guid versionId, JsonElement body, ClaimsPrincipal user, AppDbContext db, IJobQueue queue,
        ArrangeAccess access, CancellationToken ct)
    {
        var userId = user.UserId();
        if (await ArrangeAccess.VersionAsync(db, versionId, userId, ct) is null) return NotFound();
        if (!await access.IsEnabledAsync(user, ct)) return Disabled();
        if (body.ValueKind != JsonValueKind.Object) return Invalid("Body must be a JSON object.");

        var prep = await db.ArrangePreps.FirstOrDefaultAsync(p => p.SongVersionId == versionId, ct);
        if (prep is null) return NotReady("This version hasn't been prepared for Arrange yet.");

        var map = ArrangeProjection.Parse(prep.SongMap);
        var sectionIds = SectionIds(map);
        var bars = (int?)ArrangeProjection.Number(Song(map), "bars");
        var edits = ArrangeProjection.EditsObject(prep.UserEdits);
        var reprep = false;

        if (body.TryGetProperty("renames", out var renames) && renames.ValueKind != JsonValueKind.Null)
        {
            if (renames.ValueKind != JsonValueKind.Object) return Invalid("renames must be an object of id → label.");
            var stored = edits["renames"] as JsonObject ?? new JsonObject();
            foreach (var kv in renames.EnumerateObject())
            {
                if (sectionIds is not null && !sectionIds.Contains(kv.Name)) return Invalid($"Unknown section '{kv.Name}'.");
                var label = kv.Value.ValueKind == JsonValueKind.String ? kv.Value.GetString()!.Trim() : null;
                if (kv.Value.ValueKind is not (JsonValueKind.String or JsonValueKind.Null))
                    return Invalid("Each rename must be a string (or null to reset).");
                if (label is { Length: > MaxLabelLength }) return Invalid($"Section names are at most {MaxLabelLength} characters.");
                // "" / null resets to the neutral id.
                if (string.IsNullOrEmpty(label) || label == kv.Name) stored.Remove(kv.Name);
                else stored[kv.Name] = label;
            }
            if (stored.Count > MaxIds) return Invalid("Too many renames.");
            edits["renames"] = stored;
        }

        if (body.TryGetProperty("best", out var best))
        {
            if (best.ValueKind == JsonValueKind.Null) edits["best"] = null;
            else if (best.ValueKind != JsonValueKind.String) return Invalid("best must be a section id or null.");
            else if (sectionIds is not null && !sectionIds.Contains(best.GetString()!)) return Invalid($"Unknown section '{best.GetString()}'.");
            else edits["best"] = best.GetString();
        }

        if (body.TryGetProperty("locked", out var locked))
        {
            var ids = new JsonArray();
            if (locked.ValueKind == JsonValueKind.Array)
            {
                foreach (var id in locked.EnumerateArray().Select(e => e.ValueKind == JsonValueKind.String ? e.GetString() : null).Distinct())
                {
                    if (id is null) return Invalid("locked must be a list of section ids.");
                    if (sectionIds is not null && !sectionIds.Contains(id)) return Invalid($"Unknown section '{id}'.");
                    ids.Add(id);
                }
                if (ids.Count > MaxIds) return Invalid("Too many locked sections.");
            }
            else if (locked.ValueKind != JsonValueKind.Null) return Invalid("locked must be a list of section ids.");
            edits["locked"] = ids;
        }

        if (body.TryGetProperty("boundaries", out var boundaries))
        {
            if (boundaries.ValueKind is JsonValueKind.Null || (boundaries.ValueKind == JsonValueKind.Array && boundaries.GetArrayLength() == 0))
                edits["boundaries"] = null;
            else
            {
                if (boundaries.ValueKind != JsonValueKind.Array) return Invalid("boundaries must be a list of bar numbers.");
                if (bars is null) return NotReady("Section boundaries can be moved once the song is ready.");
                var starts = new SortedSet<int> { 0 }; // section START bars, 0-indexed, always incl. 0
                foreach (var e in boundaries.EnumerateArray())
                {
                    if (e.ValueKind != JsonValueKind.Number || !e.TryGetInt32(out var b))
                        return Invalid("Boundaries must be whole bar numbers.");
                    if (b < 0 || b >= bars) return Invalid($"Boundaries must be between 0 and {bars - 1}.");
                    starts.Add(b);
                }
                if (starts.Count > MaxIds) return Invalid("Too many sections.");
                edits["boundaries"] = new JsonArray(starts.Select(b => (JsonNode)b).ToArray());
            }
            reprep = true;
        }

        if (body.TryGetProperty("grid", out var grid))
        {
            if (grid.ValueKind == JsonValueKind.Null) edits["grid"] = null;
            else
            {
                if (grid.ValueKind != JsonValueKind.Object
                    || !grid.TryGetProperty("tempo", out var t) || t.ValueKind != JsonValueKind.Number
                    || !grid.TryGetProperty("downbeatS", out var d) || d.ValueKind != JsonValueKind.Number)
                    return Invalid("grid must be {tempo, downbeatS}.");
                var tempo = t.GetDouble();
                var downbeat = d.GetDouble();
                if (!double.IsFinite(tempo) || tempo < 60 || tempo > 200) return Invalid("Tempo must be between 60 and 200 BPM.");
                if (!double.IsFinite(downbeat) || downbeat < 0 || downbeat > 30) return Invalid("The first downbeat must be within the first 30 seconds.");
                edits["grid"] = new JsonObject { ["tempo"] = tempo, ["downbeat_s"] = downbeat };
            }
            reprep = true;
        }

        if (reprep && prep.Status is "pending" or "processing")
            return ErrorEnvelope.Build(StatusCodes.Status409Conflict, "arrange_busy",
                "Your song is still being prepared — try again in a moment.");

        prep.UserEdits = edits.ToJsonString();
        prep.UpdatedAt = DateTimeOffset.UtcNow;
        if (reprep)
        {
            prep.Status = "pending";
            prep.Error = null;
        }
        await db.SaveChangesAsync(ct);
        if (reprep) await EnqueuePrepareAsync(db, queue, prep, ct);
        return Results.Ok(ArrangeProjection.MapDto(prep));
    }

    internal static IResult NotReady(string message) =>
        ErrorEnvelope.Build(StatusCodes.Status409Conflict, "arrange_not_ready", message);

    private static JsonElement? Song(JsonElement? map) =>
        map is { ValueKind: JsonValueKind.Object } m && m.TryGetProperty("song", out var s) ? s : null;

    /// <summary>Section ids in the song map; null when there is no map to check against.</summary>
    private static HashSet<string>? SectionIds(JsonElement? map)
    {
        if (map is not { ValueKind: JsonValueKind.Object } m
            || !m.TryGetProperty("sections", out var secs) || secs.ValueKind != JsonValueKind.Array)
            return null;
        var ids = new HashSet<string>(StringComparer.Ordinal);
        foreach (var s in secs.EnumerateArray())
            if (s.ValueKind == JsonValueKind.Object && s.TryGetProperty("id", out var id) && id.ValueKind == JsonValueKind.String)
                ids.Add(id.GetString()!);
        return ids;
    }
}
