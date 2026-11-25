using System.ComponentModel.DataAnnotations.Schema;

namespace Spectr.Data.Entities;

// SPECTR Arrange — one arrangement session per song version (PRP decision D3:
// proposal bar numbers only make sense against one version's grid). Created
// lazily by the BFF on first session read. `kept_proposal_id` is the user's
// Keep; keeping a newer proposal never deletes older ones.
[Table("arrangements")]
public sealed class Arrangement
{
    [Column("id")]
    public Guid Id { get; set; } = Guid.NewGuid();

    [Column("song_version_id")]
    public Guid SongVersionId { get; set; }

    [Column("user_id")]
    public Guid UserId { get; set; }

    [Column("kept_proposal_id")]
    public Guid? KeptProposalId { get; set; }

    [Column("created_at")]
    public DateTimeOffset CreatedAt { get; set; } = DateTimeOffset.UtcNow;

    [Column("updated_at")]
    public DateTimeOffset UpdatedAt { get; set; } = DateTimeOffset.UtcNow;
}
