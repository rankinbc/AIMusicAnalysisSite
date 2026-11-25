using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using Spectr.Bff.DTOs;
using Spectr.Data.Entities;

namespace Spectr.Bff.Services;

// SPECTR Arrange — row → wire DTO mapping. jsonb columns are parsed into
// JsonElement and returned VERBATIM (snake_case, never re-cased). The only
// transformation is the user_edits OVERLAY onto song_map.sections[]
// (label/best/locked), which is never written back into song_map.
public static class ArrangeProjection
{
    public static JsonElement? Parse(string? raw)
    {
        if (string.IsNullOrWhiteSpace(raw)) return null;
        try
        {
            using var doc = JsonDocument.Parse(raw);
            return doc.RootElement.Clone();
        }
        catch (JsonException) { return null; }
    }

    public static JsonElement ParseOr(string? raw, string fallbackJson) =>
        Parse(raw) is { ValueKind: not JsonValueKind.Null } e ? e : Parse(fallbackJson)!.Value;

    public static JsonObject EditsObject(string? raw)
    {
        try
        {
            return JsonNode.Parse(string.IsNullOrWhiteSpace(raw) ? "{}" : raw) as JsonObject ?? new JsonObject();
        }
        catch (JsonException) { return new JsonObject(); }
    }

    /// <summary>
    /// song_map with user_edits renames (label), best (one id) and locked (ids)
    /// applied onto each section. Null when there is no (valid) song map.
    /// </summary>
    public static JsonElement? OverlaySongMap(string? songMapRaw, string? userEditsRaw)
    {
        if (string.IsNullOrWhiteSpace(songMapRaw)) return null;
        JsonNode? map;
        try { map = JsonNode.Parse(songMapRaw); }
        catch (JsonException) { return null; }
        if (map is not JsonObject mapObj) return Parse(songMapRaw);

        var edits = EditsObject(userEditsRaw);
        var renames = edits["renames"] as JsonObject;
        var best = edits["best"] is JsonValue bv && bv.TryGetValue<string>(out var b) ? b : null;
        var locked = new HashSet<string>(StringComparer.Ordinal);
        if (edits["locked"] is JsonArray la)
            foreach (var n in la)
                if (n is JsonValue v && v.TryGetValue<string>(out var id)) locked.Add(id);

        if (mapObj["sections"] is JsonArray sections)
        {
            foreach (var node in sections)
            {
                if (node is not JsonObject sec) continue;
                var id = sec["id"] is JsonValue iv && iv.TryGetValue<string>(out var s) ? s : null;
                if (id is null) continue;
                if (renames?[id] is JsonValue rv && rv.TryGetValue<string>(out var label)
                    && !string.IsNullOrWhiteSpace(label))
                    sec["label"] = label;
                sec["best"] = best == id;
                sec["locked"] = locked.Contains(id);
            }
        }
        return JsonSerializer.SerializeToElement(mapObj);
    }

    public static ArrangeMapDto MapDto(ArrangePrep prep) => new(
        prep.SongVersionId,
        prep.Status,
        prep.Error,
        OverlaySongMap(prep.SongMap, prep.UserEdits),
        ParseOr(prep.UserEdits, "{}"),
        prep.UpdatedAt);

    public static ProposalDto Proposal(ArrangeProposal p, ArrangeRender? r) => new(
        p.Id, p.Ordinal, p.ParentId, p.Source, p.Request, p.Summary, p.Status, p.Error,
        ParseOr(p.Order, "[]"),
        Parse(p.CutList),
        ParseOr(p.Reasons, "[]"),
        ParseOr(p.Findings, "[]"),
        Parse(p.Stats),
        Parse(p.DawPlan),
        p.DawTicks ?? [],
        p.TargetSeconds,
        r is null ? null : new ProposalRenderDto(r.Id, r.Status, r.Seconds, r.RenderVersion, ParseOr(r.JoinScores, "[]")),
        p.CreatedAt);

    public static ArrangeMessageDto Message(ArrangeMessage m) => new(
        m.Id, m.Role, m.Status, m.Mode, m.Content, Parse(m.Question), m.AnswerTo, m.ProposalId,
        m.Error, m.CreatedAt, m.CompletedAt);

    // ── Text exports (Take to DAW) ──────────────────────────────────────────

    /// <summary>m:ss, truncated (a locator at 1:59.9 is still in minute 1).</summary>
    public static string MinSec(double seconds)
    {
        var total = (int)Math.Floor(Math.Max(0, seconds));
        return $"{total / 60}:{total % 60:00}";
    }

    public static string Slug(string name)
    {
        var sb = new StringBuilder();
        foreach (var ch in name.ToLowerInvariant())
        {
            if (char.IsAsciiLetterOrDigit(ch)) sb.Append(ch);
            else if (sb.Length > 0 && sb[^1] != '-') sb.Append('-');
            if (sb.Length >= 40) break;
        }
        var slug = sb.ToString().Trim('-');
        return slug.Length == 0 ? "song" : slug;
    }

    public static double? Number(JsonElement? obj, string prop) =>
        obj is { ValueKind: JsonValueKind.Object } o && o.TryGetProperty(prop, out var v)
            && v.ValueKind == JsonValueKind.Number ? v.GetDouble() : null;
}
