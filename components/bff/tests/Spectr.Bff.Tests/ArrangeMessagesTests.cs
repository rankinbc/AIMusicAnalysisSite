using System.Net;
using System.Net.Http.Json;
using System.Text.Json;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.EntityFrameworkCore;
using Spectr.Bff.Services;
using Xunit;
using Kit = Spectr.Bff.Tests.ArrangeTestKit;

namespace Spectr.Bff.Tests;

// SPECTR Arrange — Arranger chat, cancel, keep, manual edits, join re-render
// (PRP Task C4). Credits are pinned ON for the suite (TestProcessBaseline).
public sealed class ArrangeMessagesTests(WebApplicationFactory<Program> baseFactory)
    : IClassFixture<WebApplicationFactory<Program>>
{
    private static string Msgs(Guid v) => $"/api/versions/{v}/arrange/messages";

    [SkippableFact]
    public async Task Flag_Off_403_And_Not_Ready_409()
    {
        var off = Kit.Build(baseFactory, new Kit.RecordingQueue(), enabled: "false");
        await TestDb.RequireAsync(off);
        var s = await Kit.SeedAsync(off, grant: 20);
        try
        {
            await TestContract.AssertEnvelopeAsync(
                await s.Client.PostAsJsonAsync(Msgs(s.VersionId), new { content = "DJ intro", mode = "qa" }),
                HttpStatusCode.Forbidden, "arrange_disabled");

            var on = Kit.Build(baseFactory, new Kit.RecordingQueue());
            var c = on.CreateClient();
            c.DefaultRequestHeaders.Authorization = s.Client.DefaultRequestHeaders.Authorization;
            await TestContract.AssertEnvelopeAsync(
                await c.PostAsJsonAsync(Msgs(s.VersionId), new { content = "DJ intro", mode = "qa" }),
                HttpStatusCode.Conflict, "arrange_not_ready");
            Assert.Equal(20, await Kit.BalanceAsync(off, s.UserId));
        }
        finally { await Kit.CleanupAsync(off, s.UserId); }
    }

    [SkippableFact]
    public async Task Send_Charges_Once_Writes_Rows_And_Enqueues_RunArranger_On_Ai()
    {
        var q = new Kit.RecordingQueue();
        var f = Kit.Build(baseFactory, q);
        await TestDb.RequireAsync(f);
        var s = await Kit.SeedAsync(f, grant: 20);
        await Kit.SeedPrepAsync(f, s.VersionId);
        try
        {
            var resp = await s.Client.PostAsJsonAsync(Msgs(s.VersionId), new { content = "  Longer DJ intro  ", mode = "teach" });
            Assert.Equal(HttpStatusCode.Accepted, resp.StatusCode);
            var body = await resp.Content.ReadFromJsonAsync<JsonElement>();
            var assistantId = body.GetProperty("messageId").GetGuid();
            var userMsgId = body.GetProperty("userMessageId").GetGuid();

            var calls = q.Of(DramatiqTasks.RunArranger);
            Assert.Single(calls);
            Assert.Equal(DramatiqQueues.Ai, calls[0].Queue);
            Assert.Equal(new object[] { assistantId.ToString() }, calls[0].Args);
            Assert.Equal(20 - Kit.Price, await Kit.BalanceAsync(f, s.UserId));

            // A second send while the first is pending is refused — no second charge.
            await TestContract.AssertEnvelopeAsync(
                await s.Client.PostAsJsonAsync(Msgs(s.VersionId), new { content = "again", mode = "qa" }),
                HttpStatusCode.Conflict, "arrange_busy");
            Assert.Equal(20 - Kit.Price, await Kit.BalanceAsync(f, s.UserId));

            var session = await s.Client.GetFromJsonAsync<JsonElement>($"/api/versions/{s.VersionId}/arrange");
            var msgs = session.GetProperty("messages");
            Assert.Equal(2, msgs.GetArrayLength());
            Assert.Equal("user", msgs[0].GetProperty("role").GetString());
            Assert.Equal("Longer DJ intro", msgs[0].GetProperty("content").GetString());
            Assert.Equal("teach", msgs[0].GetProperty("mode").GetString());
            Assert.Equal("complete", msgs[0].GetProperty("status").GetString());
            Assert.Equal(assistantId, msgs[1].GetProperty("id").GetGuid());
            Assert.Equal("pending", msgs[1].GetProperty("status").GetString());

            var meter = await Kit.WithDbAsync(f, db => db.UsageEvents
                .Where(e => e.UserId == s.UserId && e.EventType == "arrange_message").Select(e => e.Reference).ToListAsync());
            Assert.Equal(new[] { userMsgId.ToString() }, meter);
            var keys = await Kit.WithDbAsync(f, db => db.CreditLedger
                .Where(e => e.UserId == s.UserId && e.Reason == "spend").Select(e => e.IdempotencyKey).ToListAsync());
            Assert.Equal(new[] { $"spend:arrange:{userMsgId}" }, keys);
        }
        finally { await Kit.CleanupAsync(f, s.UserId); }
    }

    [SkippableFact]
    public async Task Validation_And_Insufficient_Credits()
    {
        var q = new Kit.RecordingQueue();
        var f = Kit.Build(baseFactory, q);
        await TestDb.RequireAsync(f);
        var s = await Kit.SeedAsync(f, grant: 2);
        await Kit.SeedPrepAsync(f, s.VersionId);
        try
        {
            await TestContract.AssertEnvelopeAsync(
                await s.Client.PostAsJsonAsync(Msgs(s.VersionId), new { content = "x", mode = "loud" }),
                HttpStatusCode.BadRequest, "arrange_message_invalid");
            await TestContract.AssertEnvelopeAsync(
                await s.Client.PostAsJsonAsync(Msgs(s.VersionId), new { content = new string('a', 1001), mode = "qa" }),
                HttpStatusCode.BadRequest, "arrange_message_invalid");
            await TestContract.AssertEnvelopeAsync(
                await s.Client.PostAsJsonAsync(Msgs(s.VersionId), new { content = "   ", mode = "qa" }),
                HttpStatusCode.BadRequest, "arrange_message_invalid");
            await TestContract.AssertEnvelopeAsync(
                await s.Client.PostAsJsonAsync(Msgs(s.VersionId), new { content = "ok", mode = "qa" }),
                HttpStatusCode.PaymentRequired, "insufficient_credits");
            Assert.Empty(q.Of(DramatiqTasks.RunArranger));
            Assert.Equal(0, await Kit.WithDbAsync(f, db => db.ArrangeMessages.CountAsync(m =>
                db.Arrangements.Any(a => a.Id == m.ArrangementId && a.SongVersionId == s.VersionId))));
        }
        finally { await Kit.CleanupAsync(f, s.UserId); }
    }

    [SkippableFact]
    public async Task Enqueue_Failure_Refunds_And_Fails_The_Assistant_Row()
    {
        var q = new Kit.RecordingQueue { Throw = true };
        var f = Kit.Build(baseFactory, q);
        await TestDb.RequireAsync(f);
        var s = await Kit.SeedAsync(f, grant: 20);
        await Kit.SeedPrepAsync(f, s.VersionId);
        try
        {
            await TestContract.AssertEnvelopeAsync(
                await s.Client.PostAsJsonAsync(Msgs(s.VersionId), new { content = "Radio edit", mode = "qa" }),
                HttpStatusCode.ServiceUnavailable, "arrange_queue_unavailable");
            Assert.Equal(20, await Kit.BalanceAsync(f, s.UserId));
            var statuses = await Kit.WithDbAsync(f, db => db.ArrangeMessages
                .Where(m => db.Arrangements.Any(a => a.Id == m.ArrangementId && a.SongVersionId == s.VersionId))
                .OrderBy(m => m.CreatedAt).Select(m => m.Status).ToListAsync());
            Assert.Equal(new[] { "complete", "failed" }, statuses);
        }
        finally { await Kit.CleanupAsync(f, s.UserId); }
    }

    [SkippableFact]
    public async Task Cancel_Refunds_And_Is_Idempotent()
    {
        var f = Kit.Build(baseFactory, new Kit.RecordingQueue());
        await TestDb.RequireAsync(f);
        var s = await Kit.SeedAsync(f, grant: 20);
        await Kit.SeedPrepAsync(f, s.VersionId);
        var other = await Kit.SeedAsync(f);
        try
        {
            var body = await (await s.Client.PostAsJsonAsync(Msgs(s.VersionId), new { content = "Tighten", mode = "concise" }))
                .Content.ReadFromJsonAsync<JsonElement>();
            var id = body.GetProperty("messageId").GetGuid();
            Assert.Equal(20 - Kit.Price, await Kit.BalanceAsync(f, s.UserId));

            Assert.Equal(HttpStatusCode.NotFound, (await other.Client.PostAsync($"/api/arrange/messages/{id}/cancel", null)).StatusCode);
            Assert.Equal(HttpStatusCode.NoContent, (await s.Client.PostAsync($"/api/arrange/messages/{id}/cancel", null)).StatusCode);
            Assert.Equal(HttpStatusCode.NoContent, (await s.Client.PostAsync($"/api/arrange/messages/{id}/cancel", null)).StatusCode);
            Assert.Equal(20, await Kit.BalanceAsync(f, s.UserId));
            Assert.Equal("cancelled", await Kit.WithDbAsync(f, db => db.ArrangeMessages.Where(m => m.Id == id).Select(m => m.Status).SingleAsync()));

            // Cancelled frees the session for the next message.
            Assert.Equal(HttpStatusCode.Accepted,
                (await s.Client.PostAsJsonAsync(Msgs(s.VersionId), new { content = "Tighten more", mode = "qa" })).StatusCode);
        }
        finally { await Kit.CleanupAsync(f, s.UserId, other.UserId); }
    }

    [SkippableFact]
    public async Task Keep_Edits_And_Joins()
    {
        var q = new Kit.RecordingQueue();
        var f = Kit.Build(baseFactory, q);
        await TestDb.RequireAsync(f);
        var s = await Kit.SeedAsync(f);
        await Kit.SeedPrepAsync(f, s.VersionId);
        var (arrangementId, pid) = await Kit.SeedProposalAsync(f, s.VersionId, s.UserId, renderKey: "audio/arrange/x/r1.flac");
        var other = await Kit.SeedAsync(f);
        try
        {
            Assert.Equal(HttpStatusCode.NoContent, (await s.Client.PostAsync($"/api/arrange/proposals/{pid}/keep", null)).StatusCode);
            Assert.Equal(pid, await Kit.WithDbAsync(f, db => db.Arrangements.Where(a => a.Id == arrangementId).Select(a => a.KeptProposalId).SingleAsync()));

            // Manual edit → a NEW user_edit proposal, parent = pid, rendered on `arrange`.
            var order = new object[] { new { section = "C", offset = 0, bars = 16 }, new { section = "A", offset = 0, bars = 16 } };
            var edit = await s.Client.PostAsJsonAsync($"/api/arrange/proposals/{pid}/edits", new { order });
            Assert.Equal(HttpStatusCode.Accepted, edit.StatusCode);
            var newId = (await edit.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("proposalId").GetGuid();
            var created = await Kit.WithDbAsync(f, db => db.ArrangeProposals.SingleAsync(p => p.Id == newId));
            Assert.Equal(("user_edit", pid, 2, "pending"), (created.Source, created.ParentId!.Value, created.Ordinal, created.Status));
            using (var stored = JsonDocument.Parse(created.Order))
                Assert.Equal("C", stored.RootElement[0].GetProperty("section").GetString());
            var render = q.Of(DramatiqTasks.RenderArrangement);
            Assert.Single(render);
            Assert.Equal(DramatiqQueues.Arrange, render[0].Queue);
            Assert.Equal(new object[] { newId.ToString() }, render[0].Args);

            await TestContract.AssertEnvelopeAsync(
                await s.Client.PostAsJsonAsync($"/api/arrange/proposals/{pid}/edits", new { order = Array.Empty<object>() }),
                HttpStatusCode.BadRequest, "arrange_request_invalid");

            // Join re-render: same proposal, settings forwarded in snake_case, no AI.
            var join = await s.Client.PostAsJsonAsync($"/api/arrange/proposals/{pid}/joins",
                new { joinIndex = 0, settings = new { crossfadeMs = 30.0, reverseSwell = true } });
            Assert.Equal(HttpStatusCode.Accepted, join.StatusCode);
            var rerender = q.Of(DramatiqTasks.RenderArrangement)[1];
            Assert.Equal(pid.ToString(), rerender.Args[0]);
            Assert.Equal(0, rerender.Args[1]);
            var settings = Assert.IsType<Dictionary<string, object>>(rerender.Args[2]);
            Assert.Equal(30.0, settings["crossfade_ms"]);
            Assert.Equal(true, settings["reverse_swell"]);
            Assert.Equal("pending", await Kit.WithDbAsync(f, db => db.ArrangeProposals.Where(p => p.Id == pid).Select(p => p.Status).SingleAsync()));

            await TestContract.AssertEnvelopeAsync(
                await s.Client.PostAsJsonAsync($"/api/arrange/proposals/{pid}/joins", new { joinIndex = 0, settings = new { tailBeats = 1.0 } }),
                HttpStatusCode.Conflict, "arrange_busy");
            Assert.Empty(q.Of(DramatiqTasks.RunArranger));

            // IDOR: another user's proposal is a plain 404.
            Assert.Equal(HttpStatusCode.NotFound, (await other.Client.PostAsync($"/api/arrange/proposals/{pid}/keep", null)).StatusCode);
            Assert.Equal(HttpStatusCode.NotFound, (await other.Client.PostAsJsonAsync($"/api/arrange/proposals/{pid}/edits", new { order })).StatusCode);
            Assert.Equal(HttpStatusCode.NotFound, (await other.Client.PostAsJsonAsync($"/api/arrange/proposals/{pid}/joins", new { joinIndex = 0, settings = new { tailBeats = 1.0 } })).StatusCode);
        }
        finally { await Kit.CleanupAsync(f, s.UserId, other.UserId); }
    }
}
