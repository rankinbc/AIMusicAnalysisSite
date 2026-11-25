using System.ComponentModel.DataAnnotations.Schema;

namespace Spectr.Data.Entities;

// SPECTR Arrange — one chat turn with the Arranger. The BFF writes the user
// row (status complete) and a PENDING assistant row in one SaveChanges; the
// `run_arranger` actor (queue `ai`) completes the assistant row. A cancelled
// assistant row wins over a late worker result.
// role: user | assistant; status: pending | complete | failed | cancelled;
// mode: concise | qa | teach. `question` = {text, answers:[…]} (assistant rows).
[Table("arrange_messages")]
public sealed class ArrangeMessage
{
    [Column("id")]
    public Guid Id { get; set; } = Guid.NewGuid();

    [Column("arrangement_id")]
    public Guid ArrangementId { get; set; }

    [Column("role")]
    public string Role { get; set; } = "user";

    [Column("status")]
    public string Status { get; set; } = "complete";

    [Column("mode")]
    public string Mode { get; set; } = "qa";

    [Column("content")]
    public string Content { get; set; } = "";

    [Column("question", TypeName = "jsonb")]
    public string? Question { get; set; }

    // User rows: the assistant message whose question this answers.
    [Column("answer_to")]
    public Guid? AnswerTo { get; set; }

    // Assistant rows: the proposal this reply produced.
    [Column("proposal_id")]
    public Guid? ProposalId { get; set; }

    // ULID string (llm_calls.id), like coach_messages.llm_call_id — text, not uuid.
    [Column("llm_call_id")]
    public string? LlmCallId { get; set; }

    [Column("error")]
    public string? Error { get; set; }

    [Column("created_at")]
    public DateTimeOffset CreatedAt { get; set; } = DateTimeOffset.UtcNow;

    [Column("completed_at")]
    public DateTimeOffset? CompletedAt { get; set; }
}
