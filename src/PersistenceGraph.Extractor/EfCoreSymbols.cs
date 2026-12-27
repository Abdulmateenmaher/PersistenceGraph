using Microsoft.CodeAnalysis;

namespace PersistenceGraph.Extractor;

/// <summary>
/// Known EF Core API symbols and method-name filters used for semantic detection.
/// The name sets below are only a first-pass filter: every candidate is confirmed with
/// Roslyn semantic symbols (containing type, declaring assembly and receiver trace) before
/// an operation is recorded. Method names alone never classify a database operation.
/// </summary>
public static class EfCoreSymbols
{
    // Metadata names of the well-known types this analyzer reasons about.
    public const string DbContextType = "Microsoft.EntityFrameworkCore.DbContext";
    public const string DbSetType = "Microsoft.EntityFrameworkCore.DbSet`1";
    public const string EntityStateType = "Microsoft.EntityFrameworkCore.EntityState";
    public const string EntityEntryType = "Microsoft.EntityFrameworkCore.ChangeTracking.EntityEntry`1";
    public const string EntityEntryNonGenericType = "Microsoft.EntityFrameworkCore.ChangeTracking.EntityEntry";
    public const string ModelBuilderType = "Microsoft.EntityFrameworkCore.ModelBuilder";
    public const string QueryableType = "System.Linq.Queryable";
    public const string EnumerableType = "System.Linq.Enumerable";
    public const string IQueryableType = "System.Linq.IQueryable`1";

    // Terminal read-operation method names (Table C6 read families plus async variants).
    // A name in this set is necessary but never sufficient: the containing type and the
    // traced query source are checked semantically in PersistenceOperationDetector.
    public static readonly HashSet<string> ReadMethods = new(StringComparer.Ordinal)
    {
        "Find", "FindAsync",
        "ToList", "ToListAsync",
        "ToArray", "ToArrayAsync",
        "ToHashSet", "ToHashSetAsync",
        "First", "FirstAsync",
        "FirstOrDefault", "FirstOrDefaultAsync",
        "Single", "SingleAsync",
        "SingleOrDefault", "SingleOrDefaultAsync",
        "Any", "AnyAsync",
        "Count", "CountAsync",
    };

    // Terminal read method names that materialize a query (used to stop query-source tracing
    // at materialization points so that List<T>.Count() after ToListAsync() is not a read).
    public static readonly HashSet<string> MaterializingMethods = new(ReadMethods, StringComparer.Ordinal);

    // Category A explicit write method names on DbContext / DbSet<T>.
    public static readonly HashSet<string> WriteAMethods = new(StringComparer.Ordinal)
    {
        "Add", "AddAsync",
        "AddRange", "AddRangeAsync",
        "Update", "UpdateRange",
        "Remove", "RemoveRange",
    };

    // Bulk write extension names on IQueryable<T> (declared in an EF Core assembly).
    public static readonly HashSet<string> BulkWriteMethods = new(StringComparer.Ordinal)
    {
        "ExecuteUpdate", "ExecuteUpdateAsync",
        "ExecuteDelete", "ExecuteDeleteAsync",
    };

    // Raw SQL execution names (confirmed EF Core API, intentionally unsupported in Stage 2).
    public static readonly HashSet<string> RawSqlMethods = new(StringComparer.Ordinal)
    {
        "ExecuteSqlRaw", "ExecuteSqlRawAsync",
        "ExecuteSqlInterpolated", "ExecuteSqlInterpolatedAsync",
        "ExecuteSql", "ExecuteSqlAsync",
    };

    // Query-composition operator names: tracing continues through these when following a
    // query back to its mapped EF Core source(s).
    public static readonly HashSet<string> QueryCompositionMethods = new(StringComparer.Ordinal)
    {
        "Where", "Select", "SelectMany",
        "OrderBy", "OrderByDescending", "ThenBy", "ThenByDescending",
        "Join", "GroupJoin", "GroupBy",
        "AsNoTracking", "AsTracking", "AsSplitQuery", "AsSingleQuery",
        "Include", "ThenInclude", "IgnoreQueryFilters", "TagWith",
        "AsQueryable",
    };

    // EntityState values that indicate explicit writes when assigned through Entry(...).State.
    public static readonly HashSet<string> TrackedEntityStates = new(StringComparer.Ordinal)
    {
        "Added", "Modified", "Deleted",
    };

    /// <summary>Checks whether a type symbol is DbContext or a subclass of it.</summary>
    public static bool IsDbContext(INamedTypeSymbol? type, Compilation compilation)
    {
        if (type is null) return false;
        var dbContextType = compilation.GetTypeByMetadataName(DbContextType);
        if (dbContextType is null) return false;
        for (var current = type; current is not null; current = current.BaseType)
        {
            if (SymbolEqualityComparer.Default.Equals(current, dbContextType)) return true;
        }

        return false;
    }

    /// <summary>Checks whether a type symbol is DbSet&lt;T&gt; (any construction).</summary>
    public static bool IsDbSet(INamedTypeSymbol? type, Compilation compilation)
    {
        if (type is null || !type.IsGenericType) return false;
        var dbSetType = compilation.GetTypeByMetadataName(DbSetType);
        return dbSetType is not null && SymbolEqualityComparer.Default.Equals(type.ConstructedFrom, dbSetType);
    }

    /// <summary>Gets the entity type argument from a DbSet&lt;T&gt; type (null when not generic).</summary>
    public static INamedTypeSymbol? GetDbSetEntityType(INamedTypeSymbol? dbSetType) =>
        dbSetType is { IsGenericType: true } && dbSetType.TypeArguments.Length == 1
            ? dbSetType.TypeArguments[0] as INamedTypeSymbol
            : null;

    /// <summary>
    /// True when a method is declared in an EF Core assembly (Microsoft.EntityFrameworkCore*).
    /// Used for extension-method families whose declaring type differs across EF Core versions
    /// (for example the async query extensions and the bulk-update/delete extensions), while the
    /// receiver is still traced back to a mapped EF Core source.
    /// </summary>
    public static bool IsEntityFrameworkMethod(IMethodSymbol method)
    {
        var assemblyName = method.ContainingAssembly?.Name;
        return assemblyName is not null && assemblyName.StartsWith("Microsoft.EntityFrameworkCore", StringComparison.Ordinal);
    }

    /// <summary>True when the type is System.Linq.IQueryable&lt;T&gt; (any construction); outputs T.</summary>
    public static bool TryGetQueryableElementType(ITypeSymbol? type, Compilation compilation, out INamedTypeSymbol? elementType)
    {
        elementType = null;
        if (type is not INamedTypeSymbol named || !named.IsGenericType || named.TypeArguments.Length != 1) return false;
        var iqueryable = compilation.GetTypeByMetadataName(IQueryableType);
        if (iqueryable is null || !SymbolEqualityComparer.Default.Equals(named.ConstructedFrom, iqueryable)) return false;
        elementType = named.TypeArguments[0] as INamedTypeSymbol;
        return true;
    }
}
