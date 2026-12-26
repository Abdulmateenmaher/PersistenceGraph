using System.Text.Json.Serialization;

namespace PersistenceGraph.Core;

/// <summary>One production class record for classes.jsonl.</summary>
public sealed record ClassRecord
{
    public required string ClassId { get; init; }

    public required string Project { get; init; }

    public required string Symbol { get; init; }

    public required List<DeclarationLocation> Declarations { get; init; } = new();

    [JsonIgnore] public bool IsPartial => Declarations.Count > 1;
}

public sealed record DeclarationLocation
{
    public required string File { get; init; }

    public required int StartLine { get; init; }

    public required int StartColumn { get; init; }

    public required int EndLine { get; init; }

    public required int EndColumn { get; init; }
}
