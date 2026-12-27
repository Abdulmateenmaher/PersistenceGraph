using System.Text.RegularExpressions;

namespace PersistenceGraph.Core;

/// <summary>Stable identity for a mapped entity: DbContext identity + fully qualified mapped entity type.</summary>
public sealed record EntityId
{
    private static readonly Regex ProjectPattern = new("^[A-Za-z0-9_.\\-]+$", RegexOptions.Compiled);

    public EntityId(ContextId contextId, string entityType)
    {
        ContextId = contextId ?? throw new ArgumentNullException(nameof(contextId));
        if (string.IsNullOrWhiteSpace(entityType)) throw new ArgumentException("Entity type must be non-empty.", nameof(entityType));
        ContextId = contextId;
        EntityType = entityType;
        Key = contextId.Key + "|" + entityType;
    }

    public ContextId ContextId { get; }

    public string EntityType { get; }

    public string Key { get; }

    public override string ToString() => Key;

    public static EntityId Parse(string key)
    {
        // Format: project|contextSymbol|entityType (entityType may contain | in nested types, so split first 2 only)
        var firstPipe = key.IndexOf('|');
        if (firstPipe < 0) throw new ArgumentException($"EntityId '{key}' must contain 'project|context|entityType'.", nameof(key));
        var secondPipe = key.IndexOf('|', firstPipe + 1);
        if (secondPipe < 0) throw new ArgumentException($"EntityId '{key}' must contain 'project|context|entityType'.", nameof(key));
        var contextKey = key.Substring(0, secondPipe);
        var entityType = key.Substring(secondPipe + 1);
        return new EntityId(ContextId.Parse(contextKey), entityType);
    }
}