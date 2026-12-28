using PersistenceGraph.Extractor;
using Xunit;

namespace PersistenceGraph.Extractor.Tests;

public class FeaturesFixtureTests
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

    private static string FeaturesProject => Path.Combine(RepoRoot(), "tests", "Fixtures", "Features", "Features.csproj");

    private static async Task<ExtractionResult> Extract(string project, string caseName)
    {
        WorkspaceLoader.EnsureLocator();
        var service = new ExtractionService();
        var outDir = Path.Combine(Path.GetTempPath(), "pg-tests-" + Guid.NewGuid().ToString("N"));
        return await service.ExtractAsync(new ExtractionOptions
        {
            ProjectOrSolution = project,
            Case = caseName,
            OutDirectory = outDir,
        });
    }

    private static string ClassName(string classId) => classId.Split('.').Last();

    [Fact]
    public async Task CompoundAssignmentEmitsGetterAndSetter()
    {
        var result = await Extract(FeaturesProject, "features");
        var compound = result.Sites.Where(s => s.File.EndsWith("Properties.cs") && s.Line == 15).ToList();
        Assert.Equal(2, compound.Count);
        Assert.Contains(compound, s => s.CallKind == "propget");
        Assert.Contains(compound, s => s.CallKind == "propset");
        Assert.All(compound, s => Assert.Equal("Value", s.Method));
        Assert.All(compound, s => Assert.Equal("Meter", ClassName(s.Target)));
    }

    [Fact]
    public async Task PropertyReadsEmitGetter()
    {
        var result = await Extract(FeaturesProject, "features");
        var read = result.Sites.Single(s => s.File.EndsWith("Properties.cs") && s.Line == 16);
        Assert.Equal("propget", read.CallKind);
        Assert.Equal("Value", read.Method);
    }

    [Fact]
    public async Task ExplicitConstructorsRecorded()
    {
        var result = await Extract(FeaturesProject, "features");
        var ctors = result.Sites.Where(s => s.CallKind == "ctor").ToList();
        Assert.Equal(2, ctors.Count);
        Assert.All(ctors, s => Assert.Equal("Widget", ClassName(s.Target)));
        Assert.All(ctors, s => Assert.Equal("Factory", ClassName(s.Caller)));
    }

    [Fact]
    public async Task OverriddenCallUsesCompileTimeTarget()
    {
        var result = await Extract(FeaturesProject, "features");

        // InvokerDerived.Run(VirtDerived derived) calls derived.M() -> compile-time target is VirtDerived.M (override)
        var derivedSite = result.Sites.Single(s => s.File.EndsWith("Virtual.cs") && ClassName(s.Caller) == "InvokerDerived");
        Assert.Equal("VirtDerived", ClassName(derivedSite.Target));
        Assert.Equal("M", derivedSite.Method);
        Assert.Equal("virtual", derivedSite.Dispatch);

        // Invoker.Run(VirtBase target) calls target.M() -> compile-time target is VirtBase.M (virtual base)
        var baseSite = result.Sites.Single(s => s.File.EndsWith("Virtual.cs") && ClassName(s.Caller) == "Invoker");
        Assert.Equal("VirtBase", ClassName(baseSite.Target));
        Assert.Equal("M", baseSite.Method);
        Assert.Equal("virtual", baseSite.Dispatch);
    }

    [Fact]
    public async Task SelfCallSitePreserved()
    {
        var result = await Extract(FeaturesProject, "features");
        var self = result.Sites.Single(s => s.File.EndsWith("SelfExternal.cs") && s.Line == 7);
        Assert.Equal("Solo", ClassName(self.Caller));
        Assert.Equal("Solo", ClassName(self.Target));
    }

    [Fact]
    public async Task ExclusionsLeaveProductionClassesOnly()
    {
        var result = await Extract(FeaturesProject, "features");
        var names = result.Classes.Select(c => ClassName(c.ClassId)).ToList();
        Assert.DoesNotContain("IRepo", names);
        Assert.DoesNotContain("RecordPoint", names);
        Assert.DoesNotContain("GeneratedHelper", names);
        // The startupSeeding exclusion matches declaration FILE names (Program.cs/Startup.cs),
        // never type names: the classes named Program and Startup below are declared in
        // Exclusions.cs, so they remain production classes. (Classes actually declared in
        // Program.cs/Startup.cs are covered by StartupSeedingFixtureTests.)
        Assert.Contains("Program", names);
        Assert.Contains("Startup", names);
        Assert.Contains("Mailer", names);
        Assert.Contains("Widget", names);
        Assert.Contains("Factory", names);
        Assert.Contains("Meter", names);
        Assert.Contains("Registry", names);
        Assert.Contains("Solo", names);
        Assert.Contains("Outside", names);
        Assert.Contains("VirtBase", names);
        Assert.Contains("VirtDerived", names);
        Assert.Contains("InvokerDerived", names);
        Assert.Contains("Invoker", names);
    }

    [Fact]
    public async Task SenderUnresolvedLoggedSeparately()
    {
        var result = await Extract(FeaturesProject, "features");
        var sender = result.Unresolved.Where(u => u.Reason == "sender").ToList();
        Assert.Single(sender);
        Assert.Contains("Send", sender[0].Evidence);
        var interfaceRows = result.Unresolved.Where(u => u.Reason == "interface").ToList();
        Assert.Empty(interfaceRows);
    }

    [Fact]
    public async Task ExternalTargetUnresolvedPreserved()
    {
        var result = await Extract(FeaturesProject, "features");
        var external = result.Unresolved.Where(u => u.Reason == "externalTarget").ToList();
        Assert.Single(external);
        Assert.Contains("WriteLine", external[0].Evidence);
        Assert.Contains("SelfExternal.cs", external[0].Location);
    }
}
