using Microsoft.Build.Locator;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.MSBuild;

namespace PersistenceGraph.Extractor;

/// <summary>An open MSBuild workspace together with the loaded solution and the selected root project.</summary>
public sealed record WorkspaceSession : IDisposable
{
    public required MSBuildWorkspace Workspace { get; init; }

    public required Solution Solution { get; init; }

    public required ProjectId RootProjectId { get; init; }

    public void Dispose() => Workspace.Dispose();
}

/// <summary>
/// Loads an MSBuild project or solution through MSBuildWorkspace. MSBuildLocator must run before any MSBuild assembly
/// is loaded, so RegisterDefaults is invoked from a single static entry point before the workspace is created.
/// </summary>
public sealed class WorkspaceLoader
{
    private static readonly object Gate = new();
    private static bool _registered;

    public static void EnsureLocator()
    {
        lock (Gate)
        {
            if (!_registered)
            {
                MSBuildLocator.RegisterDefaults();
                _registered = true;
            }
        }
    }

    public async Task<WorkspaceSession> LoadAsync(string projectOrSolution, string? rootProjectName,
        bool evaluationBuild = false)
    {
        EnsureLocator();
        var workspace = evaluationBuild
            ? MSBuildWorkspace.Create(new Dictionary<string, string>
            {
                ["Configuration"] = "Release",
                ["OpenApiGenerateDocuments"] = "false"
            })
            : MSBuildWorkspace.Create();
        workspace.SkipUnrecognizedProjects = false;
        // Referenced production projects must load as source projects (not compiled metadata) so that
        // cross-project classes, DbContexts and entities resolve from source declarations. With
        // metadata loading enabled, dependent projects would lose cross-project symbol resolution.
        workspace.LoadMetadataForReferencedProjects = false;
        Solution solution;
        ProjectId rootId;
        if (projectOrSolution.EndsWith(".sln", StringComparison.OrdinalIgnoreCase))
        {
            solution = await workspace.OpenSolutionAsync(projectOrSolution);
            Project? root = null;
            if (!string.IsNullOrWhiteSpace(rootProjectName))
            {
                root = solution.Projects.FirstOrDefault(p => string.Equals(p.Name, rootProjectName, StringComparison.OrdinalIgnoreCase))
                    ?? solution.Projects.FirstOrDefault(p => p.FilePath?.EndsWith(rootProjectName, StringComparison.OrdinalIgnoreCase) == true);
                if (root is null)
                {
                    throw new InvalidOperationException($"Root project '{rootProjectName}' was not found in the solution. Available projects: {string.Join(", ", solution.Projects.Select(p => p.Name))}.");
                }
            }
            root ??= solution.Projects.FirstOrDefault();
            if (root is null) throw new InvalidOperationException("The solution contains no project.");
            rootId = root.Id;
        }
        else
        {
            var project = await workspace.OpenProjectAsync(projectOrSolution);
            solution = project.Solution;
            rootId = project.Id;
        }

        return new WorkspaceSession { Workspace = workspace, Solution = solution, RootProjectId = rootId };
    }
}
