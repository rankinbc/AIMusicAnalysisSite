using System.Text.Json;

namespace Spectr.Bff.DTOs;

// SPECTR Arrange — FROZEN wire contract (PRPs/archive/2026-11-25_arrange-m1-m3.md "Wire contract";
// canonical TypeScript: frontend-spectr-v2/src/features/arrange/types.ts).
// Envelope fields are camelCase (web JSON defaults). Every JsonElement here is
// a jsonb column passed through VERBATIM (snake_case keys, never re-cased).

public sealed record ArrangeEnabledDto(bool Enabled);

public sealed record ArrangeMapDto(
    Guid VersionId,
    string Status,
    string? Error,
    JsonElement? SongMap,      // song_map with the renames/best/locked overlay applied
    JsonElement UserEdits,
    DateTimeOffset UpdatedAt);

public sealed record ArrangementRefDto(Guid Id, Guid VersionId, Guid? KeptProposalId);

public sealed record ProposalRenderDto(
    Guid Id,
    string Status,
    double? Seconds,
    int RenderVersion,
    JsonElement JoinScores);

public sealed record ProposalDto(
    Guid Id,
    int Ordinal,
    Guid? ParentId,
    string Source,
    string? Request,
    string Summary,
    string Status,
    string? Error,
    JsonElement Order,
    JsonElement? CutList,
    JsonElement Changes,       // arrange_proposals.reasons
    JsonElement Findings,
    JsonElement? Stats,
    JsonElement? DawPlan,
    int[] DawTicks,
    int? TargetSeconds,
    ProposalRenderDto? Render,
    DateTimeOffset CreatedAt);

public sealed record ArrangeMessageDto(
    Guid Id,
    string Role,
    string Status,
    string Mode,
    string Content,
    JsonElement? Question,
    Guid? AnswerTo,
    Guid? ProposalId,
    string? Error,
    DateTimeOffset CreatedAt,
    DateTimeOffset? CompletedAt);

public sealed record ArrangeSessionDto(
    ArrangementRefDto Arrangement,
    ArrangeMapDto Prep,
    IReadOnlyList<ProposalDto> Proposals,
    IReadOnlyList<ArrangeMessageDto> Messages,
    int Price,                 // credits THIS user pays per Arranger message (0 = included/free)
    bool CreditsEnabled);

// ── Request bodies ─────────────────────────────────────────────────────────

public sealed record SendArrangeMessageRequest(string? Content, string? Mode, Guid? AnswerTo);

// MessageId = the PENDING assistant row (the one /cancel takes and the page
// polls); UserMessageId = the user's row (the charge reference).
public sealed record SendArrangeMessageResponse(Guid MessageId, Guid UserMessageId);

public sealed record EditProposalRequest(JsonElement? Order);

public sealed record EditProposalResponse(Guid ProposalId);

public sealed record JoinSettingsBody(double? CrossfadeMs, double? TailBeats, double? TailGainDb, bool? ReverseSwell);

public sealed record JoinOverrideRequest(int? JoinIndex, JoinSettingsBody? Settings);

public sealed record DawTicksRequest(int[]? Ticks);
