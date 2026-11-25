using System;
using Microsoft.EntityFrameworkCore.Migrations;

#nullable disable

namespace Spectr.Data.Migrations
{
    /// <inheritdoc />
    public partial class AddArrange : Migration
    {
        /// <inheritdoc />
        protected override void Up(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.DropCheckConstraint(
                name: "ck_usage_events_type",
                table: "usage_events");

            migrationBuilder.CreateTable(
                name: "arrange_preps",
                columns: table => new
                {
                    id = table.Column<Guid>(type: "uuid", nullable: false),
                    song_version_id = table.Column<Guid>(type: "uuid", nullable: false),
                    status = table.Column<string>(type: "text", nullable: false, defaultValue: "pending"),
                    error = table.Column<string>(type: "text", nullable: true),
                    prep_version = table.Column<int>(type: "integer", nullable: false, defaultValue: 0),
                    song_map = table.Column<string>(type: "jsonb", nullable: true),
                    user_edits = table.Column<string>(type: "jsonb", nullable: false, defaultValueSql: "'{}'::jsonb"),
                    created_at = table.Column<DateTimeOffset>(type: "timestamp with time zone", nullable: false, defaultValueSql: "now()"),
                    updated_at = table.Column<DateTimeOffset>(type: "timestamp with time zone", nullable: false, defaultValueSql: "now()")
                },
                constraints: table =>
                {
                    table.PrimaryKey("PK_arrange_preps", x => x.id);
                    table.CheckConstraint("ck_arrange_preps_status", "\"status\" IN ('pending','processing','ready','failed')");
                    table.ForeignKey(
                        name: "FK_arrange_preps_song_versions_song_version_id",
                        column: x => x.song_version_id,
                        principalTable: "song_versions",
                        principalColumn: "id",
                        onDelete: ReferentialAction.Cascade);
                });

            migrationBuilder.CreateTable(
                name: "arrangements",
                columns: table => new
                {
                    id = table.Column<Guid>(type: "uuid", nullable: false),
                    song_version_id = table.Column<Guid>(type: "uuid", nullable: false),
                    user_id = table.Column<Guid>(type: "uuid", nullable: false),
                    kept_proposal_id = table.Column<Guid>(type: "uuid", nullable: true),
                    created_at = table.Column<DateTimeOffset>(type: "timestamp with time zone", nullable: false, defaultValueSql: "now()"),
                    updated_at = table.Column<DateTimeOffset>(type: "timestamp with time zone", nullable: false, defaultValueSql: "now()")
                },
                constraints: table =>
                {
                    table.PrimaryKey("PK_arrangements", x => x.id);
                    table.ForeignKey(
                        name: "FK_arrangements_song_versions_song_version_id",
                        column: x => x.song_version_id,
                        principalTable: "song_versions",
                        principalColumn: "id",
                        onDelete: ReferentialAction.Cascade);
                });

            migrationBuilder.CreateTable(
                name: "arrange_messages",
                columns: table => new
                {
                    id = table.Column<Guid>(type: "uuid", nullable: false),
                    arrangement_id = table.Column<Guid>(type: "uuid", nullable: false),
                    role = table.Column<string>(type: "text", nullable: false),
                    status = table.Column<string>(type: "text", nullable: false),
                    mode = table.Column<string>(type: "text", nullable: false, defaultValue: "qa"),
                    content = table.Column<string>(type: "text", nullable: false, defaultValue: ""),
                    question = table.Column<string>(type: "jsonb", nullable: true),
                    answer_to = table.Column<Guid>(type: "uuid", nullable: true),
                    proposal_id = table.Column<Guid>(type: "uuid", nullable: true),
                    llm_call_id = table.Column<string>(type: "text", nullable: true),
                    error = table.Column<string>(type: "text", nullable: true),
                    created_at = table.Column<DateTimeOffset>(type: "timestamp with time zone", nullable: false, defaultValueSql: "now()"),
                    completed_at = table.Column<DateTimeOffset>(type: "timestamp with time zone", nullable: true)
                },
                constraints: table =>
                {
                    table.PrimaryKey("PK_arrange_messages", x => x.id);
                    table.CheckConstraint("ck_arrange_messages_mode", "\"mode\" IN ('concise','qa','teach')");
                    table.CheckConstraint("ck_arrange_messages_role", "\"role\" IN ('user','assistant')");
                    table.CheckConstraint("ck_arrange_messages_status", "\"status\" IN ('pending','complete','failed','cancelled')");
                    table.ForeignKey(
                        name: "FK_arrange_messages_arrangements_arrangement_id",
                        column: x => x.arrangement_id,
                        principalTable: "arrangements",
                        principalColumn: "id",
                        onDelete: ReferentialAction.Cascade);
                });

            migrationBuilder.CreateTable(
                name: "arrange_proposals",
                columns: table => new
                {
                    id = table.Column<Guid>(type: "uuid", nullable: false),
                    arrangement_id = table.Column<Guid>(type: "uuid", nullable: false),
                    ordinal = table.Column<int>(type: "integer", nullable: false),
                    parent_id = table.Column<Guid>(type: "uuid", nullable: true),
                    source = table.Column<string>(type: "text", nullable: false),
                    request = table.Column<string>(type: "text", nullable: true),
                    summary = table.Column<string>(type: "text", nullable: false, defaultValue: ""),
                    order = table.Column<string>(type: "jsonb", nullable: false, defaultValueSql: "'[]'::jsonb"),
                    cut_list = table.Column<string>(type: "jsonb", nullable: true),
                    reasons = table.Column<string>(type: "jsonb", nullable: false, defaultValueSql: "'[]'::jsonb"),
                    findings = table.Column<string>(type: "jsonb", nullable: false, defaultValueSql: "'[]'::jsonb"),
                    stats = table.Column<string>(type: "jsonb", nullable: true),
                    daw_plan = table.Column<string>(type: "jsonb", nullable: true),
                    daw_ticks = table.Column<int[]>(type: "integer[]", nullable: false, defaultValueSql: "'{}'::integer[]"),
                    target_seconds = table.Column<int>(type: "integer", nullable: true),
                    prompt_version = table.Column<string>(type: "text", nullable: true),
                    model = table.Column<string>(type: "text", nullable: true),
                    llm_call_id = table.Column<string>(type: "text", nullable: true),
                    status = table.Column<string>(type: "text", nullable: false, defaultValue: "pending"),
                    error = table.Column<string>(type: "text", nullable: true),
                    created_at = table.Column<DateTimeOffset>(type: "timestamp with time zone", nullable: false, defaultValueSql: "now()")
                },
                constraints: table =>
                {
                    table.PrimaryKey("PK_arrange_proposals", x => x.id);
                    table.CheckConstraint("ck_arrange_proposals_source", "\"source\" IN ('arranger','user_edit')");
                    table.CheckConstraint("ck_arrange_proposals_status", "\"status\" IN ('pending','rendering','ready','failed')");
                    table.ForeignKey(
                        name: "FK_arrange_proposals_arrangements_arrangement_id",
                        column: x => x.arrangement_id,
                        principalTable: "arrangements",
                        principalColumn: "id",
                        onDelete: ReferentialAction.Cascade);
                });

            migrationBuilder.CreateTable(
                name: "arrange_renders",
                columns: table => new
                {
                    id = table.Column<Guid>(type: "uuid", nullable: false),
                    proposal_id = table.Column<Guid>(type: "uuid", nullable: false),
                    storage_key = table.Column<string>(type: "text", nullable: true),
                    render_version = table.Column<int>(type: "integer", nullable: false),
                    join_scores = table.Column<string>(type: "jsonb", nullable: false, defaultValueSql: "'[]'::jsonb"),
                    seconds = table.Column<double>(type: "double precision", nullable: true),
                    status = table.Column<string>(type: "text", nullable: false),
                    error = table.Column<string>(type: "text", nullable: true),
                    created_at = table.Column<DateTimeOffset>(type: "timestamp with time zone", nullable: false, defaultValueSql: "now()")
                },
                constraints: table =>
                {
                    table.PrimaryKey("PK_arrange_renders", x => x.id);
                    table.CheckConstraint("ck_arrange_renders_status", "\"status\" IN ('ready','failed')");
                    table.ForeignKey(
                        name: "FK_arrange_renders_arrange_proposals_proposal_id",
                        column: x => x.proposal_id,
                        principalTable: "arrange_proposals",
                        principalColumn: "id",
                        onDelete: ReferentialAction.Cascade);
                });

            migrationBuilder.AddCheckConstraint(
                name: "ck_usage_events_type",
                table: "usage_events",
                sql: "\"event_type\" IN ('analysis','coach_message','arrange_message')");

            migrationBuilder.CreateIndex(
                name: "ix_arrange_messages_arrangement_created",
                table: "arrange_messages",
                columns: new[] { "arrangement_id", "created_at" });

            migrationBuilder.CreateIndex(
                name: "uq_arrange_preps_song_version_id",
                table: "arrange_preps",
                column: "song_version_id",
                unique: true);

            migrationBuilder.CreateIndex(
                name: "uq_arrange_proposals_arrangement_ordinal",
                table: "arrange_proposals",
                columns: new[] { "arrangement_id", "ordinal" },
                unique: true);

            migrationBuilder.CreateIndex(
                name: "ix_arrange_renders_proposal_created",
                table: "arrange_renders",
                columns: new[] { "proposal_id", "created_at" });

            migrationBuilder.CreateIndex(
                name: "uq_arrangements_song_version_id",
                table: "arrangements",
                column: "song_version_id",
                unique: true);

            // SPECTR Arrange flags (PRPs/archive/2026-11-25_arrange-m1-m3.md D4/D7). arrange_enabled:
            // 'false' = off, 'true' = every non-guest user, else comma-separated
            // user UUIDs. ON CONFLICT keeps an operator's already-set value.
            migrationBuilder.Sql(@"
                INSERT INTO feature_flags (name, value, updated_at) VALUES
                  ('arrange_enabled', 'false', now()),
                  ('credit_cost_arrange', '3', now())
                ON CONFLICT (name) DO NOTHING;");
        }

        /// <inheritdoc />
        protected override void Down(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.DropTable(
                name: "arrange_messages");

            migrationBuilder.DropTable(
                name: "arrange_preps");

            migrationBuilder.DropTable(
                name: "arrange_renders");

            migrationBuilder.DropTable(
                name: "arrange_proposals");

            migrationBuilder.DropTable(
                name: "arrangements");

            migrationBuilder.Sql(
                "DELETE FROM feature_flags WHERE name IN ('arrange_enabled','credit_cost_arrange');");

            migrationBuilder.DropCheckConstraint(
                name: "ck_usage_events_type",
                table: "usage_events");

            // The narrower CHECK can't be re-added over arrange meter rows.
            migrationBuilder.Sql("DELETE FROM usage_events WHERE event_type = 'arrange_message';");

            migrationBuilder.AddCheckConstraint(
                name: "ck_usage_events_type",
                table: "usage_events",
                sql: "\"event_type\" IN ('analysis','coach_message')");
        }
    }
}
