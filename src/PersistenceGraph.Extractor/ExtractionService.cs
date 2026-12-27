using System.Text;
using System.Text.Json;
using Microsoft.CodeAnalysis;

namespace PersistenceGraph.Extractor;

public sealed class ExtractionOptions
{
    public required string ProjectOrSolution { get; init; }

    public string? RootProjectName { get; init; }

    public required string Case { get; init; }

    public required string OutDirectory { get; init; }

    public string? Commit { get; init; }
}

public sealed class ExtractionResult
{
    public required List<Core.ClassRecord> Classes { get; init; }

    public required List<Core.CallSiteRecord> Sites { get; init; }

    public required List<Core.UnresolvedRecord> Unresolved { get; init; }

    public required Core.Manifest Manifest { get; init; }

    public int CompileErrors { get; init; }
}

public sealed class ExtractionService
{
    /// <summary>Compact JSON options for JSONL records: one complete JSON object per physical line.</summary>
    private static readonly JsonSerializerOptions JsonL = new() { WriteIndented = false };

    /// <summary>Indented JSON options for human-readable manifest.json.</summary>
    private static readonly JsonSerializerOptions JsonPretty = new() { WriteIndented = true };

    public async Task<ExtractionResult> ExtractAsync(ExtractionOptions options)
    {
        var loader = new WorkspaceLoader();
        using var session = await loader.LoadAsync(options.ProjectOrSolution, options.RootProjectName);
        var rootProject = session.Solution.GetProject(session.RootProjectId) ?? throw new InvalidOperationException("Root project missing.");
        var rootPath = FindRoot(rootProject.FilePath!);
        var scanner = new ProductionClassScanner();
        var classes = scanner.Scan(session.Solution, session.RootProjectId, rootPath);
        var walker = new CallSiteWalker(classes, rootPath);
        var compilations = new Dictionary<ProjectId, Compilation>();
        foreach (var cls in classes)
        {
            if (!compilations.TryGetValue(cls.Project.Id, out var compilation))
            {
                compilation = cls.Project.GetCompilationAsync().GetAwaiter().GetResult() ?? throw new InvalidOperationException("Compilation failed.");
                compilations[cls.Project.Id] = compilation;
            }

            walker.WalkClass(cls, compilation);
        }

        var compileErrors = 0;
        foreach (var pair in compilations) compileErrors += pair.Value.GetDiagnostics().Count(d => d.Severity == DiagnosticSeverity.Error);

        var sites = OrderSites(walker.Sites);
        var unresolved = walker.Unresolved.OrderBy(u => u.File, StringComparer.Ordinal).ThenBy(u => u.Line).ThenBy(u => u.Column).ThenBy(u => u.Reason, StringComparer.Ordinal).ToList();

        var classRecords = classes.Select(c => new Core.ClassRecord
        {
            ClassId = c.ClassId,
            Project = c.Project.Name,
            Symbol = ProductionClassScanner.SymbolName(c.Symbol),
            Declarations = c.Declarations.Select(d => new Core.DeclarationLocation
            {
                File = d.File, StartLine = d.StartLine, StartColumn = d.StartColumn, EndLine = d.EndLine, EndColumn = d.EndColumn,
            }).ToList(),
        }).ToList();

        var siteRecords = sites.Select((s, i) => new Core.CallSiteRecord
        {
            SiteId = $"site-{(i + 1):0000}",
            Caller = s.Caller,
            Target = s.Target,
            Method = s.Method,
            Dispatch = s.Dispatch,
            CallKind = s.CallKind,
            File = s.File,
            Span = $"{s.StartLine}:{s.StartColumn}-{s.EndLine}:{s.EndColumn}",
            Line = s.StartLine,
        }).ToList();

        var unresolvedRecords = unresolved.Select(u => new Core.UnresolvedRecord
        {
            Location = $"{u.File}:{u.Line}",
            Reason = u.Reason,
            Evidence = u.Evidence,
        }).ToList();

        var manifest = new Core.Manifest
        {
            Case = options.Case,
            Commit = options.Commit,
            Licence = ReadLicence(rootPath),
            BuildRoot = rootPath,
            Versions = Versions(),
            Exclusions = new List<string> { "interface", "recordStruct", "testProject", "generated", "external", "migrations", "startupSeeding" },
            Counts = new Dictionary<string, int>
            {
                ["productionClasses"] = classRecords.Count,
                ["callSites"] = siteRecords.Count,
                ["unresolvedSites"] = unresolvedRecords.Count,
                ["compileErrors"] = compileErrors,
            },
            Notes = compileErrors > 0 ? "incompleteBuild" : null,
        };

        Directory.CreateDirectory(options.OutDirectory);
        var files = Directory.GetFiles(options.OutDirectory);
        if (files.Length > 0)
        {
            throw new InvalidOperationException(
                $"Output directory '{options.OutDirectory}' is not empty. Refusing to overwrite previous research artifacts. " +
                $"Use an empty or nonexistent output directory. Existing files: {string.Join(", ", files.Select(Path.GetFileName))}.");
        }
        WriteJsonl(Path.Combine(options.OutDirectory, "classes.jsonl"), classRecords);
        WriteJsonl(Path.Combine(options.OutDirectory, "calls.jsonl"), siteRecords);
        WriteJsonl(Path.Combine(options.OutDirectory, "unresolved.jsonl"), unresolvedRecords);
        File.WriteAllText(Path.Combine(options.OutDirectory, "manifest.json"), JsonSerializer.Serialize(manifest, JsonPretty));

        return new ExtractionResult { Classes = classRecords, Sites = siteRecords, Unresolved = unresolvedRecords, Manifest = manifest, CompileErrors = compileErrors };
    }

    private static List<RawSite> OrderSites(IReadOnlyList<RawSite> sites) =>
        sites.OrderBy(s => s.File, StringComparer.Ordinal)
            .ThenBy(s => s.StartLine).ThenBy(s => s.StartColumn)
            .ThenBy(s => s.Caller, StringComparer.Ordinal).ThenBy(s => s.Target, StringComparer.Ordinal)
            .ThenBy(s => s.CallKind, StringComparer.Ordinal).ThenBy(s => s.Method, StringComparer.Ordinal)
            .ToList();

    private static void WriteJsonl(string path, IEnumerable<object> records)
    {
        using var writer = new StreamWriter(path, append: false, new UTF8Encoding(false));
        foreach (var record in records)
        {
            writer.WriteLine(JsonSerializer.Serialize(record, JsonL));
        }
    }

    private static string? ReadLicence(string rootPath)
    {
        var candidate = Path.Combine(rootPath, "LICENSE");
        return File.Exists(candidate) ? File.ReadLines(candidate).FirstOrDefault(l => !string.IsNullOrWhiteSpace(l))?.Trim() : null;
    }

    private static Dictionary<string, string> Versions()
    {
        var roslyn = typeof(Microsoft.CodeAnalysis.CSharp.CSharpCompilation).Assembly.GetName().Version?.ToString() ?? "unknown";
        return new Dictionary<string, string>
        {
            ["dotnetRuntime"] = Environment.Version.ToString(),
            ["roslyn"] = roslyn,
        };
    }

    public static string FindRoot(string startPath)
    {
        var dir = new DirectoryInfo(Path.GetFullPath(Path.GetDirectoryName(startPath)!));
        while (dir is not null)
        {
            if (Directory.Exists(Path.Combine(dir.FullName, ".git"))) return dir.FullName;
            dir = dir.Parent;
        }

        return Path.GetDirectoryName(Path.GetFullPath(startPath))!;
    }
}
