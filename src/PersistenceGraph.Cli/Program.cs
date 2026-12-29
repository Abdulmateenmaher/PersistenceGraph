using PersistenceGraph.Extractor;

namespace PersistenceGraph.Cli;

public static class Program
{
    public static async Task<int> Main(string[] args)
    {
        WorkspaceLoader.EnsureLocator();
        if (args.Length == 0)
        {
            Console.Error.WriteLine("Usage: extract --project <csproj|sln> [--root <project>] [--documents <new-json-path>] --case <name> --out <dir>");
            return 2;
        }

        if (args[0] != "extract")
        {
            Console.Error.WriteLine($"Unknown command '{args[0]}'. Expected 'extract'.");
            return 2;
        }

        string? project = null, rootProject = null, caseName = null, outDir = null, documents = null;
        for (var i = 1; i < args.Length - 1; i += 2)
        {
            switch (args[i])
            {
                case "--documents": documents = args[i + 1]; break;
                case "--project": project = args[i + 1]; break;
                case "--root": rootProject = args[i + 1]; break;
                case "--case": caseName = args[i + 1]; break;
                case "--out": outDir = args[i + 1]; break;
            }
        }

        if (project is null || caseName is null || outDir is null)
        {
            Console.Error.WriteLine("extract requires --project, --case and --out.");
            return 2;
        }

        var commit = ReadCommit(project);
        var service = new ExtractionService();
        var result = await service.ExtractAsync(new ExtractionOptions
        {
            ProjectOrSolution = project,
            RootProjectName = rootProject,
            Case = caseName,
            OutDirectory = outDir,
            Commit = commit,
            DocumentManifest = documents,
        });

        Console.WriteLine($"case={result.Manifest.Case} classes={result.Manifest.Counts["productionClasses"]} sites={result.Manifest.Counts["callSites"]} unresolved={result.Manifest.Counts["unresolvedSites"]} compileErrors={result.Manifest.Counts["compileErrors"]}");
        foreach (var group in result.Unresolved.GroupBy(u => u.Reason).OrderBy(g => g.Key, StringComparer.Ordinal))
        {
            Console.WriteLine($"unresolved[{group.Key}]={group.Count()}");
        }

        var operations = result.PersistenceOperations;
        Console.WriteLine(
            $"contexts={result.DiscoveredContexts.Count} entities={result.DiscoveredContexts.Sum(c => c.Entities.Count)} operations={operations.Count} " +
            $"reads={operations.Count(o => o.Category == PersistenceGraph.Core.OperationCategory.Read && o.SupportStatus == PersistenceGraph.Core.OperationSupportStatus.Supported)} " +
            $"writesA={operations.Count(o => o.Category == PersistenceGraph.Core.OperationCategory.WriteA && o.SupportStatus == PersistenceGraph.Core.OperationSupportStatus.Supported)} " +
            $"writesB={operations.Count(o => o.Category == PersistenceGraph.Core.OperationCategory.WriteB && o.SupportStatus == PersistenceGraph.Core.OperationSupportStatus.Supported)} " +
            $"unresolvedOps={operations.Count(o => o.Category == PersistenceGraph.Core.OperationCategory.Unresolved)} " +
            $"unsupportedOps={operations.Count(o => o.Category == PersistenceGraph.Core.OperationCategory.Unsupported)} " +
            $"writersE={result.WritersE.Count} writersT={result.WritersT.Count}");
        foreach (var group in result.PersistenceDiagnostics.GroupBy(d => d.Reason).OrderBy(g => g.Key, StringComparer.Ordinal))
        {
            Console.WriteLine($"persistenceDiagnostic[{group.Key}]={group.Count()}");
        }

        return result.Manifest.Counts["compileErrors"] > 0 ? 1 : 0;
    }

    private static string? ReadCommit(string projectPath)
    {
        try
        {
            var root = ExtractionService.FindRoot(projectPath);
            var info = new System.Diagnostics.ProcessStartInfo("git", "rev-parse HEAD")
            {
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                WorkingDirectory = root,
                UseShellExecute = false,
            };
            using var process = System.Diagnostics.Process.Start(info);
            if (process is null) return null;
            var output = process.StandardOutput.ReadToEnd().Trim();
            process.WaitForExit(3000);
            return process.ExitCode == 0 && output.Length > 0 ? output : null;
        }
        catch
        {
            return null;
        }
    }
}
