using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using Microsoft.CodeAnalysis.Operations;
using PersistenceGraph.Core;

namespace PersistenceGraph.Extractor;

/// <summary>Discovered DbContext and its mapped entities.</summary>
public sealed class DiscoveredContext
{
    public required ContextId ContextId { get; init; }
    public required INamedTypeSymbol ContextSymbol { get; init; }
    public required Project Project { get; init; }
    public required SourceLocation SourceLocation { get; init; }
    public required List<DiscoveredEntity> Entities { get; init; } = new();
    public List<string> InheritedContextMembers { get; init; } = new();

    /// <summary>True for abstract DbContext bases (registered so inherited DbSets resolve everywhere they are used).</summary>
    public bool IsAbstract => ContextSymbol.IsAbstract;
}

/// <summary>A discovered mapped entity within a DbContext.</summary>
public sealed class DiscoveredEntity
{
    public required EntityId EntityId { get; init; }
    public required INamedTypeSymbol EntitySymbol { get; init; }
    public required string DbSetPropertyName { get; init; }
    public required SourceLocation DbSetLocation { get; init; }
    public string? DiscoveryMethod { get; init; }
    public IReadOnlyList<string> MappedProperties { get; init; } = new List<string>();
}

/// <summary>
/// Discovers DbContext subclasses and their mapped entities from one compilation.
/// Entities are found through, in priority order: DbSet&lt;T&gt; properties or fields anywhere in the
/// context inheritance chain, DbContext.Set&lt;TClinically&gt;() calls in context syntax, and explicit
/// ModelBuilder.Entity&lt;T&gt;() registrations in context syntax. Abstract context bases are
/// registered as contexts as well, so that operations whose receiver is statically typed as the
/// base resolve to the base identity, while concrete derived contexts carry the inherited sets.
/// </summary>
public sealed class DbContextDiscovery
{
    private readonly Compilation _compilation;
    private readonly Project _project;
    private readonly string _rootPath;

    public DbContextDiscovery(Compilation compilation, Project project, string rootPath)
    {
        _compilation = compilation;
        _project = project;
        _rootPath = rootPath;
    }

    public List<DiscoveredContext> Discover()
    {
        var contexts = new List<DiscoveredContext>();
        var dbContextType = _compilation.GetTypeByMetadataName(EfCoreSymbols.DbContextType);
        if (dbContextType is null) return contexts;

        foreach (var type in GetAllTypes(_compilation.GlobalNamespace))
        {
            if (type.TypeKind != TypeKind.Class) continue;
            if (!IsDbContextSubclass(type, dbContextType)) continue;
            if (IsMigration(type)) continue;

            var declarations = GetDeclarations(type);
            if (declarations.Count == 0) continue;

            var context = new DiscoveredContext
            {
                ContextId = new ContextId(_project.Name, ProductionClassScanner.SymbolName(type)),
                ContextSymbol = type,
                Project = _project,
                SourceLocation = declarations[0],
                Entities = new List<DiscoveredEntity>(),
                InheritedContextMembers = InheritanceChainNames(type, dbContextType),
            };

            DiscoverEntities(type, dbContextType, context);
            contexts.Add(context);
        }

        contexts.Sort((a, b) => string.CompareOrdinal(a.ContextId.Key, b.ContextId.Key));
        return contexts;
    }

    /// <summary>
    /// Merges entities registered on base contexts (in other projects) into derived contexts.
    /// Symbol identity cannot be compared across compilations, so base contexts are matched by
    /// fully qualified symbol name plus assembly name, and only when the match is unique.
    /// </summary>
    public static void MergeInheritedEntities(List<DiscoveredContext> contexts)
    {
        var byNameAndAssembly = contexts
            .GroupBy(c => NameAssemblyKey(c.ContextSymbol))
            .ToDictionary(g => g.Key, g => g.First());

        foreach (var context in contexts)
        {
            var existing = new HashSet<string>(context.Entities.Select(e => e.EntityId.EntityType), StringComparer.Ordinal);
            for (var baseType = context.ContextSymbol.BaseType; baseType is not null; baseType = baseType.BaseType)
            {
                if (!byNameAndAssembly.TryGetValue(NameAssemblyKey(baseType), out var baseContext)) continue;
                if (ReferenceEquals(baseContext, context)) continue;
                foreach (var baseEntity in baseContext.Entities)
                {
                    if (!existing.Add(baseEntity.EntityId.EntityType)) continue;
                    context.Entities.Add(new DiscoveredEntity
                    {
                        EntityId = new EntityId(context.ContextId, baseEntity.EntityId.EntityType),
                        EntitySymbol = baseEntity.EntitySymbol,
                        DbSetPropertyName = baseEntity.DbSetPropertyName,
                        DbSetLocation = baseEntity.DbSetLocation,
                        DiscoveryMethod = baseEntity.DiscoveryMethod,
                        MappedProperties = baseEntity.MappedProperties,
                    });
                }
            }
        }
    }

    private static string NameAssemblyKey(INamedTypeSymbol type) =>
        (type.ContainingAssembly?.Name ?? "") + "|" + ProductionClassScanner.SymbolName(type);

    private void DiscoverEntities(INamedTypeSymbol contextType, INamedTypeSymbol dbContextType, DiscoveredContext context)
    {
        var seen = new HashSet<string>(StringComparer.Ordinal);
        var chain = new List<INamedTypeSymbol>();
        for (var current = contextType; current is not null && !SymbolEqualityComparer.Default.Equals(current, dbContextType); current = current.BaseType)
        {
            chain.Add(current);
        }

        // 1. DbSet<T> properties/fields declared anywhere in the chain (most-derived wins).
        foreach (var type in chain)
        {
            foreach (var member in type.GetMembers())
            {
                ITypeSymbol? memberType = member switch
                {
                    IPropertySymbol property => property.Type,
                    IFieldSymbol field => field.Type,
                    _ => null,
                };
                if (memberType is not INamedTypeSymbol namedType) continue;
                if (!EfCoreSymbols.IsDbSet(namedType, _compilation)) continue;
                var entityType = EfCoreSymbols.GetDbSetEntityType(namedType);
                if (entityType is null) continue;
                AddEntity(context, seen, entityType, member.Name, LocationOf(member, context), "DbSet");
            }
        }

        // 2+3. Set<TEntity>() calls and fluent Entity<TEntity>() registrations in context syntax.
        foreach (var type in chain)
        {
            foreach (var reference in type.DeclaringSyntaxReferences)
            {
                var tree = reference.SyntaxTree;
                if (!_compilation.SyntaxTrees.Contains(tree)) continue;
                var syntax = reference.GetSyntax();
                var model = _compilation.GetSemanticModel(tree);
                var visitor = new RegistrationSyntaxVisitor(model, dbContextType, _rootPath, (entityType, location, method, label) =>
                    AddEntity(context, seen, entityType, label, location, method));
                visitor.Visit(syntax);
            }
        }
    }

    private static void AddEntity(DiscoveredContext context, HashSet<string> seen, INamedTypeSymbol entityType, string label, SourceLocation location, string method)
    {
        var entityTypeName = ProductionClassScanner.SymbolName(entityType);
        if (!seen.Add(entityTypeName)) return;
        context.Entities.Add(new DiscoveredEntity
        {
            EntityId = new EntityId(context.ContextId, entityTypeName),
            EntitySymbol = entityType,
            DbSetPropertyName = label,
            DbSetLocation = location,
            DiscoveryMethod = method,
            MappedProperties = MappedPropertyNames(entityType),
        });
    }

    /// <summary>
    /// Public instance property names of an entity type (including inherited), excluding indexers.
    /// This is the conservative approximation of "mapped properties" used for tracked-modification
    /// evidence when no design-time EF Core model is available.
    /// </summary>
    public static IReadOnlyList<string> MappedPropertyNames(INamedTypeSymbol entityType)
    {
        var names = new SortedSet<string>(StringComparer.Ordinal);
        for (var current = entityType; current is not null; current = current.BaseType)
        {
            foreach (var member in current.GetMembers())
            {
                if (member is IPropertySymbol property
                    && !property.IsIndexer
                    && !property.IsStatic
                    && property.DeclaredAccessibility == Accessibility.Public)
                {
                    names.Add(property.Name);
                }
            }
        }

        return names.ToList();
    }

    private SourceLocation LocationOf(ISymbol symbol, DiscoveredContext fallbackContext)
    {
        var declarations = GetDeclarations(symbol);
        return declarations.Count > 0 ? declarations[0] : fallbackContext.SourceLocation;
    }

    private static List<string> InheritanceChainNames(INamedTypeSymbol type, INamedTypeSymbol dbContextType)
    {
        var names = new List<string>();
        for (var current = type.BaseType; current is not null && !SymbolEqualityComparer.Default.Equals(current, dbContextType); current = current.BaseType)
        {
            names.Add(ProductionClassScanner.SymbolName(current));
        }

        return names;
    }

    private static bool IsDbContextSubclass(INamedTypeSymbol type, INamedTypeSymbol dbContextType)
    {
        for (var current = type.BaseType; current is not null; current = current.BaseType)
        {
            if (SymbolEqualityComparer.Default.Equals(current, dbContextType)) return true;
        }

        return false;
    }

    private static bool IsMigration(INamedTypeSymbol type)
    {
        for (var current = type.BaseType; current is not null; current = current.BaseType)
        {
            if (current.ToDisplayString().Contains("Microsoft.EntityFrameworkCore.Migrations.Migration", StringComparison.Ordinal)) return true;
        }

        return false;
    }

    private List<SourceLocation> GetDeclarations(ISymbol symbol)
    {
        var list = new List<SourceLocation>();
        foreach (var reference in symbol.DeclaringSyntaxReferences)
        {
            var node = reference.GetSyntax();
            var location = node.GetLocation();
            if (!location.IsInSource) continue;
            list.Add(ToSourceLocation(location));
        }

        return list;
    }

    private SourceLocation ToSourceLocation(Microsoft.CodeAnalysis.Location location)
    {
        var lineSpan = location.GetLineSpan();
        var file = ProductionClassScanner.Relative(_rootPath, lineSpan.Path);
        return new SourceLocation(
            file,
            lineSpan.StartLinePosition.Line + 1, lineSpan.StartLinePosition.Character + 1,
            lineSpan.EndLinePosition.Line + 1, lineSpan.EndLinePosition.Character + 1);
    }

    private static IEnumerable<INamedTypeSymbol> GetAllTypes(INamespaceSymbol ns)
    {
        foreach (var member in ns.GetMembers())
        {
            if (member is INamespaceSymbol child)
            {
                foreach (var t in GetAllTypes(child)) yield return t;
            }
            else if (member is INamedTypeSymbol type)
            {
                yield return type;
                foreach (var nested in GetNestedTypes(type)) yield return nested;
            }
        }
    }

    private static IEnumerable<INamedTypeSymbol> GetNestedTypes(INamedTypeSymbol type)
    {
        foreach (var member in type.GetMembers())
        {
            if (member is INamedTypeSymbol nested)
            {
                yield return nested;
                foreach (var deeper in GetNestedTypes(nested)) yield return deeper;
            }
        }
    }

    /// <summary>
    /// Finds DbContext.Set&lt;TEntity&gt;() / Set(Type) calls and ModelBuilder.Entity&lt;TEntity&gt;()
    /// registrations inside a context type's syntax. Symbols come from semantic analysis, so
    /// unrelated methods named "Set" or "Entity" never register an entity.
    /// </summary>
    private sealed class RegistrationSyntaxVisitor : Microsoft.CodeAnalysis.CSharp.CSharpSyntaxVisitor
    {
        private readonly SemanticModel _model;
        private readonly INamedTypeSymbol _dbContextType;
        private readonly INamedTypeSymbol? _modelBuilderType;
        private readonly Action<INamedTypeSymbol, SourceLocation, string, string> _register;

        public RegistrationSyntaxVisitor(
            SemanticModel model,
            INamedTypeSymbol dbContextType,
            Action<INamedTypeSymbol, SourceLocation, string, string> register)
        {
            _model = model;
            _dbContextType = dbContextType;
            _modelBuilderType = model.Compilation.GetTypeByMetadataName(EfCoreSymbols.ModelBuilderType);
            _register = register;
        }

        public override void VisitInvocationExpression(InvocationExpressionSyntax node)
        {
            var symbol = _model.GetSymbolInfo(node.Expression).Symbol as IMethodSymbol;
            if (symbol is not null && symbol.ContainingType is not null)
            {
                if (symbol.Name == "Set")
                {
                    RegisterFromSetCall(symbol, node);
                }
                else if (symbol.Name == "Entity" && _modelBuilderType is not null
                    && SymbolEqualityComparer.Default.Equals(symbol.ContainingType.ConstructedFrom, _modelBuilderType))
                {
                    RegisterFromEntityCall(symbol, node);
                }
            }

            base.VisitInvocationExpression(node);
        }

        private void RegisterFromSetCall(IMethodSymbol symbol, InvocationExpressionSyntax node)
        {
            // DbContext.Set<TEntity>() where TEntity : class (generic form, no arguments).
            var containing = symbol.ContainingType;
            if (containing is null || !IsDbContextOrSubclass(containing)) return;

            INamedTypeSymbol? entityType = null;
            if (symbol.IsGenericMethod && symbol.TypeArguments.Length == 1)
            {
                entityType = symbol.TypeArguments[0] as INamedTypeSymbol;
            }
            else if (node.ArgumentList.Arguments.Count == 1
                && node.ArgumentList.Arguments[0].Expression is TypeOfExpressionSyntax typeofExpr)
            {
                entityType = _model.GetTypeInfo(typeofExpr.Type).Type as INamedTypeSymbol;
            }

            if (entityType is not null)
            {
                _register(entityType, LocationOf(node), "Set", $"Set<{ProductionClassScanner.SymbolName(entityType)}>()");
            }
        }

        private void RegisterFromEntityCall(IMethodSymbol symbol, InvocationExpressionSyntax node)
        {
            INamedTypeSymbol? entityType = null;
            if (symbol.IsGenericMethod && symbol.TypeArguments.Length == 1)
            {
                entityType = symbol.TypeArguments[0] as INamedTypeSymbol;
            }
            else if (node.ArgumentList.Arguments.Count >= 1
                && node.ArgumentList.Arguments[0].Expression is TypeOfExpressionSyntax typeofExpr)
            {
                entityType = _model.GetTypeInfo(typeofExpr.Type).Type as INamedTypeSymbol;
            }

            if (entityType is not null)
            {
                _register(entityType, LocationOf(node), "FluentApi", $"ModelBuilder.Entity<{ProductionClassScanner.SymbolName(entityType)}>()");
            }
        }

        private bool IsDbContextOrSubclass(INamedTypeSymbol type)
        {
            for (var current = type; current is not null; current = current.BaseType)
            {
                if (SymbolEqualityComparer.Default.Equals(current, _dbContextType)) return true;
            }

            return false;
        }

        private SourceLocation LocationOf(SyntaxNode node)
        {
            var location = node.GetLocation();
            if (!location.IsInSource) return new SourceLocation("unknown", 1, 1, 1, 1);
            var lineSpan = location.GetLineSpan();
            var file = ProductionClassScanner.Relative(_rootPath, lineSpan.Path);
            return new SourceLocation(
                file,
                lineSpan.StartLinePosition.Line + 1, lineSpan.StartLinePosition.Character + 1,
                lineSpan.EndLinePosition.Line + 1, lineSpan.EndLinePosition.Character + 1);
        }
    }
}
