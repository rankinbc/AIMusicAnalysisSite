using System.Net;
using System.Net.Http.Json;
using System.Text.Json;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.EntityFrameworkCore;
using Spectr.Bff.Services;
using Xunit;
using Kit = Spectr.Bff.Tests.ArrangeTestKit;

namespace Spectr.Bff.Tests;

// SPECTR Arrange — map / prepare / prep-edits / session (PRP Tasks A8 + C4).
public sealed class ArrangeMapTests(WebApplicationFactory<Program> baseFactory)
    : IClassFixture<WebApplicationFactory<Program>>
{
    [SkippableFact]
    public async Task Map_404_Then_Prepare_Creates_And_Enqueues_Once()
    {
        var q = new Kit.RecordingQueue();
        var f = Kit.Build(baseFactory, q);
        await TestDb.RequireAsync(f);
        var s = await Kit.SeedAsync(f);
        try
        {
            Assert.Equal(HttpStatusCode.NotFound, (await s.Client.GetAsync($"/api/versions/{s.VersionId}/arrange/map")).StatusCode);

            var first = await s.Client.PostAsync($"/api/versions/{s.VersionId}/arrange/prepare", null);
            Assert.Equal(HttpStatusCode.OK, first.StatusCode);
            var dto = await first.Content.ReadFromJsonAsync<JsonElement>();
            Assert.Equal("pending", dto.GetProperty("status").GetString());
            Assert.Equal(s.VersionId, dto.GetProperty("versionId").GetGuid());
            Assert.Equal(JsonValueKind.Null, dto.GetProperty("songMap").ValueKind);

            // Idempotent: a second call returns the current row without re-enqueueing.
            Assert.Equal(HttpStatusCode.OK, (await s.Client.PostAsync($"/api/versions/{s.VersionId}/arrange/prepare", null)).StatusCode);
            var calls = q.Of(DramatiqTasks.PrepareArrangement);
            Assert.Single(calls);
            Assert.Equal(DramatiqQueues.Arrange, calls[0].Queue);
            Assert.Equal(s.VersionId.ToString(), calls[0].Args[0]);

            Assert.Equal(HttpStatusCode.OK, (await s.Client.GetAsync($"/api/versions/{s.VersionId}/arrange/map")).StatusCode);
        }
        finally { await Kit.CleanupAsync(f, s.UserId); }
    }

    [SkippableFact]
    public async Task Prepare_Without_A_Completed_Analysis_Is_409()
    {
        var q = new Kit.RecordingQueue();
        var f = Kit.Build(baseFactory, q);
        await TestDb.RequireAsync(f);
        var s = await Kit.SeedAsync(f, analyzed: false);
        try
        {
            await TestContract.AssertEnvelopeAsync(
                await s.Client.PostAsync($"/api/versions/{s.VersionId}/arrange/prepare", null),
                HttpStatusCode.Conflict, "arrange_needs_analysis");
            Assert.Empty(q.Of(DramatiqTasks.PrepareArrangement));
        }
        finally { await Kit.CleanupAsync(f, s.UserId); }
    }

    [SkippableFact]
    public async Task Prepare_Resets_A_Failed_Prep_And_Reenqueues()
    {
        var q = new Kit.RecordingQueue();
        var f = Kit.Build(baseFactory, q);
        await TestDb.RequireAsync(f);
        var s = await Kit.SeedAsync(f);
        await Kit.SeedPrepAsync(f, s.VersionId, status: "failed");
        try
        {
            var dto = await (await s.Client.PostAsync($"/api/versions/{s.VersionId}/arrange/prepare", null))
                .Content.ReadFromJsonAsync<JsonElement>();
            Assert.Equal("pending", dto.GetProperty("status").GetString());
            Assert.Single(q.Of(DramatiqTasks.PrepareArrangement));
        }
        finally { await Kit.CleanupAsync(f, s.UserId); }
    }

    [SkippableFact]
    public async Task Prepare_Queue_Down_Is_503_And_Leaves_The_Prep_Failed()
    {
        var q = new Kit.RecordingQueue { Throw = true };
        var f = Kit.Build(baseFactory, q);
        await TestDb.RequireAsync(f);
        var s = await Kit.SeedAsync(f);
        try
        {
            await TestContract.AssertEnvelopeAsync(
                await s.Client.PostAsync($"/api/versions/{s.VersionId}/arrange/prepare", null),
                HttpStatusCode.ServiceUnavailable, "arrange_queue_unavailable");
            var status = await Kit.WithDbAsync(f, db => db.ArrangePreps
                .Where(p => p.SongVersionId == s.VersionId).Select(p => p.Status).SingleAsync());
            Assert.Equal("failed", status);
        }
        finally { await Kit.CleanupAsync(f, s.UserId); }
    }

    [SkippableFact]
    public async Task Map_Applies_The_Overlay_Verbatim_And_Is_Not_Flag_Gated()
    {
        var f = Kit.Build(baseFactory, new Kit.RecordingQueue(), enabled: "false");
        await TestDb.RequireAsync(f);
        var s = await Kit.SeedAsync(f);
        await Kit.SeedPrepAsync(f, s.VersionId,
            userEdits: """{"renames":{"B":"Big drop"},"best":"B","locked":["A"]}""");
        try
        {
            var dto = await s.Client.GetFromJsonAsync<JsonElement>($"/api/versions/{s.VersionId}/arrange/map");
            var map = dto.GetProperty("songMap");
            // jsonb passes through in snake_case — never re-cased.
            Assert.Equal(1.73913, map.GetProperty("song").GetProperty("bar_s").GetDouble());
            var secs = map.GetProperty("sections");
            Assert.Equal("A", secs[0].GetProperty("label").GetString());
            Assert.True(secs[0].GetProperty("locked").GetBoolean());
            Assert.False(secs[0].GetProperty("best").GetBoolean());
            Assert.Equal("Big drop", secs[1].GetProperty("label").GetString());
            Assert.True(secs[1].GetProperty("best").GetBoolean());
            Assert.Equal("B", secs[1].GetProperty("id").GetString());
            Assert.Equal("Big drop", dto.GetProperty("userEdits").GetProperty("renames").GetProperty("B").GetString());

            // Everything else IS flag-gated.
            await TestContract.AssertEnvelopeAsync(
                await s.Client.GetAsync($"/api/versions/{s.VersionId}/arrange"), HttpStatusCode.Forbidden, "arrange_disabled");
        }
        finally { await Kit.CleanupAsync(f, s.UserId); }
    }

    [SkippableFact]
    public async Task Session_Creates_The_Arrangement_Lazily_Once()
    {
        var q = new Kit.RecordingQueue();
        var f = Kit.Build(baseFactory, q);
        await TestDb.RequireAsync(f);
        var s = await Kit.SeedAsync(f, grant: 10);
        await Kit.SeedPrepAsync(f, s.VersionId);
        try
        {
            var a = await s.Client.GetFromJsonAsync<JsonElement>($"/api/versions/{s.VersionId}/arrange");
            var b = await s.Client.GetFromJsonAsync<JsonElement>($"/api/versions/{s.VersionId}/arrange");
            Assert.Equal(a.GetProperty("arrangement").GetProperty("id").GetGuid(), b.GetProperty("arrangement").GetProperty("id").GetGuid());
            Assert.Equal(s.VersionId, a.GetProperty("arrangement").GetProperty("versionId").GetGuid());
            Assert.Equal(JsonValueKind.Null, a.GetProperty("arrangement").GetProperty("keptProposalId").ValueKind);
            Assert.Equal("ready", a.GetProperty("prep").GetProperty("status").GetString());
            Assert.Equal(0, a.GetProperty("proposals").GetArrayLength());
            Assert.Equal(0, a.GetProperty("messages").GetArrayLength());
            Assert.Equal(Kit.Price, a.GetProperty("price").GetInt32());
            Assert.True(a.GetProperty("creditsEnabled").GetBoolean());
            Assert.Empty(q.Of(DramatiqTasks.PrepareArrangement)); // ready prep — nothing to do
            Assert.Equal(1, await Kit.WithDbAsync(f, db => db.Arrangements.CountAsync(x => x.SongVersionId == s.VersionId)));
        }
        finally { await Kit.CleanupAsync(f, s.UserId); }
    }

    [SkippableFact]
    public async Task Session_Lists_Proposals_With_Their_Render_And_Passes_Blobs_Through()
    {
        var f = Kit.Build(baseFactory, new Kit.RecordingQueue());
        await TestDb.RequireAsync(f);
        var s = await Kit.SeedAsync(f);
        await Kit.SeedPrepAsync(f, s.VersionId);
        var (_, pid) = await Kit.SeedProposalAsync(f, s.VersionId, s.UserId, renderKey: "audio/arrange/x/r1.flac");
        try
        {
            var dto = await s.Client.GetFromJsonAsync<JsonElement>($"/api/versions/{s.VersionId}/arrange");
            var p = dto.GetProperty("proposals")[0];
            Assert.Equal(pid, p.GetProperty("id").GetGuid());
            Assert.Equal(16, p.GetProperty("cutList").GetProperty("pieces")[1].GetProperty("dst_bar").GetInt32());
            Assert.Equal("drop −32", p.GetProperty("changes")[0].GetProperty("label").GetString());
            Assert.Equal(32, p.GetProperty("stats").GetProperty("new_bars").GetInt32());
            Assert.Equal(2, p.GetProperty("dawPlan").GetArrayLength());
            Assert.Equal(0, p.GetProperty("dawTicks").GetArrayLength());
            var r = p.GetProperty("render");
            Assert.Equal("ready", r.GetProperty("status").GetString());
            Assert.Equal(1, r.GetProperty("renderVersion").GetInt32());
            Assert.Equal(16, r.GetProperty("joinScores")[0].GetProperty("at_dst_bar").GetInt32());
        }
        finally { await Kit.CleanupAsync(f, s.UserId); }
    }

    [SkippableFact]
    public async Task PrepEdits_Renames_Store_Only_And_Boundaries_Reprep()
    {
        var q = new Kit.RecordingQueue();
        var f = Kit.Build(baseFactory, q);
        await TestDb.RequireAsync(f);
        var s = await Kit.SeedAsync(f);
        await Kit.SeedPrepAsync(f, s.VersionId);
        try
        {
            var url = $"/api/versions/{s.VersionId}/arrange/prep-edits";
            var renamed = await s.Client.PostAsJsonAsync(url, new { renames = new Dictionary<string, string> { ["C"] = "Outro" }, best = "B" });
            Assert.Equal(HttpStatusCode.OK, renamed.StatusCode);
            var dto = await renamed.Content.ReadFromJsonAsync<JsonElement>();
            Assert.Equal("ready", dto.GetProperty("status").GetString());
            Assert.Equal("Outro", dto.GetProperty("songMap").GetProperty("sections")[2].GetProperty("label").GetString());
            Assert.Empty(q.Of(DramatiqTasks.PrepareArrangement));

            await TestContract.AssertEnvelopeAsync(
                await s.Client.PostAsJsonAsync(url, new { renames = new Dictionary<string, string> { ["Z"] = "Nope" } }),
                HttpStatusCode.BadRequest, "arrange_request_invalid");
            await TestContract.AssertEnvelopeAsync(
                await s.Client.PostAsJsonAsync(url, new { grid = new { tempo = 250.0, downbeatS = 0.1 } }),
                HttpStatusCode.BadRequest, "arrange_request_invalid");
            await TestContract.AssertEnvelopeAsync(
                await s.Client.PostAsJsonAsync(url, new { boundaries = new[] { 0, 99 } }),
                HttpStatusCode.BadRequest, "arrange_request_invalid");

            var moved = await (await s.Client.PostAsJsonAsync(url, new { boundaries = new[] { 24, 16, 48 }, grid = new { tempo = 138.01, downbeatS = 0.255 } }))
                .Content.ReadFromJsonAsync<JsonElement>();
            Assert.Equal("pending", moved.GetProperty("status").GetString());
            var edits = moved.GetProperty("userEdits");
            Assert.Equal(new[] { 0, 16, 24, 48 }, edits.GetProperty("boundaries").EnumerateArray().Select(e => e.GetInt32()));
            Assert.Equal(0.255, edits.GetProperty("grid").GetProperty("downbeat_s").GetDouble());
            Assert.Equal("Outro", edits.GetProperty("renames").GetProperty("C").GetString()); // earlier edit kept
            Assert.Single(q.Of(DramatiqTasks.PrepareArrangement));

            // While re-preparing, another boundary edit is refused.
            await TestContract.AssertEnvelopeAsync(
                await s.Client.PostAsJsonAsync(url, new { boundaries = new[] { 0, 32 } }),
                HttpStatusCode.Conflict, "arrange_busy");
        }
        finally { await Kit.CleanupAsync(f, s.UserId); }
    }

    [SkippableFact]
    public async Task Another_Users_Version_Is_404_Everywhere()
    {
        var f = Kit.Build(baseFactory, new Kit.RecordingQueue());
        await TestDb.RequireAsync(f);
        var owner = await Kit.SeedAsync(f);
        var other = await Kit.SeedAsync(f);
        await Kit.SeedPrepAsync(f, owner.VersionId);
        try
        {
            var v = owner.VersionId;
            Assert.Equal(HttpStatusCode.NotFound, (await other.Client.GetAsync($"/api/versions/{v}/arrange/map")).StatusCode);
            Assert.Equal(HttpStatusCode.NotFound, (await other.Client.PostAsync($"/api/versions/{v}/arrange/prepare", null)).StatusCode);
            Assert.Equal(HttpStatusCode.NotFound, (await other.Client.GetAsync($"/api/versions/{v}/arrange")).StatusCode);
            Assert.Equal(HttpStatusCode.NotFound, (await other.Client.PostAsJsonAsync($"/api/versions/{v}/arrange/prep-edits", new { best = "A" })).StatusCode);
            Assert.Equal(HttpStatusCode.NotFound, (await other.Client.PostAsJsonAsync($"/api/versions/{v}/arrange/messages", new { content = "hi", mode = "qa" })).StatusCode);
        }
        finally { await Kit.CleanupAsync(f, owner.UserId, other.UserId); }
    }
}
