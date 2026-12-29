using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using PersistenceGraph.Core;

namespace PersistenceGraph.Extractor;

public sealed class ExtractionOptions
{
    public required string ProjectOrSolution { get; init; }

    public string? RootProjectName { get; init; }

    public required string Case { get; init; }

    public required string OutDirectory { get; init; }

    public string? DocumentManifest { get; init; }

    public string? Commit { get; init; }
}

public sealed class ExtractionResult
{
    public required List<Core.ClassRecord> Classes { get; init; }

    public required List<Core.CallSiteRecord> Sites { get; init; }

    public required List<Core.UnresolvedRecord> Unresolved { get; init; }

    public required Core.Manifest Manifest { get; init; }

    public int CompileErrors { get; init; }

    // Stage 2 (EF Core persistence) results.
    public List<PersistenceOperation> PersistenceOperations { get; init; } = new();

    public List<TrackingEvidence> TrackingEvidence { get; init; } = new();

    public List<ExtractionDiagnostic> PersistenceDiagnostics { get; init; } = new();

    public List<DiscoveredContext> DiscoveredContexts { get; init; } = new();

    public List<AccessIdentity> AccessesE { get; init; } = new();

    public List<AccessIdentity> AccessesT { get; init; } = new();

    public List<WriterIdentity> WritersE { get; init; } = new();

    public List<WriterIdentity> WritersT { get; init; } = new();
}

public sealed class ExtractionService
{
    /// <summary>Compact JSON options for JSONL records: one complete JSON object per physical line.</summary>
    private static readonly JsonSerializerOptions JsonL = new()
    {
        WriteIndented = false,
        Converters = { new JsonStringEnumConverter() },
    };

    /// <summary>Indented JSON options for human-readable manifest.json.</summary>
    private static readonly JsonSerializerOptions JsonPretty = new()
    {
        WriteIndented = true,
        Converters = { new JsonStringEnumConverter() },
    };

    public async Task<ExtractionResult> ExtractAsync(ExtractionOptions options)
    {
        var loader = new WorkspaceLoader();
        if (options.DocumentManifest is not null)
        {
            var output = Path.GetFullPath(options.OutDirectory).TrimEnd(Path.DirectorySeparatorChar) + Path.DirectorySeparatorChar;
            var sidecar = Path.GetFullPath(options.DocumentManifest);
            if (File.Exists(sidecar) || sidecar.StartsWith(output, StringComparison.OrdinalIgnoreCase))
                throw new IOException("Use a new document manifest path outside the extraction directory.");
        }
        using var session = await loader.LoadAsync(options.ProjectOrSolution, options.RootProjectName,
            evaluationBuild: options.DocumentManifest is not null);
        var rootProject = session.Solution.GetProject(session.RootProjectId) ?? throw new InvalidOperationException("Root project missing.");
        var rootPath = FindRoot(rootProject.FilePath!);
        var scanner = new ProductionClassScanner();
        var classes = scanner.Scan(session.Solution, session.RootProjectId, rootPath);
        var productionProjects = scanner.ProductionProjects(session.Solution, session.RootProjectId);

        var compilations = new Dictionary<ProjectId, Compilation>();
        foreach (var project in productionProjects)
        {
            var compilation = await project.GetCompilationAsync();
            if (compilation is not null) compilations[project.Id] = compilation;
        }

        var walker = new CallSiteWalker(classes, rootPath);
        foreach (var cls in classes)
        {
            if (!compilations.TryGetValue(cls.Project.Id, out var compilation))
            {
                throw new InvalidOperationException("Compilation failed.");
            }

            walker.WalkClass(cls, compilation);
        }

        var compileErrors = 0;
        foreach (var pair in compilations) compileErrors += pair.Value.GetDiagnostics().Count(d => d.Severity == DiagnosticSeverity.Error);

        var sites = OrderSites(walker.Sites);
        var unresolved = walker.Unresolved.OrderBy(u => u.File, StringComparer.Ordinal).ThenBy(u => u.Line).ThenBy(u => u.Column).ThenBy(u => u.Reason, StringComparer.Ordinal).ToList();

        // ---- Stage 2: EF Core persistence extraction ------------------------------
        var contexts = DiscoverContexts(productionProjects, compilations, rootPath);
        var persistence = RunPersistenceAnalysis(classes, compilations, contexts, rootPath);
        var uncertainDiagnostics = contexts.SelectMany(c => c.UncertainMappings)
            .Distinct(StringComparer.Ordinal)
            .Select(uncertain => new ExtractionDiagnostic
            {
                Severity = "Warning",
                Message = $"Uncertain EF Core mapping configuration: {uncertain}",
                File = "",
                Line = 0,
                Reason = "uncertainMapping",
                Evidence = uncertain,
            })
            .ToList();
        var operations = persistence.Operations.ToList();
        var inventories = BuildInventories(operations);
        var summaries = BuildSummaries(ExtractionRule.E, contexts, operations, inventories.AccessesE.Count, inventories.WritersE.Count,
                operations.Where(o => o.Category == OperationCategory.Read && o.SupportStatus == OperationSupportStatus.Supported)
                    .Concat(operations.Where(o => o.Category == OperationCategory.WriteA && o.SupportStatus == OperationSupportStatus.Supported)),
                persistence.Diagnostics)
            .Concat(BuildSummaries(ExtractionRule.T, contexts, operations, inventories.AccessesT.Count, inventories.WritersT.Count,
                operations.Where(o => o.Category == OperationCategory.Read && o.SupportStatus == OperationSupportStatus.Supported)
                    .Concat(operations.Where(o => (o.Category == OperationCategory.WriteA || o.Category == OperationCategory.WriteB) && o.SupportStatus == OperationSupportStatus.Supported)),
                persistence.Diagnostics))
            .ToDictionary(s => s.Rule.ToString(), s => s, StringComparer.Ordinal);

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

        var entityCount = contexts.Sum(c => c.Entities.Count);
        var manifest = new Core.Manifest
        {
            Case = options.Case,
            Commit = options.Commit,
            Licence = ReadLicence(rootPath),
            BuildRoot = rootPath,
            Versions = Versions(compilations),
            Exclusions = new List<string> { "interface", "recordStruct", "testProject", "generated", "external", "migrations", "startupSeeding" },
            Counts = new Dictionary<string, int>
            {
                ["productionClasses"] = classRecords.Count,
                ["callSites"] = siteRecords.Count,
                ["unresolvedSites"] = unresolvedRecords.Count,
                ["compileErrors"] = compileErrors,
                ["contexts"] = contexts.Count,
                ["entities"] = entityCount,
                ["persistenceOperations"] = operations.Count,
                ["reads"] = operations.Count(o => o.Category == OperationCategory.Read && o.SupportStatus == OperationSupportStatus.Supported),
                ["writesA"] = operations.Count(o => o.Category == OperationCategory.WriteA && o.SupportStatus == OperationSupportStatus.Supported),
                ["writesB"] = operations.Count(o => o.Category == OperationCategory.WriteB && o.SupportStatus == OperationSupportStatus.Supported),
                ["unresolvedOperations"] = operations.Count(o => o.Category == OperationCategory.Unresolved),
                ["unsupportedOperations"] = operations.Count(o => o.Category == OperationCategory.Unsupported),
                ["accessesE"] = inventories.AccessesE.Count,
                ["accessesT"] = inventories.AccessesT.Count,
                ["writersE"] = inventories.WritersE.Count,
                ["writersT"] = inventories.WritersT.Count,
                ["persistenceDiagnostics"] = persistence.Diagnostics.Count,
            },
            InputHashes = InputHashes(productionProjects, compilations, rootPath),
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
        File.WriteAllText(Path.Combine(options.OutDirectory, "manifest.json"), JsonSerializer.Serialize(manifest, JsonPretty), new UTF8Encoding(false));

        WriteJsonl(Path.Combine(options.OutDirectory, "contexts.jsonl"), contexts.Select(c => new
        {
            ContextId = c.ContextId.Key,
            Project = c.Project.Name,
            Symbol = ProductionClassScanner.SymbolName(c.ContextSymbol),
            Abstract = c.IsAbstract,
            EntityCount = c.Entities.Count,
            File = c.SourceLocation.File,
            Span = SpanOf(c.SourceLocation),
            Line = c.SourceLocation.StartLine,
        }));
        WriteJsonl(Path.Combine(options.OutDirectory, "entities.jsonl"), contexts
            .SelectMany(c => c.Entities)
            .OrderBy(e => e.EntityId.ContextId.Key, StringComparer.Ordinal)
            .ThenBy(e => e.EntityId.EntityType, StringComparer.Ordinal)
            .Select(e => new
            {
                ContextId = e.EntityId.ContextId.Key,
                EntityId = e.EntityId.Key,
                EntityType = e.EntityId.EntityType,
                EntityClrType = ProductionClassScanner.SymbolName(e.EntitySymbol),
                DbSetProperty = e.DbSetPropertyName,
                DiscoveryMethod = e.DiscoveryMethod,
                MappedProperties = e.MappedProperties,
                File = e.DbSetLocation.File,
                Span = SpanOf(e.DbSetLocation),
                Line = e.DbSetLocation.StartLine,
            }));
        WriteJsonl(Path.Combine(options.OutDirectory, "operations.jsonl"), operations);
        WriteJsonl(Path.Combine(options.OutDirectory, "tracking-evidence.jsonl"), persistence.Evidence);
        WriteJsonl(Path.Combine(options.OutDirectory, "persistence-diagnostics.jsonl"), persistence.Diagnostics.Concat(uncertainDiagnostics));

        WriteAccessCsv(Path.Combine(options.OutDirectory, "accesses-E.csv"), ExtractionRule.E, inventories.AccessesE, operations);
        WriteAccessCsv(Path.Combine(options.OutDirectory, "accesses-T.csv"), ExtractionRule.T, inventories.AccessesT, operations);
        WriteWriterCsv(Path.Combine(options.OutDirectory, "writers-E.csv"), ExtractionRule.E, inventories.WritersE, operations, includeB: false);
        WriteWriterCsv(Path.Combine(options.OutDirectory, "writers-T.csv"), ExtractionRule.T, inventories.WritersT, operations, includeB: true);

        File.WriteAllText(
            Path.Combine(options.OutDirectory, "persistence-summary.json"),
            JsonSerializer.Serialize(summaries, JsonPretty),
            new UTF8Encoding(false));

        if (options.DocumentManifest is not null)
        {
            await CompiledDocuments.ExportAsync(options.DocumentManifest, manifest, session, classes, rootPath);
        }

        return new ExtractionResult
        {
            Classes = classRecords,
            Sites = siteRecords,
            Unresolved = unresolvedRecords,
            Manifest = manifest,
            CompileErrors = compileErrors,
            PersistenceOperations = operations,
            TrackingEvidence = persistence.Evidence.ToList(),
            PersistenceDiagnostics = persistence.Diagnostics.ToList(),
            DiscoveredContexts = contexts,
            AccessesE = inventories.AccessesE,
            AccessesT = inventories.AccessesT,
            WritersE = inventories.WritersE,
            WritersT = inventories.WritersT,
        };
    }

    // ---- Stage 2 pipeline ---------------------------------------------------------

    private static List<DiscoveredContext> DiscoverContexts(
        List<Project> productionProjects,
        Dictionary<ProjectId, Compilation> compilations,
        string rootPath)
    {
        var all = new List<DiscoveredContext>();
        foreach (var project in productionProjects)
        {
            if (!compilations.TryGetValue(project.Id, out var compilation)) continue;
            var discovery = new DbContextDiscovery(compilation, project, rootPath);
            all.AddRange(discovery.Discover());
        }

        DbContextDiscovery.MergeInheritedEntities(all);

        return all
            .GroupBy(c => c.ContextId.Key, StringComparer.Ordinal)
            .Select(g => g.First())
            .OrderBy(c => c.ContextId.Key, StringComparer.Ordinal)
            .ToList();
    }

    private static PersistenceAnalysisResult RunPersistenceAnalysis(
        List<ProductionClass> classes,
        Dictionary<ProjectId, Compilation> compilations,
        List<DiscoveredContext> contexts,
        string rootPath)
    {
        var detector = new PersistenceOperationDetector(contexts, rootPath);
        foreach (var cls in classes)
        {
            if (!compilations.TryGetValue(cls.Project.Id, out var compilation)) continue;
            foreach (var (method, model, root) in MethodRoots(cls, compilation))
            {
                detector.AnalyzeMethod(cls, method, model, root);
            }
        }

        return detector.Finish();
    }

    /// <summary>
    /// Enumerates the operation roots of every method-like member of a production class:
    /// declared methods and constructors, property accessors, and expression-bodied members.
    /// Field/property initializers are not persistence-analyzed (documented limitation).
    /// </summary>
    private static IEnumerable<(IMethodSymbol Method, SemanticModel Model, IOperation Root)> MethodRoots(
        ProductionClass cls, Compilation compilation)
    {
        var methods = new List<IMethodSymbol>();
        foreach (var member in cls.Symbol.GetMembers())
        {
            if (member is IMethodSymbol method) methods.Add(method);
            if (member is IPropertySymbol property)
            {
                if (property.GetMethod is not null) methods.Add(property.GetMethod);
                if (property.SetMethod is not null) methods.Add(property.SetMethod);
            }
        }

        foreach (var method in methods)
        {
            var allowed = method.MethodKind switch
            {
                MethodKind.Ordinary => true,
                MethodKind.Constructor => true,
                MethodKind.StaticConstructor => true,
                MethodKind.Conversion => true,
                MethodKind.UserDefinedOperator => true,
                MethodKind.Destructor => true,
                MethodKind.PropertyGet => true,
                MethodKind.PropertySet => true,
                _ => false,
            };
            if (!allowed) continue;

            foreach (var reference in method.DeclaringSyntaxReferences)
            {
                var syntax = reference.GetSyntax();
                var model = compilation.GetSemanticModel(syntax.SyntaxTree);
                IOperation? root = syntax switch
                {
                    // Valid operation roots: method bodies, constructors, accessors and the other
                    // supported operations. GetOperation on the declaration returns the parentless
                    // operation root (MethodBodyOperation / ConstructorBodyOperation) that
                    // ControlFlowGraph.Create accepts; the bare body block carries a parent.
                    BaseMethodDeclarationSyntax => model.GetOperation(syntax),
                    AccessorDeclarationSyntax => model.GetOperation(syntax),
                    _ => model.GetOperation(syntax),
                };
                if (root is not null) yield return (method, model, root);
            }
        }
    }

    private sealed class Inventories
    {
        public required List<AccessIdentity> AccessesE { get; init; }
        public required List<AccessIdentity> AccessesT { get; init; }
        public required List<WriterIdentity> WritersE { get; init; }
        public required List<WriterIdentity> WritersT { get; init; }
    }

    /// <summary>
    /// Builds the Rule E and Rule T class–entity inventories. For each class, Ai is the set of
    /// accessed entities (reads plus writes under the rule) and Wi the set of written entities,
    /// so Wi is a subset of Ai by construction. A writer is a distinct class–entity pair;
    /// supporting operation sites are preserved in the CSV exports.
    /// </summary>
    private static Inventories BuildInventories(List<PersistenceOperation> operations)
    {
        static bool IsSupported(PersistenceOperation o) => o.SupportStatus == OperationSupportStatus.Supported;
        static bool IsRead(PersistenceOperation o) => o.Category == OperationCategory.Read;
        static bool IsWriteA(PersistenceOperation o) => o.Category == OperationCategory.WriteA;
        static bool IsWriteB(PersistenceOperation o) => o.Category == OperationCategory.WriteB;

        List<AccessIdentity> Access(Func<PersistenceOperation, bool>[] predicates) => operations
            .Where(o => IsSupported(o) && predicates.Any(p => p(o)))
            .Select(o => new AccessIdentity { ClassId = o.ClassId, EntityId = o.EntityId })
            .GroupBy(a => a.Key, StringComparer.Ordinal)
            .Select(g => g.First())
            .OrderBy(a => a.ClassId, StringComparer.Ordinal)
            .ThenBy(a => a.EntityId, StringComparer.Ordinal)
            .ToList();

        List<WriterIdentity> Writers(Func<PersistenceOperation, bool>[] predicates) => operations
            .Where(o => IsSupported(o) && predicates.Any(p => p(o)))
            .Select(o => new WriterIdentity { ClassId = o.ClassId, EntityId = o.EntityId })
            .GroupBy(w => w.Key, StringComparer.Ordinal)
            .Select(g => g.First())
            .OrderBy(w => w.EntityId, StringComparer.Ordinal)
            .ThenBy(w => w.ClassId, StringComparer.Ordinal)
            .ToList();

        return new Inventories
        {
            AccessesE = Access(new Func<PersistenceOperation, bool>[] { IsRead, IsWriteA }),
            AccessesT = Access(new Func<PersistenceOperation, bool>[] { IsRead, IsWriteA, IsWriteB }),
            WritersE = Writers(new Func<PersistenceOperation, bool>[] { IsWriteA }),
            WritersT = Writers(new Func<PersistenceOperation, bool>[] { IsWriteA, IsWriteB }),
        };
    }

    private static IEnumerable<PersistenceSummary> BuildSummaries(
        ExtractionRule rule,
        List<DiscoveredContext> contexts,
        List<PersistenceOperation> allOperations,
        int accessCount,
        int writerCount,
        IEnumerable<PersistenceOperation> supportedInRule,
        IReadOnlyList<ExtractionDiagnostic> diagnostics)
    {
        var supported = supportedInRule.ToList();
        var byKind = supported
            .GroupBy(o => o.OperationKind, StringComparer.Ordinal)
            .OrderBy(g => g.Key, StringComparer.Ordinal)
            .ToDictionary(g => g.Key, g => g.Count(), StringComparer.Ordinal);
        var byCategory = supported
            .GroupBy(o => o.Category.ToString(), StringComparer.Ordinal)
            .OrderBy(g => g.Key, StringComparer.Ordinal)
            .ToDictionary(g => g.Key, g => g.Count(), StringComparer.Ordinal);

        yield return new PersistenceSummary
        {
            Rule = rule,
            ContextCount = contexts.Count,
            EntityCount = contexts.Sum(c => c.Entities.Count),
            OperationCount = supported.Count,
            ReadCount = supported.Count(o => o.Category == OperationCategory.Read),
            WriteACount = supported.Count(o => o.Category == OperationCategory.WriteA),
            WriteBCount = supported.Count(o => o.Category == OperationCategory.WriteB),
            UnresolvedCount = allOperations.Count(o => o.Category == OperationCategory.Unresolved),
            WriterCount = writerCount,
            AccessCount = accessCount,
            OperationsByKind = byKind,
            OperationsByCategory = byCategory,
            Diagnostics = diagnostics.ToList(),
        };
    }

    // ---- exports -------------------------------------------------------------------

    private static string SpanOf(SourceLocation location) =>
        $"{location.StartLine}:{location.StartColumn}-{location.EndLine}:{location.EndColumn}";

    private static string CsvEscape(string? value)
    {
        var text = value ?? "";
        if (text.IndexOfAny(new[] { ',', '"', '\n', '\r' }) < 0) return text;
        return "\"" + text.Replace("\"", "\"\"") + "\"";
    }

    private static void WriteCsv(string path, IEnumerable<string[]> rows)
    {
        using var writer = new StreamWriter(path, append: false, new UTF8Encoding(false)) { NewLine = "\n" };
        foreach (var row in rows)
        {
            writer.WriteLine(string.Join(",", row.Select(CsvEscape)));
        }
    }

    private static void WriteAccessCsv(string path, ExtractionRule rule, List<AccessIdentity> accesses, List<PersistenceOperation> operations)
    {
        var contextByEntity = operations
            .Where(o => o.EntityId.Length > 0)
            .GroupBy(o => o.EntityId, StringComparer.Ordinal)
            .ToDictionary(g => g.Key, g => g.First().ContextId, StringComparer.Ordinal);

        var rows = new List<string[]> { new[] { "Rule", "ClassId", "ContextId", "EntityId" } };
        foreach (var access in accesses)
        {
            rows.Add(new[]
            {
                rule.ToString(),
                access.ClassId,
                contextByEntity.TryGetValue(access.EntityId, out var contextId) ? contextId : "",
                access.EntityId,
            });
        }

        WriteCsv(path, rows);
    }

    private static void WriteWriterCsv(string path, ExtractionRule rule, List<WriterIdentity> writers, List<PersistenceOperation> operations, bool includeB)
    {
        bool Relevant(PersistenceOperation o) =>
            o.SupportStatus == OperationSupportStatus.Supported
            && (o.Category == OperationCategory.WriteA || (includeB && o.Category == OperationCategory.WriteB));

        var rows = new List<string[]> { new[] { "Rule", "ContextId", "EntityId", "WriterClassId", "SupportingOperationIds" } };
        foreach (var writer in writers)
        {
            var supporting = operations
                .Where(o => Relevant(o) && o.ClassId == writer.ClassId && o.EntityId == writer.EntityId)
                .Select(o => o.OperationId)
                .OrderBy(id => id, StringComparer.Ordinal)
                .ToList();
            var contextId = operations.FirstOrDefault(o => o.EntityId == writer.EntityId)?.ContextId ?? "";
            rows.Add(new[]
            {
                rule.ToString(),
                contextId,
                writer.EntityId,
                writer.ClassId,
                string.Join(";", supporting),
            });
        }

        WriteCsv(path, rows);
    }

    // ---- manifest helpers ------------------------------------------------------------

    private static Dictionary<string, string> InputHashes(List<Project> projects, Dictionary<ProjectId, Compilation> compilations, string rootPath)
    {
        var result = new Dictionary<string, string>(StringComparer.Ordinal);
        foreach (var project in projects.OrderBy(p => p.Name, StringComparer.Ordinal))
        {
            if (!compilations.TryGetValue(project.Id, out var compilation)) continue;
            var paths = compilation.SyntaxTrees
                .Select(t => t.FilePath)
                .Where(p => !string.IsNullOrEmpty(p))
                .Distinct(StringComparer.Ordinal)
                .OrderBy(p => p, StringComparer.Ordinal)
                .ToList();
            if (paths.Count == 0) continue;

            using var sha = SHA256.Create();
            foreach (var path in paths)
            {
                try
                {
                    var relative = ProductionClassScanner.Relative(rootPath, path);
                    var header = Encoding.UTF8.GetBytes(relative + "\n");
                    sha.TransformBlock(header, 0, header.Length, null, 0);
                    var bytes = File.ReadAllBytes(path);
                    sha.TransformBlock(bytes, 0, bytes.Length, null, 0);
                }
                catch (IOException)
                {
                    // Unreadable source file: skip it; compile errors are already counted separately.
                }
                catch (UnauthorizedAccessException)
                {
                }
            }

            sha.TransformFinalBlock(Array.Empty<byte>(), 0, 0);
            result[project.Name] = Convert.ToHexString(sha.Hash!).ToLowerInvariant();
        }

        return result;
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

    private static Dictionary<string, string> Versions(Dictionary<ProjectId, Compilation> compilations)
    {
        var roslyn = typeof(Microsoft.CodeAnalysis.CSharp.CSharpCompilation).Assembly.GetName().Version?.ToString() ?? "unknown";
        var versions = new Dictionary<string, string>(StringComparer.Ordinal)
        {
            ["dotnetRuntime"] = Environment.Version.ToString(),
            ["roslyn"] = roslyn,
            ["extractor"] = typeof(ExtractionService).Assembly.GetName().Version?.ToString() ?? "unknown",
        };

        foreach (var compilation in compilations.Values)
        {
            var efAssembly = compilation.GetTypeByMetadataName(EfCoreSymbols.DbContextType)?.ContainingAssembly?.Identity;
            if (efAssembly is not null)
            {
                versions["microsoftEntityFrameworkCore"] = $"{efAssembly.Name} {efAssembly.Version}";
                break;
            }
        }

        return versions;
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
