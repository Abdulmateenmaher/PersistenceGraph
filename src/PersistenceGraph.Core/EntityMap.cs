using System.Text.Json.Serialization;

namespace PersistenceGraph.Core;

/// <summary>Mapping information for a single entity within a DbContext.</summary>
public sealed record EntityMap
{
    public required ContextId ContextId { get; init; }
    public required string EntityType { get; init; }
    public required string EntityClrType { get; init; }
    public required string DbSetProperty { get; init; }
    public required SourceLocation SourceLocation { get; init; }
    public IReadOnlyList<string> MappedProperties { get; init; } = new List<string>();
    public string? DiscoveryMethod { get; init; } // "DbSet", "Set", "FluentApi", "Convention"
}

/// <summary>The category of a persistence operation.</summary>
public enum OperationCategory
{
    Read,
    WriteA,       // explicit write (Add, Update, Remove, ExecuteUpdate, etc.)
    WriteB,       // tracked modification (property change + SaveChanges)
    Unresolved,   // Category U: uncertain evidence, never counted as a confirmed write
    Unsupported,  // confirmed database operation outside the supported families (e.g. raw SQL)
}

/// <summary>The support status of a persistence operation.</summary>
public enum OperationSupportStatus
{
    Supported,
    Unsupported,
    Unresolved,
}

/// <summary>Extraction rule: E = explicit-only, T = tracked-inclusive.</summary>
public enum ExtractionRule
{
    E,
    T,
}

/// <summary>Tracking evidence for a Category B (tracked) write episode, or for an unresolved tracked-modification attempt.</summary>
public sealed record TrackingEvidence
{
    /// <summary>Stable evidence identifier (track-0001, ...), assigned deterministically at export time.</summary>
    public required string Key { get; init; }             // assigned by the extractor after deterministic ordering

    public required string RetrievalSite { get; init; }   // where the tracked entity was retrieved ("file:start-end")
    public required SourceLocation RetrievalLocation { get; init; }
    public required string LocalInstance { get; init; }   // variable/parameter holding the tracked instance
    public required string EntityId { get; init; }        // mapped entity of the tracked instance ("" when unknown)
    public required string ContextId { get; init; }       // context of the tracked retrieval ("" when unknown)
    public required IReadOnlyList<string> ModifiedProperties { get; init; } = new List<string>();
    public IReadOnlyList<SourceLocation> ModificationLocations { get; init; } = new List<SourceLocation>();
    public required string SaveSite { get; init; }        // where SaveChanges/SaveChangesAsync was called ("file:start-end"; "" when no save exists)
    public required SourceLocation SaveLocation { get; init; }
    public required bool SameContext { get; init; }
    public required bool FeasiblePath { get; init; }
    public string? UnresolvedReason { get; init; }        // set for Category U tracked-modification episodes
    public IReadOnlyList<string> SupportingEvidence { get; init; } = new List<string>();
}

/// <summary>One persistence operation record for operations.jsonl.</summary>
public sealed record PersistenceOperation
{
    public required string OperationId { get; init; }
    /// <summary>Revision-scoped identity of a direct tracked episode, independent of export order.</summary>
    [System.Text.Json.Serialization.JsonIgnore(Condition = System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingNull)]
    public string? EpisodeId { get; init; }
    public required string ClassId { get; init; }
    public required string MethodId { get; init; }
    public required string ContextId { get; init; }
    public required string EntityId { get; init; }
    public required OperationCategory Category { get; init; }
    public required string OperationKind { get; init; }      // Find, ToList, Add, Update, etc.
    public required string ApiSignature { get; init; }       // e.g. "DbSet{T}.ToListAsync()"
    public required string File { get; init; }
    public required string Span { get; init; }
    public required int Line { get; init; }
    public required OperationSupportStatus SupportStatus { get; init; }
    public string? TrackingEvidenceKey { get; init; }        // references tracking-evidence.jsonl
    public string? SaveEvidence { get; init; }
    public required string ResolutionStatus { get; init; }   // Resolved, Unresolved, Ambiguous, Unsupported
    public string? DiagnosticReason { get; init; }

    /// <summary>
    /// All supporting source locations for this operation. For a Category B episode this contains every
    /// property-modification site grouped into the episode; for other operations it is empty.
    /// </summary>
    public IReadOnlyList<SourceLocation> EvidenceLocations { get; init; } = new List<SourceLocation>();
}

/// <summary>Writer identity: class identity + entity identity.</summary>
public sealed record WriterIdentity
{
    public required string ClassId { get; init; }
    public required string EntityId { get; init; }
    public string Key => ClassId + "|" + EntityId;
}

/// <summary>Access identity: class identity + entity identity (for reads).</summary>
public sealed record AccessIdentity
{
    public required string ClassId { get; init; }
    public required string EntityId { get; init; }
    public string Key => ClassId + "|" + EntityId;
}

/// <summary>Extraction diagnostic record for persistence-diagnostics.jsonl.</summary>
public sealed record ExtractionDiagnostic
{
    public required string Severity { get; init; }   // Error, Warning, Info
    public required string Message { get; init; }
    public required string File { get; init; }
    public required int Line { get; init; }
    public required string Reason { get; init; }
    public string? Evidence { get; init; }
}

/// <summary>Persistence summary for persistence-summary.json.</summary>
public sealed record PersistenceSummary
{
    public required ExtractionRule Rule { get; init; }
    public required int ContextCount { get; init; }
    public required int EntityCount { get; init; }
    public required int OperationCount { get; init; }
    public required int ReadCount { get; init; }
    public required int WriteACount { get; init; }
    public required int WriteBCount { get; init; }
    public required int UnresolvedCount { get; init; }
    public required int WriterCount { get; init; }
    public required int AccessCount { get; init; }
    public required Dictionary<string, int> OperationsByKind { get; init; } = new();
    public required Dictionary<string, int> OperationsByCategory { get; init; } = new();
    public List<ExtractionDiagnostic> Diagnostics { get; init; } = new();
}
