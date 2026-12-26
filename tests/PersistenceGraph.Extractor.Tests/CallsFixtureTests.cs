using PersistenceGraph.Extractor;
using Xunit;

namespace PersistenceGraph.Extractor.Tests;

public class CallsFixtureTests
{
    private static string RepoRoot()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null)
        {
            if (File.Exists(Path.Combine(dir.FullName, "PersistenceGraph.sln"))) return dir.FullName;
            dir = dir.Parent!;
        }

        throw new InvalidOperationException("Repository root not found.");
    }

    private static string CallsProject => Path.Combine(RepoRoot(), "tests", "Fixtures", "Calls", "Calls.csproj");

    private static string CallsSolution => Path.Combine(RepoRoot(), "tests", "Fixtures", "Calls", "Calls.sln");

    private static async Task<ExtractionResult> Extract(string project, string caseName, string? rootProjectName = null)
    {
        WorkspaceLoader.EnsureLocator();
        var service = new ExtractionService();
        var outDir = Path.Combine(Path.GetTempPath(), "pg-tests-" + Guid.NewGuid().ToString("N"));
        return await service.ExtractAsync(new ExtractionOptions
        {
            ProjectOrSolution = project,
            RootProjectName = rootProjectName,
            Case = caseName,
            OutDirectory = outDir,
        });
    }

    private static string ClassName(string classId) => classId.Split('.').Last();

    [Fact]
    public async Task CallsPassFixtureShape()
    {
        var result = await Extract(CallsProject, "synthetic");
        Assert.Equal(3, result.Manifest.Counts["productionClasses"]);
        Assert.Equal(3, result.Manifest.Counts["callSites"]);
        Assert.Equal(1, result.Manifest.Counts["unresolvedSites"]);
        Assert.Equal(0, result.Manifest.Counts["compileErrors"]);

        var names = result.Classes.Select(c => ClassName(c.ClassId)).OrderBy(n => n).ToList();
        Assert.Equal(new List<string> { "A", "B", "C" }, names);

        var a = result.Classes.Single(c => ClassName(c.ClassId) == "A");
        Assert.Equal(2, a.Declarations.Count);
        Assert.Contains(a.Declarations, d => d.File.EndsWith("A.Part1.cs"));
        Assert.Contains(a.Declarations, d => d.File.EndsWith("A.Part2.cs"));

        var sites = result.Sites;
        Assert.Equal(3, sites.Count);
        Assert.Equal(2, sites.Count(s => ClassName(s.Caller) == "A" && ClassName(s.Target) == "B"));
        Assert.Equal(1, sites.Count(s => ClassName(s.Caller) == "B" && ClassName(s.Target) == "A"));
        var unresolved = result.Unresolved;
        Assert.Single(unresolved);
        Assert.DoesNotContain(unresolved, u => u.Reason != "interface");
        Assert.Equal("interface", unresolved[0].Reason);
        Assert.Contains("IFoo.Compute", unresolved[0].Evidence);
        Assert.Contains("B.cs:12", unresolved[0].Location);
        Assert.DoesNotContain(sites, s => ClassName(s.Caller) == "C" || ClassName(s.Target) == "C");
    }

    [Fact]
    public async Task CallsUnorderedEdgeRawWeightThree()
    {
        var result = await Extract(CallsProject, "synthetic");
        var weight = result.Sites.Count(s =>
        {
            var caller = ClassName(s.Caller);
            var target = ClassName(s.Target);
            return (caller == "A" && target == "B") || (caller == "B" && target == "A");
        });
        Assert.Equal(3, weight);
    }

    [Fact]
    public async Task CallsSolutionWithSelectedRootMatchesProjectRun()
    {
        var result = await Extract(CallsSolution, "synthetic-sln", "Calls");
        Assert.Equal(3, result.Manifest.Counts["productionClasses"]);
        Assert.Equal(3, result.Manifest.Counts["callSites"]);
        Assert.Equal(1, result.Manifest.Counts["unresolvedSites"]);
        Assert.Equal(0, result.Manifest.Counts["compileErrors"]);
    }

    [Fact]
    public async Task CallsExportDeterministicAcrossRuns()
    {
        var first = await Extract(CallsProject, "synthetic");
        var second = await Extract(CallsProject, "synthetic");
        var a = string.Join("\n", first.Sites.Select(s => $"{s.SiteId}|{s.Caller}|{s.Target}|{s.Method}|{s.Dispatch}|{s.CallKind}|{s.File}|{s.Span}|{s.Line}"));
        var b = string.Join("\n", second.Sites.Select(s => $"{s.SiteId}|{s.Caller}|{s.Target}|{s.Method}|{s.Dispatch}|{s.CallKind}|{s.File}|{s.Span}|{s.Line}"));
        Assert.Equal(a, b);
        Assert.Equal(first.Classes.Select(c => c.ClassId).ToList(), second.Classes.Select(c => c.ClassId).ToList());
    }
}
