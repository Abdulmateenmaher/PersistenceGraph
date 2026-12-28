using System.Text.RegularExpressions;
using Microsoft.CodeAnalysis;

namespace PersistenceGraph.Extractor;

public sealed record ProductionClass(string ClassId, INamedTypeSymbol Symbol, Project Project, IReadOnlyList<DeclarationLocation> Declarations);

public sealed record DeclarationLocation(string File, int StartLine, int StartColumn, int EndLine, int EndColumn);

/// <summary>
/// Identifies production classes in the root project and its production project references.
/// Excludes interfaces, record structs, test projects, generated code, external libraries, migrations and startup seeding.
/// </summary>
public sealed class ProductionClassScanner
{
    public const string ReasonInterface = "interface";
    public const string ReasonRecordStruct = "recordStruct";
    public const string ReasonTestProject = "testProject";
    public const string ReasonGenerated = "generated";
    public const string ReasonExternal = "external";
    public const string ReasonMigrations = "migrations";
    public const string ReasonStartupSeeding = "startupSeeding";

    private static readonly Regex GeneratedFile = new("\\.(g|designer|generated)\\.cs$|\\.AssemblyAttributes\\.cs$|^AssemblyInfo\\.cs$", RegexOptions.IgnoreCase | RegexOptions.Compiled);

    // Mirrors the pilot-inventory file-level rule (pilot_inventory._STARTUP_FILENAMES):
    // a file named exactly Program.cs or Startup.cs (case-insensitive) is startup seeding.
    private static readonly Regex StartupSeedingFile = new("^(Program|Startup)\\.cs$", RegexOptions.IgnoreCase | RegexOptions.Compiled);

    public List<ProductionClass> Scan(Solution solution, ProjectId rootId, string rootPath)
    {
        var productionProjects = ProductionProjects(solution, rootId);
        var classes = new List<ProductionClass>();
        foreach (var project in productionProjects)
        {
            var compilation = project.GetCompilationAsync().GetAwaiter().GetResult();
            if (compilation is null) continue;
            foreach (var type in AllClassSymbols(compilation.GlobalNamespace))
            {
                if (type.TypeKind != TypeKind.Class) continue;
                // A type is owned by this project only when at least one declaring syntax tree belongs
                // to this compilation; referenced projects are walked under their own project instead.
                if (!type.DeclaringSyntaxReferences.Any(reference => compilation.ContainsSyntaxTree(reference.SyntaxTree))) continue;
                if (IsExcluded(type, project, rootPath, out _)) continue;
                var declarations = DeclarationsOf(type, rootPath);
                if (declarations.Count == 0) continue;
                var classId = project.Name + "|" + SymbolName(type);
                classes.Add(new ProductionClass(classId, type, project, declarations));
            }
        }

        classes.Sort((a, b) => string.CompareOrdinal(a.ClassId, b.ClassId));
        return classes;
    }

    public List<Project> ProductionProjects(Solution solution, ProjectId rootId)
    {
        var result = new List<Project>();
        var seen = new HashSet<ProjectId>();
        var queue = new Queue<ProjectId>();
        queue.Enqueue(rootId);
        while (queue.Count > 0)
        {
            var id = queue.Dequeue();
            if (!seen.Add(id)) continue;
            var project = solution.GetProject(id);
            if (project is null) continue;
            if (IsTestProject(project)) continue;
            result.Add(project);
            foreach (var pr in project.ProjectReferences)
            {
                if (pr.ProjectId != null) queue.Enqueue(pr.ProjectId);
            }
        }

        result.Sort((a, b) => string.CompareOrdinal(a.Name, b.Name));
        return result;
    }

    public bool IsTestProject(Project project) =>
        project.Name.Contains("Tests", StringComparison.OrdinalIgnoreCase) ||
        (project.FilePath is not null && File.ReadAllText(project.FilePath).Contains("Microsoft.NET.Test.Sdk", StringComparison.Ordinal));

    private static IEnumerable<INamedTypeSymbol> AllClassSymbols(INamespaceSymbol ns)
    {
        foreach (var member in ns.GetMembers())
        {
            if (member is INamespaceSymbol child)
            {
                foreach (var t in AllClassSymbols(child)) yield return t;
            }
            else if (member is INamedTypeSymbol type)
            {
                yield return type;
                foreach (var nested in Nested(type)) yield return nested;
            }
        }
    }

    private static IEnumerable<INamedTypeSymbol> Nested(INamedTypeSymbol type)
    {
        foreach (var member in type.GetMembers())
        {
            if (member is INamedTypeSymbol nested)
            {
                yield return nested;
                foreach (var deeper in Nested(nested)) yield return deeper;
            }
        }
    }

    public bool IsExcluded(INamedTypeSymbol type, Project project, string rootPath, out string reason)
    {
        reason = ReasonInterface;
        if (type.TypeKind == TypeKind.Interface) return true;
        reason = ReasonRecordStruct;
        if (type.IsRecord && type.TypeKind == TypeKind.Struct) return true;
        reason = ReasonTestProject;
        if (IsTestProject(project)) return true;
        reason = ReasonGenerated;
        if (HasGeneratedCode(type) || DeclarationsOf(type, rootPath).Any(d => GeneratedFile.IsMatch(Path.GetFileName(d.File)))) return true;
        reason = ReasonExternal;
        if (DeclarationsOf(type, rootPath).Count == 0) return true;
        reason = ReasonMigrations;
        if (IsMigration(type)) return true;
        reason = ReasonStartupSeeding;
        // Approved exclusion (protocol/source-exclusions.json, "Startup seeding classes"):
        // the file-level rule excludes the whole entry-point file, so a class declared in
        // Program.cs/Startup.cs — including a partial class with any declaration there —
        // cannot be a graph node. The class *name* alone never excludes (a class named
        // Program/Startup declared in another file remains a production class).
        if (DeclarationsOf(type, rootPath).Any(d => StartupSeedingFile.IsMatch(Path.GetFileName(d.File)))) return true;
        reason = "";
        return false;
    }

    private static bool IsMigration(INamedTypeSymbol type)
    {
        var current = type.BaseType;
        while (current is not null)
        {
            if (current.ToDisplayString().Contains("Microsoft.EntityFrameworkCore.Migrations.Migration")) return true;
            current = current.BaseType;
        }

        return false;
    }

    private static bool HasGeneratedCode(INamedTypeSymbol type)
    {
        foreach (var attr in type.GetAttributes())
        {
            var name = attr.AttributeClass?.ToDisplayString() ?? "";
            if (name.Contains("GeneratedCode") || name.Contains("DebuggerNonUserCode")) return true;
        }

        return false;
    }

    public static string SymbolName(INamedTypeSymbol type) => type.ToDisplayString(SymbolDisplayFormat.FullyQualifiedFormat.WithGlobalNamespaceStyle(SymbolDisplayGlobalNamespaceStyle.Omitted));

    public IReadOnlyList<DeclarationLocation> DeclarationsOf(INamedTypeSymbol type, string rootPath)
    {
        var list = new List<DeclarationLocation>();
        foreach (var reference in type.DeclaringSyntaxReferences)
        {
            var node = reference.GetSyntax();
            var location = node.GetLocation();
            if (!location.IsInSource) continue;
            var lineSpan = location.GetLineSpan();
            var file = Relative(rootPath, lineSpan.Path);
            list.Add(new DeclarationLocation(file, lineSpan.StartLinePosition.Line + 1, lineSpan.StartLinePosition.Character + 1, lineSpan.EndLinePosition.Line + 1, lineSpan.EndLinePosition.Character + 1));
        }

        list.Sort((a, b) =>
        {
            var c = string.CompareOrdinal(a.File, b.File);
            if (c != 0) return c;
            return a.StartLine.CompareTo(b.StartLine);
        });
        return list;
    }

    public static string Relative(string rootPath, string path)
    {
        var root = Path.GetFullPath(rootPath).TrimEnd(Path.DirectorySeparatorChar) + Path.DirectorySeparatorChar;
        var full = Path.GetFullPath(path);
        return full.StartsWith(root, StringComparison.OrdinalIgnoreCase)
            ? full.Substring(root.Length).Replace('\\', '/')
            : full.Replace('\\', '/');
    }
}
