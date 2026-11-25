using System.ComponentModel.DataAnnotations.Schema;

namespace Spectr.Data.Entities;

// SPECTR Arrange — one server render of a proposal's cut list (FLAC 16-bit
// 44.1 kHz stereo, key audio/arrange/{versionId}/{proposalId}/r{n}.flac).
// The latest READY render per proposal is the one served. `join_scores` =
// [{index, at_dst_bar, raw, baseline, excess, abrupt, level_db, centroid_oct, low_db}].
// Status: ready | failed.
[Table("arrange_renders")]
public sealed class ArrangeRender
{
    [Column("id")]
    public Guid Id { get; set; } = Guid.NewGuid();

    [Column("proposal_id")]
    public Guid ProposalId { get; set; }

    // Null on a failed render (no object was stored).
    [Column("storage_key")]
    public string? StorageKey { get; set; }

    // audio_analysis.arrange.RENDER_VERSION at render time.
    [Column("render_version")]
    public int RenderVersion { get; set; }

    [Column("join_scores", TypeName = "jsonb")]
    public string JoinScores { get; set; } = "[]";

    [Column("seconds")]
    public double? Seconds { get; set; }

    [Column("status")]
    public string Status { get; set; } = "ready";

    [Column("error")]
    public string? Error { get; set; }

    [Column("created_at")]
    public DateTimeOffset CreatedAt { get; set; } = DateTimeOffset.UtcNow;
}
