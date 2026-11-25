using System.Collections.Concurrent;
using System.Net.Http.Headers;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.AspNetCore.TestHost;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.DependencyInjection.Extensions;
using Spectr.Bff.Services;
using Spectr.Data;
using Spectr.Data.Entities;

namespace Spectr.Bff.Tests;

/// <summary>
/// Shared fixtures for the SPECTR Arrange endpoint tests. The flag is driven
/// through the `Arrange:Enabled` config override (never the shared DB row), and
/// the Arranger price is pinned to 3 credits.
/// </summary>
internal static class ArrangeTestKit
{
    public const int Price = 3;

    public const string SongMapJson = """
        {"prep_version":1,
         "song":{"tempo":138.0,"downbeat_s":0.25,"bars":64,"bar_s":1.73913,"seconds":111.55,"key":"A min",
                 "genre":"trance","is_trance":true,"kick_agreement":0.9,"cycle_bars":8,"cycle_source":"detected",
                 "unit_bars":8,"cut_mode":"full","capability":"mix_only","stem_count":0,"track_count":0,"edit_scope":"sections"},
         "sections":[
           {"id":"A","label":"A","kind_guess":"intro","start_bar":0,"bars":16,"energy":0.3,"drums":0.6,"lufs":-14.0,"alike":[],"best":false,"locked":false},
           {"id":"B","label":"B","kind_guess":"drop","start_bar":16,"bars":32,"energy":0.9,"drums":0.9,"lufs":-8.0,"alike":[],"best":false,"locked":false},
           {"id":"C","label":"C","kind_guess":"outro","start_bar":48,"bars":16,"energy":0.3,"drums":0.6,"lufs":-14.0,"alike":[],"best":false,"locked":false}],
         "energy_bars":[],"harmonic_bars":[],
         "boundaries":{"used":"novelty","novelty":[0,16,48],"loudness":[0],"user":null},
         "checks":[],"version_diff":[]}
        """;

    // A + C (B removed): two pieces, one join at bar 16.
    public const string CutListJson = """
        {"pieces":[{"section":"A","src_bar":0,"bars":16,"dst_bar":0},{"section":"C","src_bar":48,"bars":16,"dst_bar":16}],
         "joins":[{"at_dst_bar":16,"crossfade_ms":20,"tail_beats":1.0,"tail_gain_db":-3.0,"reverse_swell":false}],
         "total_bars":32,"seconds":55.65}
        """;

    public const string DawPlanJson = """[{"n":1,"text":"Delete B (bars 17–48)"},{"n":2,"text":"Check the join at bar 17"}]""";

    public sealed class RecordingQueue : IJobQueue
    {
        public readonly ConcurrentQueue<(string Task, object[] Args, string Queue)> Calls = new();
        public bool Throw { get; set; }

        public Task EnqueueAsync(string t, object[] a, CancellationToken ct = default) => EnqueueAsync(t, a, DramatiqQueues.Default, ct);

        public Task EnqueueAsync(string t, object[] a, string q, CancellationToken ct = default)
        {
            if (t == DramatiqTasks.SendEmail) return Task.CompletedTask; // registration noise
            if (Throw) throw new InvalidOperationException("redis down (test double)");
            Calls.Enqueue((t, a, q));
            return Task.CompletedTask;
        }

        public Task EnqueueDelayedAsync(string t, object[] a, string q, TimeSpan d, CancellationToken ct = default)
            => EnqueueAsync(t, a, q, ct);

        public List<(string Task, object[] Args, string Queue)> Of(string task) => Calls.Where(c => c.Task == task).ToList();
    }

    public static WebApplicationFactory<Program> Build(
        WebApplicationFactory<Program> baseFactory, RecordingQueue queue, string enabled = "true") =>
        baseFactory.WithWebHostBuilder(b =>
        {
            b.UseSetting("Arrange:Enabled", enabled);
            b.UseSetting("Credits:Prices:Arrange", Price.ToString());
            b.ConfigureTestServices(s =>
            {
                s.RemoveAll(typeof(IJobQueue));
                s.AddSingleton<IJobQueue>(queue);
            });
        });

    public sealed record Seeded(HttpClient Client, Guid UserId, Guid SongId, Guid VersionId, string Token);

    /// <summary>A registered user with one version; optionally analyzed and/or credit-funded.</summary>
    public static async Task<Seeded> SeedAsync(
        WebApplicationFactory<Program> f, bool analyzed = true, int grant = 0)
    {
        var client = f.CreateClient();
        var (uid, token) = await TestAuth.RegisterAsync(client);
        client.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", token);
        var (songId, versionId) = await TestSeed.SongWithVersionAsync(f, uid);
        if (analyzed)
        {
            using var scope = f.Services.CreateScope();
            var db = scope.ServiceProvider.GetRequiredService<AppDbContext>();
            var jobId = Guid.NewGuid();
            db.AnalysisJobs.Add(new AnalysisJob { Id = jobId, UserId = uid, VersionId = versionId, Status = "complete", Tier = "credits" });
            db.Analyses.Add(new Analysis { Id = Guid.NewGuid(), JobId = jobId, UserId = uid, VersionId = versionId, FinalJson = "{}" });
            await db.SaveChangesAsync();
        }
        if (grant > 0) await TestCredits.GrantAsync(f, uid, grant);
        return new Seeded(client, uid, songId, versionId, token);
    }

    public static async Task<ArrangePrep> SeedPrepAsync(
        WebApplicationFactory<Program> f, Guid versionId, string status = "ready", string userEdits = "{}")
    {
        using var scope = f.Services.CreateScope();
        var db = scope.ServiceProvider.GetRequiredService<AppDbContext>();
        var prep = new ArrangePrep
        {
            SongVersionId = versionId,
            Status = status,
            PrepVersion = status == "ready" ? 1 : 0,
            SongMap = status == "ready" ? SongMapJson : null,
            UserEdits = userEdits,
        };
        db.ArrangePreps.Add(prep);
        await db.SaveChangesAsync();
        return prep;
    }

    /// <summary>A ready arrangement proposal (cut list + DAW plan), optionally with a ready render row.</summary>
    public static async Task<(Guid ArrangementId, Guid ProposalId)> SeedProposalAsync(
        WebApplicationFactory<Program> f, Guid versionId, Guid userId, string? renderKey = null, string status = "ready")
    {
        using var scope = f.Services.CreateScope();
        var db = scope.ServiceProvider.GetRequiredService<AppDbContext>();
        var arrangement = await db.Arrangements.FirstOrDefaultAsync(a => a.SongVersionId == versionId);
        if (arrangement is null)
        {
            arrangement = new Arrangement { SongVersionId = versionId, UserId = userId };
            db.Arrangements.Add(arrangement);
        }
        var p = new ArrangeProposal
        {
            ArrangementId = arrangement.Id,
            Ordinal = 1,
            Source = "arranger",
            Summary = "Drop removed",
            Order = """[{"section":"A","offset":0,"bars":16},{"section":"C","offset":0,"bars":16}]""",
            CutList = CutListJson,
            Reasons = """[{"label":"drop −32","reason":"test"}]""",
            Stats = """{"old_bars":64,"new_bars":32,"old_seconds":111.55,"new_seconds":55.65,"sections_changed":1}""",
            DawPlan = DawPlanJson,
            Status = status,
        };
        db.ArrangeProposals.Add(p);
        if (renderKey is not null)
            db.ArrangeRenders.Add(new ArrangeRender
            {
                ProposalId = p.Id, StorageKey = renderKey, RenderVersion = 1, Status = "ready", Seconds = 55.65,
                JoinScores = """[{"index":0,"at_dst_bar":16,"raw":0.4,"baseline":0.1,"excess":0.3,"abrupt":false,"level_db":1.0,"centroid_oct":0.1,"low_db":0.5}]""",
            });
        await db.SaveChangesAsync();
        return (arrangement.Id, p.Id);
    }

    public static async Task<int> BalanceAsync(WebApplicationFactory<Program> f, Guid uid)
    {
        using var scope = f.Services.CreateScope();
        return await scope.ServiceProvider.GetRequiredService<CreditLedgerService>().GetBalanceAsync(uid, CancellationToken.None);
    }

    public static async Task<T> WithDbAsync<T>(WebApplicationFactory<Program> f, Func<AppDbContext, Task<T>> fn)
    {
        using var scope = f.Services.CreateScope();
        return await fn(scope.ServiceProvider.GetRequiredService<AppDbContext>());
    }

    /// <summary>Deletes the user's rows; arrange_* rows cascade from song_versions.</summary>
    public static async Task CleanupAsync(WebApplicationFactory<Program> f, params Guid[] userIds)
    {
        using var scope = f.Services.CreateScope();
        var db = scope.ServiceProvider.GetRequiredService<AppDbContext>();
        await TestAuth.AllowPurgeAsync(db);
        foreach (var userId in userIds)
        {
            await db.CreditLedger.Where(e => e.UserId == userId).ExecuteDeleteAsync();
            await db.UsageEvents.Where(e => e.UserId == userId).ExecuteDeleteAsync();
            await db.Analyses.Where(a => a.UserId == userId).ExecuteDeleteAsync();
            await db.AnalysisJobs.Where(j => j.UserId == userId).ExecuteDeleteAsync();
            var songIds = await db.Songs.Where(s => s.UserId == userId).Select(s => s.Id).ToListAsync();
            await db.SongVersions.Where(v => songIds.Contains(v.SongId)).ExecuteDeleteAsync();
            await db.Songs.Where(s => s.UserId == userId).ExecuteDeleteAsync();
            await db.Users.Where(u => u.Id == userId).ExecuteDeleteAsync();
        }
    }
}
