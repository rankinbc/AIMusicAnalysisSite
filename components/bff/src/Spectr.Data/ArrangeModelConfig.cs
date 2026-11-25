using Microsoft.EntityFrameworkCore;
using Spectr.Data.Entities;

namespace Spectr.Data;

// SPECTR Arrange (PRPs/archive/2026-11-25_arrange-m1-m3.md, "Database") — schema for the five
// arrange tables. Split out of AppDbContext to keep that file under the size
// limit. The worker mirrors these in aimusic_shared/models_arrange.py; every
// FK cascades so deleting a song_version (or song) removes its arrange rows.
// Status/role/mode/source CHECKs freeze the wire-contract vocabularies.
internal static class ArrangeModelConfig
{
    public static void Configure(ModelBuilder builder)
    {
        // ── arrange_preps: one per version ──────────────────────────────────
        builder.Entity<ArrangePrep>().HasIndex(p => p.SongVersionId).IsUnique()
            .HasDatabaseName("uq_arrange_preps_song_version_id");
        builder.Entity<ArrangePrep>()
            .HasOne<SongVersion>().WithMany().HasForeignKey(p => p.SongVersionId)
            .OnDelete(DeleteBehavior.Cascade);
        builder.Entity<ArrangePrep>().ToTable(t => t.HasCheckConstraint(
            "ck_arrange_preps_status", "\"status\" IN ('pending','processing','ready','failed')"));
        builder.Entity<ArrangePrep>().Property(p => p.Status).HasDefaultValue("pending");
        builder.Entity<ArrangePrep>().Property(p => p.PrepVersion).HasDefaultValue(0);
        builder.Entity<ArrangePrep>().Property(p => p.UserEdits).HasDefaultValueSql("'{}'::jsonb");
        builder.Entity<ArrangePrep>().Property(p => p.CreatedAt).HasDefaultValueSql("now()");
        builder.Entity<ArrangePrep>().Property(p => p.UpdatedAt).HasDefaultValueSql("now()");

        // ── arrangements: one per version (D3) ──────────────────────────────
        builder.Entity<Arrangement>().HasIndex(a => a.SongVersionId).IsUnique()
            .HasDatabaseName("uq_arrangements_song_version_id");
        builder.Entity<Arrangement>()
            .HasOne<SongVersion>().WithMany().HasForeignKey(a => a.SongVersionId)
            .OnDelete(DeleteBehavior.Cascade);
        builder.Entity<Arrangement>().Property(a => a.CreatedAt).HasDefaultValueSql("now()");
        builder.Entity<Arrangement>().Property(a => a.UpdatedAt).HasDefaultValueSql("now()");

        // ── arrange_proposals ───────────────────────────────────────────────
        builder.Entity<ArrangeProposal>().HasIndex(p => new { p.ArrangementId, p.Ordinal }).IsUnique()
            .HasDatabaseName("uq_arrange_proposals_arrangement_ordinal");
        builder.Entity<ArrangeProposal>()
            .HasOne<Arrangement>().WithMany().HasForeignKey(p => p.ArrangementId)
            .OnDelete(DeleteBehavior.Cascade);
        builder.Entity<ArrangeProposal>().ToTable(t =>
        {
            t.HasCheckConstraint("ck_arrange_proposals_status",
                "\"status\" IN ('pending','rendering','ready','failed')");
            t.HasCheckConstraint("ck_arrange_proposals_source",
                "\"source\" IN ('arranger','user_edit')");
        });
        builder.Entity<ArrangeProposal>().Property(p => p.Status).HasDefaultValue("pending");
        builder.Entity<ArrangeProposal>().Property(p => p.Summary).HasDefaultValue("");
        builder.Entity<ArrangeProposal>().Property(p => p.Order).HasDefaultValueSql("'[]'::jsonb");
        builder.Entity<ArrangeProposal>().Property(p => p.Reasons).HasDefaultValueSql("'[]'::jsonb");
        builder.Entity<ArrangeProposal>().Property(p => p.Findings).HasDefaultValueSql("'[]'::jsonb");
        builder.Entity<ArrangeProposal>().Property(p => p.DawTicks).HasDefaultValueSql("'{}'::integer[]");
        builder.Entity<ArrangeProposal>().Property(p => p.CreatedAt).HasDefaultValueSql("now()");

        // ── arrange_renders ─────────────────────────────────────────────────
        builder.Entity<ArrangeRender>().HasIndex(r => new { r.ProposalId, r.CreatedAt })
            .HasDatabaseName("ix_arrange_renders_proposal_created");
        builder.Entity<ArrangeRender>()
            .HasOne<ArrangeProposal>().WithMany().HasForeignKey(r => r.ProposalId)
            .OnDelete(DeleteBehavior.Cascade);
        builder.Entity<ArrangeRender>().ToTable(t => t.HasCheckConstraint(
            "ck_arrange_renders_status", "\"status\" IN ('ready','failed')"));
        builder.Entity<ArrangeRender>().Property(r => r.JoinScores).HasDefaultValueSql("'[]'::jsonb");
        builder.Entity<ArrangeRender>().Property(r => r.CreatedAt).HasDefaultValueSql("now()");

        // ── arrange_messages ────────────────────────────────────────────────
        builder.Entity<ArrangeMessage>().HasIndex(m => new { m.ArrangementId, m.CreatedAt })
            .HasDatabaseName("ix_arrange_messages_arrangement_created");
        builder.Entity<ArrangeMessage>()
            .HasOne<Arrangement>().WithMany().HasForeignKey(m => m.ArrangementId)
            .OnDelete(DeleteBehavior.Cascade);
        builder.Entity<ArrangeMessage>().ToTable(t =>
        {
            t.HasCheckConstraint("ck_arrange_messages_role", "\"role\" IN ('user','assistant')");
            t.HasCheckConstraint("ck_arrange_messages_status",
                "\"status\" IN ('pending','complete','failed','cancelled')");
            t.HasCheckConstraint("ck_arrange_messages_mode", "\"mode\" IN ('concise','qa','teach')");
        });
        builder.Entity<ArrangeMessage>().Property(m => m.Mode).HasDefaultValue("qa");
        builder.Entity<ArrangeMessage>().Property(m => m.Content).HasDefaultValue("");
        builder.Entity<ArrangeMessage>().Property(m => m.CreatedAt).HasDefaultValueSql("now()");
    }
}
