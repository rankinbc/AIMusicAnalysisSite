using System.Net;
using System.Net.Http.Headers;
using System.Net.Http.Json;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.DependencyInjection;
using Spectr.Bff.Services;
using Xunit;
using Kit = Spectr.Bff.Tests.ArrangeTestKit;

namespace Spectr.Bff.Tests;

// SPECTR Arrange — proposal audio, Take-to-DAW exports, ticks, and render
// object cleanup on version/song deletion (PRP Task C4).
public sealed class ArrangeMediaTests(WebApplicationFactory<Program> baseFactory)
    : IClassFixture<WebApplicationFactory<Program>>
{
    private static async Task<string> WriteRenderAsync(WebApplicationFactory<Program> f, int bytes = 64)
    {
        var key = $"audio/arrange/test-{Guid.NewGuid():N}/r1.flac";
        using var scope = f.Services.CreateScope();
        await scope.ServiceProvider.GetRequiredService<IFileStorage>()
            .WriteAsync(key, new MemoryStream(Enumerable.Range(0, bytes).Select(i => (byte)i).ToArray()), "audio/flac");
        return key;
    }

    private static async Task<bool> ExistsAsync(WebApplicationFactory<Program> f, string key)
    {
        using var scope = f.Services.CreateScope();
        return await scope.ServiceProvider.GetRequiredService<IFileStorage>().ExistsAsync(key);
    }

    private static async Task DeleteQuietlyAsync(WebApplicationFactory<Program> f, string key)
    {
        using var scope = f.Services.CreateScope();
        try { await scope.ServiceProvider.GetRequiredService<IFileStorage>().DeleteAsync(key); } catch { /* gone */ }
    }

    [SkippableFact]
    public async Task Audio_404_Without_A_Render_Then_Streams_With_Range_And_Query_Token()
    {
        var f = Kit.Build(baseFactory, new Kit.RecordingQueue());
        await TestDb.RequireAsync(f);
        var s = await Kit.SeedAsync(f);
        await Kit.SeedPrepAsync(f, s.VersionId);
        var (_, bare) = await Kit.SeedProposalAsync(f, s.VersionId, s.UserId);
        var key = await WriteRenderAsync(f);
        var other = await Kit.SeedAsync(f);
        Guid pid;
        using (var scope = f.Services.CreateScope())
        {
            var db = scope.ServiceProvider.GetRequiredService<Spectr.Data.AppDbContext>();
            var arrangementId = await db.Arrangements.Where(a => a.SongVersionId == s.VersionId).Select(a => a.Id).SingleAsync();
            var p = new Spectr.Data.Entities.ArrangeProposal
            {
                ArrangementId = arrangementId, Ordinal = 2, Source = "arranger", Status = "ready", CutList = Kit.CutListJson,
            };
            db.ArrangeProposals.Add(p);
            db.ArrangeRenders.Add(new Spectr.Data.Entities.ArrangeRender { ProposalId = p.Id, StorageKey = key, RenderVersion = 1, Status = "ready" });
            await db.SaveChangesAsync();
            pid = p.Id;
        }
        try
        {
            Assert.Equal(HttpStatusCode.NotFound, (await s.Client.GetAsync($"/api/arrange/proposals/{bare}/audio")).StatusCode);

            var full = await s.Client.GetAsync($"/api/arrange/proposals/{pid}/audio");
            Assert.Equal(HttpStatusCode.OK, full.StatusCode);
            Assert.Equal("audio/flac", full.Content.Headers.ContentType!.MediaType);
            Assert.Equal(64, (await full.Content.ReadAsByteArrayAsync()).Length);

            var ranged = new HttpRequestMessage(HttpMethod.Get, $"/api/arrange/proposals/{pid}/audio");
            ranged.Headers.Range = new RangeHeaderValue(0, 9);
            var part = await s.Client.SendAsync(ranged);
            Assert.Equal(HttpStatusCode.PartialContent, part.StatusCode);
            Assert.Equal(10, (await part.Content.ReadAsByteArrayAsync()).Length);

            // <audio src> can't set headers — ?t= is accepted on this /audio route.
            var anon = f.CreateClient();
            Assert.Equal(HttpStatusCode.OK, (await anon.GetAsync($"/api/arrange/proposals/{pid}/audio?t={s.Token}")).StatusCode);
            Assert.Equal(HttpStatusCode.Unauthorized, (await anon.GetAsync($"/api/arrange/proposals/{pid}/daw-plan?t={s.Token}")).StatusCode);

            Assert.Equal(HttpStatusCode.NotFound, (await other.Client.GetAsync($"/api/arrange/proposals/{pid}/audio")).StatusCode);
        }
        finally
        {
            await DeleteQuietlyAsync(f, key);
            await Kit.CleanupAsync(f, s.UserId, other.UserId);
        }
    }

    [SkippableFact]
    public async Task DawPlan_And_Section_List_Exports()
    {
        var f = Kit.Build(baseFactory, new Kit.RecordingQueue(), enabled: "false"); // exports are not flag-gated
        await TestDb.RequireAsync(f);
        var s = await Kit.SeedAsync(f);
        await Kit.SeedPrepAsync(f, s.VersionId, userEdits: """{"renames":{"C":"Outro"}}""");
        var (_, pid) = await Kit.SeedProposalAsync(f, s.VersionId, s.UserId);
        var other = await Kit.SeedAsync(f);
        try
        {
            var md = await s.Client.GetAsync($"/api/arrange/proposals/{pid}/daw-plan?format=md");
            Assert.Equal(HttpStatusCode.OK, md.StatusCode);
            Assert.Equal("text/markdown", md.Content.Headers.ContentType!.MediaType);
            Assert.Equal("attachment", md.Content.Headers.ContentDisposition!.DispositionType);
            Assert.Matches(@"^arrange-test-track-[0-9a-f]+-p1\.md$", md.Content.Headers.ContentDisposition.FileName!.Trim('"'));
            var mdText = await md.Content.ReadAsStringAsync();
            Assert.StartsWith("# Test Track ", mdText);
            Assert.Contains("— Proposal 1\n\n0:55 · 32 bars\n\n1. Delete B (bars 17–48)\n2. Check the join at bar 17\n", mdText);

            var txt = await (await s.Client.GetAsync($"/api/arrange/proposals/{pid}/daw-plan?format=txt")).Content.ReadAsStringAsync();
            Assert.StartsWith("Test Track ", txt);
            Assert.DoesNotContain("#", txt);
            Assert.Contains("0:55 · 32 bars\n\n1. Delete B (bars 17–48)\n", txt);

            await TestContract.AssertEnvelopeAsync(
                await s.Client.GetAsync($"/api/arrange/proposals/{pid}/daw-plan?format=pdf"),
                HttpStatusCode.BadRequest, "arrange_request_invalid");

            var list = await s.Client.GetAsync($"/api/arrange/proposals/{pid}/sections.txt");
            Assert.Equal(HttpStatusCode.OK, list.StatusCode);
            // bar 17 = dst_bar 16 → 16 × 1.73913 s = 27.8 s → 0:27; label from the rename overlay.
            Assert.Equal("1\tA\t0:00\n17\tOutro\t0:27\n", await list.Content.ReadAsStringAsync());

            Assert.Equal(HttpStatusCode.NotFound, (await other.Client.GetAsync($"/api/arrange/proposals/{pid}/daw-plan")).StatusCode);
            Assert.Equal(HttpStatusCode.NotFound, (await other.Client.GetAsync($"/api/arrange/proposals/{pid}/sections.txt")).StatusCode);
        }
        finally { await Kit.CleanupAsync(f, s.UserId, other.UserId); }
    }

    [SkippableFact]
    public async Task Ticks_Persist_And_Are_Validated_Against_The_Plan()
    {
        var f = Kit.Build(baseFactory, new Kit.RecordingQueue());
        await TestDb.RequireAsync(f);
        var s = await Kit.SeedAsync(f);
        await Kit.SeedPrepAsync(f, s.VersionId);
        var (_, pid) = await Kit.SeedProposalAsync(f, s.VersionId, s.UserId);
        var other = await Kit.SeedAsync(f);
        try
        {
            var url = $"/api/arrange/proposals/{pid}/ticks";
            Assert.Equal(HttpStatusCode.NoContent, (await s.Client.PatchAsJsonAsync(url, new { ticks = new[] { 2, 1, 2 } })).StatusCode);
            Assert.Equal(new[] { 1, 2 }, await Kit.WithDbAsync(f, db => db.ArrangeProposals.Where(p => p.Id == pid).Select(p => p.DawTicks).SingleAsync()));

            var session = await s.Client.GetFromJsonAsync<System.Text.Json.JsonElement>($"/api/versions/{s.VersionId}/arrange");
            Assert.Equal(2, session.GetProperty("proposals")[0].GetProperty("dawTicks").GetArrayLength());

            await TestContract.AssertEnvelopeAsync(
                await s.Client.PatchAsJsonAsync(url, new { ticks = new[] { 3 } }), HttpStatusCode.BadRequest, "arrange_request_invalid");
            Assert.Equal(HttpStatusCode.NotFound, (await other.Client.PatchAsJsonAsync(url, new { ticks = new[] { 1 } })).StatusCode);
        }
        finally { await Kit.CleanupAsync(f, s.UserId, other.UserId); }
    }

    [SkippableFact]
    public async Task Deleting_A_Version_Removes_Its_Render_Objects_And_Rows()
    {
        var f = Kit.Build(baseFactory, new Kit.RecordingQueue());
        await TestDb.RequireAsync(f);
        var s = await Kit.SeedAsync(f);
        await Kit.SeedPrepAsync(f, s.VersionId);
        var key = await WriteRenderAsync(f);
        var (arrangementId, _) = await Kit.SeedProposalAsync(f, s.VersionId, s.UserId, renderKey: key);
        try
        {
            Assert.True(await ExistsAsync(f, key));
            Assert.Equal(HttpStatusCode.NoContent, (await s.Client.DeleteAsync($"/api/versions/{s.VersionId}")).StatusCode);
            Assert.False(await ExistsAsync(f, key));
            Assert.False(await Kit.WithDbAsync(f, db => db.Arrangements.AnyAsync(a => a.Id == arrangementId)));
            Assert.False(await Kit.WithDbAsync(f, db => db.ArrangePreps.AnyAsync(p => p.SongVersionId == s.VersionId)));
        }
        finally
        {
            await DeleteQuietlyAsync(f, key);
            await Kit.CleanupAsync(f, s.UserId);
        }
    }

    [SkippableFact]
    public async Task Hard_Deleting_A_Song_Removes_Its_Render_Objects()
    {
        var f = Kit.Build(baseFactory, new Kit.RecordingQueue());
        await TestDb.RequireAsync(f);
        var s = await Kit.SeedAsync(f);
        await Kit.SeedPrepAsync(f, s.VersionId);
        var key = await WriteRenderAsync(f);
        await Kit.SeedProposalAsync(f, s.VersionId, s.UserId, renderKey: key);
        try
        {
            Assert.Equal(HttpStatusCode.NoContent, (await s.Client.DeleteAsync($"/api/songs/{s.SongId}/permanent")).StatusCode);
            Assert.False(await ExistsAsync(f, key));
            Assert.False(await Kit.WithDbAsync(f, db => db.Arrangements.AnyAsync(a => a.SongVersionId == s.VersionId)));
        }
        finally
        {
            await DeleteQuietlyAsync(f, key);
            await Kit.CleanupAsync(f, s.UserId);
        }
    }
}
