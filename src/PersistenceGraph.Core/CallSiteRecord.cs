namespace PersistenceGraph.Core;

/// <summary>One directed direct-call site record for calls.jsonl.</summary>
public sealed record CallSiteRecord
{
    public required string SiteId { get; init; }

    public required string Caller { get; init; }

    public required string Target { get; init; }

    public required string Method { get; init; }

    public required string Dispatch { get; init; }

    public required string CallKind { get; init; }

    public required string File { get; init; }

    public required string Span { get; init; }

    public required int Line { get; init; }
}
