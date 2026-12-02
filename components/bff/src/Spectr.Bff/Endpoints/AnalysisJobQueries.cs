using Spectr.Data;
using Spectr.Data.Entities;

namespace Spectr.Bff.Endpoints;

public static class AnalysisJobQueries
{
    // "Vehicle" jobs are analysis_jobs rows that only carry progress for a
    // follow-up step on an EXISTING analysis: the per-phase re-run and the
    // background structure detection. They are not analyses — they never get
    // an `analyses` row of their own and are inserted without a tier — but
    // they share the table, so any list of "the user's analyses" must leave
    // them out. Otherwise every upload shows a second row (in production: a
    // red "failed" row per upload, from the structure job that could not run).
    //
    // A real analysis always has a tier (every dispatch path stamps it) or,
    // for seeded/legacy rows, an `analyses` row — so a genuinely failed
    // analysis still lists.
    public static IQueryable<AnalysisJob> ExcludingVehicleJobs(
        this IQueryable<AnalysisJob> jobs, AppDbContext db)
        => jobs.Where(j => j.Tier != null || db.Analyses.Any(a => a.JobId == j.Id));
}
