using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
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

/// <summary>Discovers DbContext subclasses and their mapped entities from a compilation.</summary>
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
        var dbContextType = _compilation.GetTypeByMetadataName(EfCoreSymbols.DbContext);
        if (dbContextType is null) return contexts;

        foreach (var type in GetAllTypes(_compilation.GlobalNamespace))
        {
            if (type.TypeKind != TypeKind.Class) continue;
            if (type.IsAbstract) continue;
            if (!IsDbContextSubclass(type, dbContextType)) continue;
            if (IsMigration(type)) continue;

            var contextId = new ContextId(_project.Name, ProductionClassScanner.SymbolName(type));
            var declarations = GetDeclarations(type);
            if (declarations.Count == 0) continue;

            var context = new DiscoveredContext
            {
                ContextId = contextId,
                ContextSymbol = type,
                Project = _project,
                SourceLocation = declarations[0],
                Entities = new List<DiscoveredEntity>(),
            };

            DiscoverEntities(type, context);
            contexts.Add(context);
        }

        return contexts;
    }
    private void DiscoverEntities(INamedTypeSymbol contextType, DiscoveredContext context)
    {
        foreach (var member in contextType.GetMembers())
        {
            if (member is IPropertySymbol property && property.Type is INamedTypeSymbol propertyType)
            {
                if (EfCoreSymbols.IsDbSet(propertyType, _compilation))
                {
                    var entityType = EfCoreSymbols.GetDbSetEntityType(propertyType)!;
                    var entityId = new EntityId(context.ContextId, ProductionClassScanner.SymbolName(entityType));
                    var declarations = GetDeclarations(property);
                    var location = declarations.Count > 0 ? declarations[0] : new SourceLocation("unknown", 1, 1, 1, 1);

                    var entity = new DiscoveredEntity
                    {
                        EntityId = entityId,
                        EntitySymbol = entityType,
                        DbSetPropertyName = property.Name,
                        DbSetLocation = location,
                        DiscoveryMethod = "DbSet",
                    };
                    context.Entities.Add(entity);
                }
            }
        }

        DiscoverSetCalls(contextType, context);
    }

    private void DiscoverSetCalls(INamedTypeSymbol contextType, DiscoveredContext context)
    {
        foreach (var reference in contextType.DeclaringSyntaxReferences)
        {
            var syntax = reference.GetSyntax();
            var tree = syntax.SyntaxTree;
            var model = _compilation.GetSemanticModel(tree);
            var visitor = new SetCallSyntaxVisitor(model, context);
            visitor.Visit(syntax);
        }
    }

    private static bool IsDbContextSubclass(INamedTypeSymbol type, INamedTypeSymbol dbContextType)
    {
        var current = type.BaseType;
        while (current is not null)
        {
            if (SymbolEqualityComparer.Default.Equals(current, dbContextType)) return true;
            current = current.BaseType;
        }
        return false;
    }

    private static bool IsMigration(INamedTypeSymbol type)
    {
        var current = type.BaseType;
        while (current is not null)
        {
            if (current.ToDisplayString().Contains("Microsoft.EntityFrameworkCore.Migrations.Migration")) return true;
            current = current.BaseType;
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
            var lineSpan = location.GetLineSpan();
            var file = ProductionClassScanner.Relative(_rootPath, lineSpan.Path);
            list.Add(new SourceLocation(file, lineSpan.StartLinePosition.Line + 1, lineSpan.StartLinePosition.Character + 1, lineSpan.EndLinePosition.Line + 1, lineSpan.EndLinePosition.Character + 1));
        }
        return list;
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

    private sealed class SetCallSyntaxVisitor : CSharpSyntaxVisitor
    {
        private readonly SemanticModel _model;
        private readonly DiscoveredContext _context;
        private readonly HashSet<string> _seenEntityTypes = new();

        public SetCallSyntaxVisitor(SemanticModel model, DiscoveredContext context)
        {
            _model = model;
            _context = context;
        }

        public override void VisitInvocationExpression(InvocationExpressionSyntax node)
        {
            var symbol = _model.GetSymbolInfo(node).Symbol as IMethodSymbol;
            if (symbol is null || symbol.Name != "Set") { base.VisitInvocationExpression(node); return; }

            if (symbol.ContainingType is null || !IsDbContextSubclass(symbol.ContainingType, _model.Compilation.GetTypeByMetadataName(EfCoreSymbols.DbContext)!))
            {
                base.VisitInvocationExpression(node);
                return;
            }

            var typeArgs = node.ArgumentList.Arguments;
            if (typeArgs.Count == 1 && typeArgs[0].Expression is TypeOfExpressionSyntax typeofExpr)
            {
                var typeSymbol = _model.GetTypeInfo(typeofExpr.Type).Type as INamedTypeSymbol;
                if (typeSymbol is not null)
                {
                    var typeName = ProductionClassScanner.SymbolName(typeSymbol);
                    if (_seenEntityTypes.Add(typeName))
                    {
                        var entityId = new EntityId(_context.ContextId, typeName);
                        var entity = new DiscoveredEntity
                        {
                            EntityId = entityId,
                            EntitySymbol = typeSymbol,
                            DbSetPropertyName = $"Set<{typeName}>()",
                            DbSetLocation = new SourceLocation("unknown", 1, 1, 1, 1),
                            DiscoveryMethod = "Set",
                        };
                        _context.Entities.Add(entity);
                    }
                }
            }
            else if (typeArgs.Count == 1)
            {
                // Generic Set<T>() call where T is a type argument
                var argSymbol = _model.GetTypeInfo(typeArgs[0].Expression).Type as INamedTypeSymbol;
                if (argSymbol is not null)
                {
                    var typeName = ProductionClassScanner.SymbolName(argSymbol);
                    if (_seenEntityTypes.Add(typeName))
                    {
                        var entityId = new EntityId(_context.ContextId, typeName);
                        var entity = new DiscoveredEntity
                        {
                            EntityId = entityId,
                            EntitySymbol = argSymbol,
                            DbSetPropertyName = $"Set<{typeName}>()",
                            DbSetLocation = new SourceLocation("unknown", 1, 1, 1, 1),
                            DiscoveryMethod = "Set",
                        };
                        _context.Entities.Add(entity);
                    }
                }
            }

            base.VisitInvocationExpression(node);
        }
    }
}


