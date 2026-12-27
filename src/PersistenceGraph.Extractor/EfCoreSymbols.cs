using Microsoft.CodeAnalysis;

namespace PersistenceGraph.Extractor;

/// <summary>Known EF Core API symbols and method names used for semantic detection.</summary>
public static class EfCoreSymbols
{
    // Type names
    public const string DbContext = "Microsoft.EntityFrameworkCore.DbContext";
    public const string DbSet = "Microsoft.EntityFrameworkCore.DbSet`1";
    public const string EntityState = "Microsoft.EntityFrameworkCore.EntityState";

    // Read operation method names (terminal query methods)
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

    // Category A explicit write method names
    public static readonly HashSet<string> WriteAMethods = new(StringComparer.Ordinal)
    {
        "Add", "AddAsync",
        "AddRange", "AddRangeAsync",
        "Update", "UpdateRange",
        "Remove", "RemoveRange",
        "ExecuteUpdate", "ExecuteUpdateAsync",
        "ExecuteDelete", "ExecuteDeleteAsync",
    };

    // EntityState values that indicate tracking-based writes
    public static readonly HashSet<string> TrackedEntityStates = new(StringComparer.Ordinal)
    {
        "Added", "Modified", "Deleted",
    };

    // Methods that are NOT database writes despite similar names
    public static readonly HashSet<string> NonDbWriteMethods = new(StringComparer.Ordinal)
    {
        "Add",          // List.Add, Collection.Add, etc.
        "Remove",       // List.Remove, Collection.Remove, etc.
        "AddRange",     // Collection.AddRange
        "RemoveRange",  // Collection.RemoveRange
        "Insert",       // List.Insert
        "Clear",        // List.Clear
    };

    /// <summary>Checks whether a type symbol is DbContext or a subclass.</summary>
    public static bool IsDbContext(INamedTypeSymbol? type, Compilation compilation)
    {
        if (type is null) return false;
        var dbContextType = compilation.GetTypeByMetadataName(DbContext);
        return dbContextType is not null && (SymbolEqualityComparer.Default.Equals(type.BaseType, dbContextType)
            || IsDbContext(type.BaseType, compilation));
    }

    /// <summary>Checks whether a type symbol is DbSet<T>.</summary>
    public static bool IsDbSet(INamedTypeSymbol type, Compilation compilation)
    {
        if (type is null || !type.IsGenericType) return false;
        var dbSetType = compilation.GetTypeByMetadataName(DbSet);
        return dbSetType is not null && SymbolEqualityComparer.Default.Equals(type.ConstructedFrom, dbSetType);
    }

    /// <summary>Gets the entity type argument from a DbSet<T>.</summary>
    public static INamedTypeSymbol? GetDbSetEntityType(INamedTypeSymbol dbSetType)
    {
        return dbSetType.IsGenericType ? dbSetType.TypeArguments[0] as INamedTypeSymbol : null;
    }
}