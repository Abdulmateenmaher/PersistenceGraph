using System.Security.Cryptography;
using System.Text.Json;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp.Syntax;

namespace PersistenceGraph.Extractor;

/// <summary>Optional sidecar from the same loaded workspace. Never infer compilation from a directory walk.</summary>
internal static class CompiledDocuments
{
    public static async Task ExportAsync(string path, Core.Manifest manifest, WorkspaceSession session,
        List<ProductionClass> classes, string root)
    {
        var scanner = new ProductionClassScanner();
        var production = scanner.ProductionProjects(session.Solution, session.RootProjectId)
            .Select(p => p.Id).ToHashSet();
        var rows = new List<object>();
        var declarations = classes.SelectMany(c => c.Declarations.Select(d => (c, d)))
            .ToLookup(pair => (pair.c.Project.Id, pair.d.File));
        foreach (var project in session.Solution.Projects.OrderBy(p => p.FilePath, StringComparer.Ordinal))
        {
            var projectFile = ProductionClassScanner.Relative(root, project.FilePath!);
            var compilation = await project.GetCompilationAsync() ?? throw new InvalidDataException(project.Name);
            var framework = compilation.Assembly.GetAttributes()
                .FirstOrDefault(a => a.AttributeClass?.Name == "TargetFrameworkAttribute")
                ?.ConstructorArguments.FirstOrDefault().Value?.ToString();
            foreach (var doc in project.Documents.OrderBy(d => d.FilePath, StringComparer.Ordinal))
            {
                if (doc.FilePath is null) throw new InvalidDataException(doc.Name);
                var file = ProductionClassScanner.Relative(root, doc.FilePath);
                if (Path.IsPathRooted(file)) throw new InvalidDataException("External document requires scope review.");
                var tree = await doc.GetSyntaxTreeAsync() ?? throw new InvalidDataException(file);
                if (!compilation.ContainsSyntaxTree(tree)) throw new InvalidDataException(file);
                var model = compilation.GetSemanticModel(tree);
                var exclusions = new SortedSet<string>(StringComparer.Ordinal);
                if (!production.Contains(project.Id))
                    exclusions.Add(scanner.IsTestProject(project) ? "testProject" : "outsideBuildScope");
                else
                {
                    foreach (var node in (await tree.GetRootAsync()).DescendantNodes().OfType<TypeDeclarationSyntax>())
                    {
                        if (model.GetDeclaredSymbol(node) is INamedTypeSymbol type &&
                            scanner.IsExcluded(type, project, root, out var reason)) exclusions.Add(reason);
                    }
                }
                var bytes = await File.ReadAllBytesAsync(doc.FilePath);
                using var stream = new MemoryStream(bytes);
                var disk = Microsoft.CodeAnalysis.Text.SourceText.From(stream, tree.Encoding);
                if (!disk.ContentEquals(await tree.GetTextAsync())) throw new InvalidDataException($"Stale document {file}");
                rows.Add(new
                {
                    File = file, Project = project.Name, ProjectFile = projectFile, Framework = framework,
                    Sha256 = Convert.ToHexString(SHA256.HashData(bytes)).ToLowerInvariant(),
                    Exclusions = exclusions,
                    Declarations = declarations[(project.Id, file)].Select(pair => new
                    {
                        pair.c.ClassId, Location = pair.d,
                        RequestHandler = pair.c.Symbol.AllInterfaces.Any(i =>
                            i.Name == "IRequestHandler" && i.ContainingNamespace.ToDisplayString() == "MediatR")
                    })
                });
            }
        }
        var failures = session.Workspace.Diagnostics.Where(d => d.Kind == WorkspaceDiagnosticKind.Failure)
            .Select(d => d.Message).ToArray();
        await using var output = new FileStream(path, FileMode.CreateNew, FileAccess.Write);
        await JsonSerializer.SerializeAsync(output, new
        {
            manifest.Case, manifest.Commit, RootProject = ProductionClassScanner.Relative(root,
                session.Solution.GetProject(session.RootProjectId)!.FilePath!),
            Failures = failures, Documents = rows
        });
    }
}
