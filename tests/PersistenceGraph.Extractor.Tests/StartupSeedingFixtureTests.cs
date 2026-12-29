using Microsoft.CodeAnalysis;
using PersistenceGraph.Extractor;
using Xunit;

namespace PersistenceGraph.Extractor.Tests;

/// <summary>
/// Stage 5C follow-up acceptance tests for the approved startup-seeding exclusion
/// (protocol/source-exclusions.json: "Startup seeding classes"), enforced in
/// <see cref="ProductionClassScanner.IsExcluded"/> with reason
/// <see cref="ProductionClassScanner.ReasonStartupSeeding"/>.
///
/// Fixture: tests/Fixtures/StartupSeeding. Hand-derived expectations (derived
/// from the fixture sources below, never from extractor output):
///
///   Program.cs                  EntryPointFromProgram  -> EXCLUDED (startupSeeding)
///                               Spanning (partial pt.1) -> EXCLUDED (any-declaration rule)
///   Startup.cs                  EntryPointFromStartup  -> EXCLUDED (startupSeeding)
///   Spanning.Other.cs           Spanning (partial pt.2) -> EXCLUDED with the class above
///   NamedProgramAndStartup.cs   Program  -> INCLUDED (named Program, declared elsewhere)
///                               Startup  -> INCLUDED (named Startup, declared elsewhere)
///   Helper.cs                   Helper   -> INCLUDED
///
/// Production classes: { Helper, Program, Startup } = 3.
/// Every excluded-class body calls Helper.Ping() and each included Program/Startup
/// body calls Helper.Ping() exactly once, so the only possible direct call sites
/// are Program.Seed -> Helper.Ping and Startup.Boot -> Helper.Ping: 2 sites,
/// 0 unresolved. If the exclusion regressed, the class count (6), the site count
/// (6) and the caller sets would all change.
/// </summary>
public class StartupSeedingFixtureTests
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

    private static string StartupSeedingProject =>
        Path.Combine(RepoRoot(), "tests", "Fixtures", "StartupSeeding", "StartupSeeding.csproj");

    private static async Task<ExtractionResult> Extract()
    {
        WorkspaceLoader.EnsureLocator();
        var service = new ExtractionService();
        var outDir = Path.Combine(Path.GetTempPath(), "pg-tests-" + Guid.NewGuid().ToString("N"));
        return await service.ExtractAsync(new ExtractionOptions
        {
            ProjectOrSolution = StartupSeedingProject,
            Case = "startup-seeding",
            OutDirectory = outDir,
        });
    }

    [Fact]
    public async Task OptionalDocumentManifestPreservesExcludedPartialAndOriginalExports()
    {
        WorkspaceLoader.EnsureLocator();
        var temp = Directory.CreateTempSubdirectory("pg-documents-");
        try
        {
            var sidecar = Path.Combine(temp.FullName, "compiled.json");
            var options = new ExtractionOptions
            {
                ProjectOrSolution = StartupSeedingProject, Case = "synthetic",
                OutDirectory = Path.Combine(temp.FullName, "extraction"), DocumentManifest = sidecar,
            };
            var service = new ExtractionService();
            await service.ExtractAsync(options);
            Assert.Equal(14, Directory.GetFiles(options.OutDirectory).Length);
            using var manifest = System.Text.Json.JsonDocument.Parse(await File.ReadAllTextAsync(sidecar));
            var rows = manifest.RootElement.GetProperty("Documents").EnumerateArray().ToList();
            var partial = rows.Single(r => r.GetProperty("File").GetString()!.EndsWith("/Spanning.Other.cs"));
            Assert.Empty(partial.GetProperty("Declarations").EnumerateArray());
            Assert.Contains("startupSeeding", partial.GetProperty("Exclusions").EnumerateArray().Select(x => x.GetString()));
            var helper = rows.Single(r => r.GetProperty("File").GetString()!.EndsWith("/Helper.cs"));
            Assert.Single(helper.GetProperty("Declarations").EnumerateArray());
            Assert.Equal(64, helper.GetProperty("Sha256").GetString()!.Length);
            await Assert.ThrowsAsync<IOException>(() => service.ExtractAsync(options));
        }
        finally
        {
            temp.Delete(recursive: true);
        }
    }

    private static string ClassName(string classId) => classId.Split('.').Last();

    [Fact]
    public async Task StartupSeedingDeclarationsExcludedNamedClassesKept()
    {
        var result = await Extract();

        Assert.Equal(0, result.Manifest.Counts["compileErrors"]);
        Assert.Equal(3, result.Manifest.Counts["productionClasses"]);
        Assert.Equal(2, result.Manifest.Counts["callSites"]);
        Assert.Equal(0, result.Manifest.Counts["unresolvedSites"]);
        Assert.Contains(ProductionClassScanner.ReasonStartupSeeding, result.Manifest.Exclusions);

        var names = result.Classes.Select(c => ClassName(c.ClassId)).OrderBy(n => n).ToList();
        Assert.Equal(new List<string> { "Helper", "Program", "Startup" }, names);
        Assert.DoesNotContain("EntryPointFromProgram", names);
        Assert.DoesNotContain("EntryPointFromStartup", names);
        Assert.DoesNotContain("Spanning", names);

        // The classes merely NAMED Program/Startup stay production classes, declared
        // only in NamedProgramAndStartup.cs (never in Program.cs/Startup.cs).
        var program = result.Classes.Single(c => ClassName(c.ClassId) == "Program");
        Assert.Single(program.Declarations);
        Assert.EndsWith("NamedProgramAndStartup.cs", program.Declarations[0].File);
        var startup = result.Classes.Single(c => ClassName(c.ClassId) == "Startup");
        Assert.Single(startup.Declarations);
        Assert.EndsWith("NamedProgramAndStartup.cs", startup.Declarations[0].File);

        // Exactly the two Helper.Ping() calls from the included classes are sites;
        // the identical calls inside the excluded classes produce neither sites
        // nor unresolved records (excluded classes are never walked).
        Assert.Equal(2, result.Sites.Count);
        Assert.Contains(result.Sites, s =>
            ClassName(s.Caller) == "Program" && ClassName(s.Target) == "Helper"
            && s.Method == "Ping" && s.CallKind == "invoke");
        Assert.Contains(result.Sites, s =>
            ClassName(s.Caller) == "Startup" && ClassName(s.Target) == "Helper"
            && s.Method == "Ping" && s.CallKind == "invoke");
        Assert.DoesNotContain(result.Sites, s =>
            ClassName(s.Caller) is "EntryPointFromProgram" or "EntryPointFromStartup" or "Spanning"
            || ClassName(s.Target) is "EntryPointFromProgram" or "EntryPointFromStartup" or "Spanning");
        Assert.Empty(result.Unresolved);
    }

    [Fact]
    public async Task IsExcludedReportsStartupSeedingReason()
    {
        var loader = new WorkspaceLoader();
        using var session = await loader.LoadAsync(StartupSeedingProject, null);
        var project = session.Solution.GetProject(session.RootProjectId);
        Assert.NotNull(project);
        var compilation = await project!.GetCompilationAsync();
        Assert.NotNull(compilation);
        var rootPath = ExtractionService.FindRoot(project.FilePath!);
        var scanner = new ProductionClassScanner();

        bool Excluded(string metadataName, out string reason)
        {
            var symbol = compilation!.GetTypeByMetadataName(metadataName);
            Assert.NotNull(symbol);
            return scanner.IsExcluded(symbol!, project, rootPath, out reason);
        }

        const string ns = "PersistenceGraph.Fixtures.StartupSeeding";

        Assert.True(Excluded($"{ns}.EntryPointFromProgram", out var programRelReason));
        Assert.Equal(ProductionClassScanner.ReasonStartupSeeding, programRelReason);

        Assert.True(Excluded($"{ns}.EntryPointFromStartup", out var startupReason));
        Assert.Equal(ProductionClassScanner.ReasonStartupSeeding, startupReason);

        // Partial class: one declaration in Program.cs excludes the whole class.
        Assert.True(Excluded($"{ns}.Spanning", out var spanningReason));
        Assert.Equal(ProductionClassScanner.ReasonStartupSeeding, spanningReason);

        // Name alone never excludes.
        Assert.False(Excluded($"{ns}.Program", out var namedProgramReason));
        Assert.Equal("", namedProgramReason);
        Assert.False(Excluded($"{ns}.Startup", out var namedStartupReason));
        Assert.Equal("", namedStartupReason);
        Assert.False(Excluded($"{ns}.Helper", out var helperReason));
        Assert.Equal("", helperReason);
    }
}
