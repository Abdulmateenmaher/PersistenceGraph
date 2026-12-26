namespace PersistenceGraph.Core;

/// <summary>One unresolved site record for unresolved.jsonl.</summary>
public sealed record UnresolvedRecord
{
    public required string Location { get; init; }

    public required string Reason { get; init; }

    public required string Evidence { get; init; }
}
