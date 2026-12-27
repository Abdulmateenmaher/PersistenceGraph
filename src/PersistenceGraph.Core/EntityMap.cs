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
    WriteA,      // explicit write (Add, Update, Remove, etc.)
    WriteB,      // tracked modification (property change + SaveChanges)
    Unresolved,  // uncertain evidence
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

/// <summary>Tracking evidence for a Category B (tracked) write.</summary>
public sealed record TrackingEvidence
{
    public required string RetrievalSite { get; init; }   // where the tracked entity was retrieved
    public required string LocalInstance { get; init; }   // variable/parameter holding the tracked instance
    public required IReadOnlyList<string> ModifiedProperties { get; init; } = new List<string>();
    public required string SaveSite { get; init; }        // where SaveChanges/SaveChangesAsync was called
    public required SourceLocation SaveLocation { get; init; }
    public required bool SameContext { get; init; }
    public required bool FeasiblePath { get; init; }
    public IReadOnlyList<string> SupportingEvidence { get; init; } = new List<string>();
}

/// <summary>One persistence operation record for operations.jsonl.</summary>
public sealed record PersistenceOperation
{
    public required string OperationId { get; init; }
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
    public required string ResolutionStatus { get; init; }   // Resolved, Unresolved, Ambiguous
    public string? DiagnosticReason { get; init; }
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