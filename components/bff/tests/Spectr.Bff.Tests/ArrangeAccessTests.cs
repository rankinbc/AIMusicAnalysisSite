using System.Net.Http.Headers;
using System.Net.Http.Json;
using System.Security.Claims;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Extensions.Configuration;
using Spectr.Bff.Auth;
using Spectr.Bff.DTOs;
using Spectr.Bff.Services;
using Xunit;

namespace Spectr.Bff.Tests;

// SPECTR Arrange — arrange_enabled flag resolution (PRP decision D4) + the
// dramatiq lane constants the worker declares.
public sealed class ArrangeAccessTests(WebApplicationFactory<Program> baseFactory)
    : IClassFixture<WebApplicationFactory<Program>>
{
    private static readonly Guid Me = Guid.Parse("11111111-1111-1111-1111-111111111111");

    [Theory]
    [InlineData(null, false)]
    [InlineData("", false)]
    [InlineData("   ", false)]
    [InlineData("false", false)]
    [InlineData("true", true)]
    [InlineData("TRUE", true)]
    [InlineData("11111111-1111-1111-1111-111111111111", true)]
    [InlineData("22222222-2222-2222-2222-222222222222, 11111111-1111-1111-1111-111111111111", true)]
    [InlineData("22222222-2222-2222-2222-222222222222", false)]
    [InlineData("yes", false)]
    public void Flag_Resolves_Off_All_Or_An_Allow_List(string? raw, bool expected)
        => Assert.Equal(expected, ArrangeAccess.Resolve(raw, Me, isGuest: false));

    [Fact]
    public void Guests_Are_Always_Off()
        => Assert.False(ArrangeAccess.Resolve("true", Me, isGuest: true));

    [Fact]
    public async Task Guest_Principal_Short_Circuits_Before_Any_Flag_Read()
    {
        var config = new ConfigurationBuilder()
            .AddInMemoryCollection(new Dictionary<string, string?> { [ArrangeAccess.ConfigKey] = "true" }).Build();
        var access = new ArrangeAccess(null!, config); // ents never touched for a guest
        var guest = new ClaimsPrincipal(new ClaimsIdentity(
            new[] { new Claim(ClaimTypes.NameIdentifier, Me.ToString()), new Claim(GuestIdentity.ClaimType, "1") }, "test"));
        Assert.False(await access.IsEnabledAsync(guest, CancellationToken.None));
    }

    [Fact]
    public void Arrange_Lanes_Match_The_Worker_Declarations()
    {
        Assert.Equal("arrange", DramatiqQueues.Arrange);
        Assert.Equal("prepare_arrangement", DramatiqTasks.PrepareArrangement);
        Assert.Equal("render_arrangement", DramatiqTasks.RenderArrangement);
        Assert.Equal("run_arranger", DramatiqTasks.RunArranger);
    }

    [SkippableTheory]
    [InlineData("true", true)]
    [InlineData("false", false)]
    [InlineData("self", true)]
    [InlineData("other", false)]
    public async Task Enabled_Endpoint_Resolves_For_The_Caller(string setting, bool expected)
    {
        await TestDb.RequireAsync(baseFactory);
        var client = baseFactory.CreateClient();
        var (uid, token) = await TestAuth.RegisterAsync(client);
        var value = setting switch { "self" => $"{Guid.NewGuid()},{uid}", "other" => Guid.NewGuid().ToString(), _ => setting };
        var f = baseFactory.WithWebHostBuilder(b => b.UseSetting(ArrangeAccess.ConfigKey, value));
        try
        {
            var c = f.CreateClient();
            c.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", token);
            var dto = await c.GetFromJsonAsync<ArrangeEnabledDto>("/api/arrange/enabled");
            Assert.Equal(expected, dto!.Enabled);
        }
        finally { await ArrangeTestKit.CleanupAsync(baseFactory, uid); }
    }
}
