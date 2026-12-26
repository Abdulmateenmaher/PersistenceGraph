namespace PersistenceGraph.Core;

/// <summary>manifest.json evidence record.</summary>
public sealed record Manifest
{
    public required string Case { get; init; }

    public string? Commit { get; init; }

    public string? Licence { get; init; }

    public required string BuildRoot { get; init; }

    public required Dictionary<string, string> Versions { get; init; } = new();

    public required List<string> Exclusions { get; init; } = new();

    public required Dictionary<string, int> Counts { get; init; } = new();

    public string? Notes { get; init; }
}
