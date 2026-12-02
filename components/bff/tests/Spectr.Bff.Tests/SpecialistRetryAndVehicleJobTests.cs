using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.AspNetCore.TestHost;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.DependencyInjection.Extensions;
using Spectr.Bff.DTOs;
using Spectr.Bff.Services;
using Spectr.Data;
using Spectr.Data.Entities;
using System.Net;
using System.Net.Http.Headers;
using System.Net.Http.Json;
using Xunit;

namespace Spectr.Bff.Tests;

// PRPs/structure-detection-background-ux:
//  * Task C step 6 — a FAILED specialist can be retried (`?retry=true`); a
//    specialist that produced real verdicts cannot, and a plain POST never
//    re-runs a failed one (the frontend's auto-run must not loop on it).
//  * Task A step 5 — progress-vehicle job rows (structure detection, per-phase
//    re-run) are not analyses and stay out of the reports/jobs lists.
public sealed class SpecialistRetryAndVehicleJobTests(WebApplicationFactory<Program> baseFactory)
    : IClassFixture<WebApplicationFactory<Program>>
{
    private readonly ArrangeTestKit.RecordingQueue queue = new();

    private WebApplicationFactory<Program> Factory => baseFactory.WithWebHostBuilder(b =>
        b.ConfigureTestServices(s =>
        {
            s.RemoveAll(typeof(IJobQueue));
            s.AddSingleton<IJobQueue>(queue);
        }));

    private sealed record Seed(HttpClient C, Guid Uid, Guid JobId, Guid AnalysisId, Guid VersionId);

    private static async Task<Seed> SeedAsync(WebApplicationFactory<Program> f)
    {
        var client = f.CreateClient();
        var (uid, token) = await TestAuth.RegisterAsync(client);
        client.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", token);
        using var scope = f.Services.CreateScope();
        var db = scope.ServiceProvider.GetRequiredService<AppDbContext>();
        var song = new Song { Id = Guid.NewGuid(), UserId = uid, Name = "Vehicle Test" };
        var version = new SongVersion
        {
            Id = Guid.NewGuid(), SongId = song.Id, VersionNumber = 1, FilePath = "audio/x/source.wav",
        };
        var jobId = Guid.NewGuid();
        var analysisId = Guid.NewGuid();
        db.Songs.Add(song);
        db.SongVersions.Add(version);
        db.AnalysisJobs.Add(new AnalysisJob
        {
            Id = jobId, UserId = uid, VersionId = version.Id, Status = "complete", Tier = "free",
        });
        db.Analyses.Add(new Analysis
        {
            Id = analysisId, JobId = jobId, UserId = uid, VersionId = version.Id, FinalJson = "{}",
            RoutingPlan = "{\"specialists_to_run\":[{\"name\":\"low_end\",\"priority\":1,\"focus\":\"x\"}],\"skip\":[],\"rationale\":\"r\",\"estimated_total_tokens\":1}",
        });
        await db.SaveChangesAsync();
        return new Seed(client, uid, jobId, analysisId, version.Id);
    }

    private static async Task CleanupAsync(WebApplicationFactory<Program> f, Guid userId)
    {
        using var scope = f.Services.CreateScope();
        var db = scope.ServiceProvider.GetRequiredService<AppDbContext>();
        await TestAuth.AllowPurgeAsync(db);
        var analysisIds = await db.Analyses.Where(a => a.UserId == userId).Select(a => a.Id).ToListAsync();
        await db.Verdicts.Where(v => analysisIds.Contains(v.AnalysisId)).ExecuteDeleteAsync();
        await db.CreditLedger.Where(e => e.UserId == userId).ExecuteDeleteAsync();
        await db.UsageEvents.Where(e => e.UserId == userId).ExecuteDeleteAsync();
        await db.Analyses.Where(a => a.UserId == userId).ExecuteDeleteAsync();
        await db.AnalysisJobs.Where(j => j.UserId == userId).ExecuteDeleteAsync();
        await db.Songs.Where(s => s.UserId == userId).ExecuteDeleteAsync();
        await db.Users.Where(u => u.Id == userId).ExecuteDeleteAsync();
    }

    private static async Task AddVerdictAsync(WebApplicationFactory<Program> f, Verdict v)
    {
        using var scope = f.Services.CreateScope();
        var db = scope.ServiceProvider.GetRequiredService<AppDbContext>();
        db.Verdicts.Add(v);
        await db.SaveChangesAsync();
    }

    private static async Task<List<string>> HeadlinesAsync(WebApplicationFactory<Program> f, Guid analysisId, string slug)
    {
        using var scope = f.Services.CreateScope();
        var db = scope.ServiceProvider.GetRequiredService<AppDbContext>();
        return await db.Verdicts.Where(v => v.AnalysisId == analysisId && v.Specialist == slug)
            .Select(v => v.Headline).ToListAsync();
    }

    [SkippableFact]
    public async Task Retry_Replaces_The_Fail_Marker_And_Dispatches_Again()
    {
        var f = Factory;
        await TestDb.RequireAsync(f);
        var s = await SeedAsync(f);
        try
        {
            // First run is dispatched, then "fails" (the worker's marker).
            Assert.Equal(HttpStatusCode.Accepted,
                (await s.C.PostAsync($"/api/reports/{s.JobId}/verdicts/run/low_end", null)).StatusCode);
            await AddVerdictAsync(f, TestVerdicts.FailMarker(s.AnalysisId, "low_end"));
            Assert.Single(queue.Calls);

            // A plain POST must NOT re-run it (auto-run safety) …
            var plain = await s.C.PostAsync($"/api/reports/{s.JobId}/verdicts/run/low_end", null);
            Assert.Equal(HttpStatusCode.Conflict, plain.StatusCode);
            Assert.Single(queue.Calls);
            Assert.Single(await HeadlinesAsync(f, s.AnalysisId, "low_end"));

            // … an explicit retry does: marker gone, and a new run is enqueued
            // even though the first attempt's in-flight key has not expired.
            var retry = await s.C.PostAsync($"/api/reports/{s.JobId}/verdicts/run/low_end?retry=true", null);
            Assert.Equal(HttpStatusCode.Accepted, retry.StatusCode);
            Assert.Empty(await HeadlinesAsync(f, s.AnalysisId, "low_end"));
            Assert.Equal(2, queue.Calls.Count);
            Assert.All(queue.Calls, c => Assert.Equal(DramatiqTasks.RunSpecialist, c.Task));
        }
        finally { await CleanupAsync(f, s.Uid); }
    }

    [SkippableFact]
    public async Task Retry_Never_Reruns_A_Specialist_That_Succeeded()
    {
        var f = Factory;
        await TestDb.RequireAsync(f);
        var s = await SeedAsync(f);
        try
        {
            var real = TestVerdicts.FailMarker(s.AnalysisId, "low_end");
            real.Headline = "Sub is masking the kick";
            await AddVerdictAsync(f, real);

            var resp = await s.C.PostAsync($"/api/reports/{s.JobId}/verdicts/run/low_end?retry=true", null);
            Assert.Equal(HttpStatusCode.Conflict, resp.StatusCode);
            Assert.Empty(queue.Calls);
            Assert.Single(await HeadlinesAsync(f, s.AnalysisId, "low_end"));
        }
        finally { await CleanupAsync(f, s.Uid); }
    }

    [SkippableFact]
    public async Task Verdicts_List_Reports_Runs_In_Flight_Until_They_Settle()
    {
        var f = Factory;
        await TestDb.RequireAsync(f);
        var s = await SeedAsync(f);
        try
        {
            // Nothing dispatched yet → nothing in flight.
            var before = await s.C.GetFromJsonAsync<VerdictsListResponse>($"/api/reports/{s.JobId}/verdicts");
            Assert.Null(before!.InFlight);

            // Dispatched, no verdict yet → a page that never dispatched it
            // (a reload) is still told it is running.
            await s.C.PostAsync($"/api/reports/{s.JobId}/verdicts/run/low_end", null);
            var during = await s.C.GetFromJsonAsync<VerdictsListResponse>($"/api/reports/{s.JobId}/verdicts");
            Assert.Equal(new[] { "low_end" }, during!.InFlight);

            // Settled (here: failed) → no longer in flight, status says why.
            await AddVerdictAsync(f, TestVerdicts.FailMarker(s.AnalysisId, "low_end"));
            var after = await s.C.GetFromJsonAsync<VerdictsListResponse>($"/api/reports/{s.JobId}/verdicts");
            Assert.Null(after!.InFlight);
            Assert.Equal("failed", after.Specialists.Single(x => x.Slug == "low_end").Status);
        }
        finally { await CleanupAsync(f, s.Uid); }
    }

    [SkippableFact]
    public async Task Vehicle_Jobs_Stay_Out_Of_The_Reports_And_Jobs_Lists()
    {
        var f = Factory;
        await TestDb.RequireAsync(f);
        var s = await SeedAsync(f);
        try
        {
            Guid failedVehicle = Guid.NewGuid(), doneVehicle = Guid.NewGuid(), realFailure = Guid.NewGuid();
            using (var scope = f.Services.CreateScope())
            {
                var db = scope.ServiceProvider.GetRequiredService<AppDbContext>();
                // Exactly what the worker's structure job / the per-phase re-run insert:
                // user + version, no tier, never an analyses row.
                db.AnalysisJobs.Add(new AnalysisJob
                {
                    Id = failedVehicle, UserId = s.Uid, VersionId = s.VersionId, Status = "failed",
                    ErrorMessage = "[Errno 2] No such file or directory: '/data/audio/x/source.flac'",
                });
                db.AnalysisJobs.Add(new AnalysisJob
                {
                    Id = doneVehicle, UserId = s.Uid, VersionId = s.VersionId, Status = "complete",
                });
                // A genuinely failed analysis (tier stamped at dispatch) still lists.
                db.AnalysisJobs.Add(new AnalysisJob
                {
                    Id = realFailure, UserId = s.Uid, VersionId = s.VersionId, Status = "failed", Tier = "free",
                });
                await db.SaveChangesAsync();
            }

            var reports = await s.C.GetFromJsonAsync<ReportListResponse>("/api/reports");
            Assert.NotNull(reports);
            var reportIds = reports!.Items.Select(i => i.JobId).ToHashSet();
            Assert.Equal(new HashSet<Guid> { s.JobId, realFailure }, reportIds);
            Assert.Equal(2, reports.Total);

            var jobs = await s.C.GetFromJsonAsync<List<JobSummaryDto>>("/api/jobs");
            Assert.NotNull(jobs);
            var jobIds = jobs!.Select(j => j.Id).ToHashSet();
            Assert.Contains(s.JobId, jobIds);
            Assert.Contains(realFailure, jobIds);
            Assert.DoesNotContain(failedVehicle, jobIds);
            Assert.DoesNotContain(doneVehicle, jobIds);
        }
        finally { await CleanupAsync(f, s.Uid); }
    }
}
