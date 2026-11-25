using System.ComponentModel.DataAnnotations.Schema;

namespace Spectr.Data.Entities;

// SPECTR Arrange — one proposed rearrangement (from the Arranger or a manual
// edit). Every jsonb blob is written by the worker in snake_case and served
// VERBATIM by the BFF (wire contract in PRPs/archive/2026-11-25_arrange-m1-m3.md):
//   order     [{section, offset, bars, reason?}]
//   cut_list  {pieces:[…], joins:[…], total_bars, seconds}
//   reasons   [{label, reason}]            (DTO field `changes`)
//   findings  [{rule, kind, section, message, numbers}]
//   stats     {old_bars, new_bars, old_seconds, new_seconds, sections_changed}
//   daw_plan  [{n, text}]
// Status: pending | rendering | ready | failed. Source: arranger | user_edit.
[Table("arrange_proposals")]
public sealed class ArrangeProposal
{
    [Column("id")]
    public Guid Id { get; set; } = Guid.NewGuid();

    [Column("arrangement_id")]
    public Guid ArrangementId { get; set; }

    // 1-based "Proposal N"; unique per arrangement.
    [Column("ordinal")]
    public int Ordinal { get; set; }

    [Column("parent_id")]
    public Guid? ParentId { get; set; }

    [Column("source")]
    public string Source { get; set; } = "arranger";

    [Column("request")]
    public string? Request { get; set; }

    [Column("summary")]
    public string Summary { get; set; } = "";

    [Column("order", TypeName = "jsonb")]
    public string Order { get; set; } = "[]";

    [Column("cut_list", TypeName = "jsonb")]
    public string? CutList { get; set; }

    [Column("reasons", TypeName = "jsonb")]
    public string Reasons { get; set; } = "[]";

    [Column("findings", TypeName = "jsonb")]
    public string Findings { get; set; } = "[]";

    [Column("stats", TypeName = "jsonb")]
    public string? Stats { get; set; }

    [Column("daw_plan", TypeName = "jsonb")]
    public string? DawPlan { get; set; }

    // DAW-plan step numbers (`n` of daw_plan[]) the user ticked in Take to DAW.
    [Column("daw_ticks")]
    public int[] DawTicks { get; set; } = [];

    [Column("target_seconds")]
    public int? TargetSeconds { get; set; }

    [Column("prompt_version")]
    public string? PromptVersion { get; set; }

    [Column("model")]
    public string? Model { get; set; }

    // ULID of the llm_calls row. llm_calls.id is a ULID STRING, not a uuid
    // (same as coach_messages.llm_call_id) — so this is text, not uuid.
    [Column("llm_call_id")]
    public string? LlmCallId { get; set; }

    [Column("status")]
    public string Status { get; set; } = "pending";

    [Column("error")]
    public string? Error { get; set; }

    [Column("created_at")]
    public DateTimeOffset CreatedAt { get; set; } = DateTimeOffset.UtcNow;
}
