using System.ComponentModel.DataAnnotations.Schema;

namespace Spectr.Data.Entities;

// SPECTR Arrange (PRPs/archive/2026-11-25_arrange-m1-m3.md) — one measured song map per song
// version, written by the `prepare_arrangement` worker actor on the `arrange`
// queue. Version-scoped (owner derives via song_version -> song -> user).
// `user_edits` holds the producer's overrides: renames/best/locked are an
// OVERLAY the BFF applies on read (never written into song_map); boundaries /
// grid trigger a re-prep. Status: pending | processing | ready | failed.
[Table("arrange_preps")]
public sealed class ArrangePrep
{
    [Column("id")]
    public Guid Id { get; set; } = Guid.NewGuid();

    [Column("song_version_id")]
    public Guid SongVersionId { get; set; }

    [Column("status")]
    public string Status { get; set; } = "pending";

    [Column("error")]
    public string? Error { get; set; }

    // audio_analysis.arrange.PREP_VERSION the song map was built with (0 until ready).
    [Column("prep_version")]
    public int PrepVersion { get; set; }

    [Column("song_map", TypeName = "jsonb")]
    public string? SongMap { get; set; }

    // {renames:{id:label}, boundaries:[bar…]|null, grid:{tempo,downbeat_s}|null, best:id|null, locked:[id…]}
    [Column("user_edits", TypeName = "jsonb")]
    public string UserEdits { get; set; } = "{}";

    [Column("created_at")]
    public DateTimeOffset CreatedAt { get; set; } = DateTimeOffset.UtcNow;

    [Column("updated_at")]
    public DateTimeOffset UpdatedAt { get; set; } = DateTimeOffset.UtcNow;
}
