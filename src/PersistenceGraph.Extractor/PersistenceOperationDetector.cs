using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.Operations;
using PersistenceGraph.Core;

namespace PersistenceGraph.Extractor;

/// <summary>Detects EF Core persistence operations (reads and writes) in a method body.</summary>
public sealed class PersistenceOperationDetector
{
    private readonly Compilation _compilation;
    private readonly List<DiscoveredContext> _contexts;
    private readonly string _rootPath;

    public PersistenceOperationDetector(Compilation compilation, List<DiscoveredContext> contexts, string rootPath)
    {
        _compilation = compilation;
        _contexts = contexts;
        _rootPath = rootPath;
    }

    public List<PersistenceOperation> DetectOperations(ProductionClass callerClass, IMethodSymbol method, IOperation rootOperation)
    {
        var visitor = new OperationVisitor(this, callerClass, method);
        visitor.Visit(rootOperation);
        return visitor.Operations;
    }

    private sealed class OperationVisitor : OperationWalker
    {
        private readonly PersistenceOperationDetector _owner;
        private readonly ProductionClass _callerClass;
        private readonly IMethodSymbol _method;
        private readonly List<PersistenceOperation> _operations;
        private int _nextOpNum = 1;
        private readonly HashSet<string> _seenSites = new();

        public OperationVisitor(PersistenceOperationDetector owner, ProductionClass callerClass, IMethodSymbol method)
        {
            _owner = owner;
            _callerClass = callerClass;
            _method = method;
            _operations = new List<PersistenceOperation>();
        }

        public IReadOnlyList<PersistenceOperation> Operations => _operations;

        public override void VisitInvocation(IInvocationOperation operation)
        {
            var method = operation.TargetMethod;
            if (method is null) { base.VisitInvocation(operation); return; }

            var opInfo = AnalyzeInvocation(operation, method);
            if (opInfo != null)
            {
                var location = operation.Syntax.GetLocation();
                if (location.IsInSource)
                {
                    var lineSpan = location.GetLineSpan();
                    var file = ProductionClassScanner.Relative(_owner._rootPath, lineSpan.Path);
                    var startLine = lineSpan.StartLinePosition.Line + 1;
                    var startCol = lineSpan.StartLinePosition.Character + 1;
                    var endLine = lineSpan.EndLinePosition.Line + 1;
                    var endCol = lineSpan.EndLinePosition.Character + 1;
                    var span = $"{startLine}:{startCol}-{endLine}:{endCol}";
                    var siteKey = $"{file}|{startLine}|{startCol}|{opInfo.Kind}";

                    if (_seenSites.Add(siteKey))
                    {
                        var op = new PersistenceOperation
                        {
                            OperationId = $"op-{_nextOpNum++:0000}",
                            ClassId = _callerClass.ClassId,
                            MethodId = _method.Name,
                            ContextId = opInfo.ContextId.Key,
                            EntityId = opInfo.EntityId.Key,
                            Category = opInfo.Category,
                            OperationKind = opInfo.Kind,
                            ApiSignature = opInfo.ApiSignature,
                            File = file,
                            Span = span,
                            Line = startLine,
                            SupportStatus = opInfo.SupportStatus,
                            ResolutionStatus = "Resolved",
                            DiagnosticReason = null,
                            SaveEvidence = null,
                            TrackingEvidenceKey = null,
                        };
                        _operations.Add(op);
                    }
                }
            }

            base.VisitInvocation(operation);
        }

        private OperationInfo? AnalyzeInvocation(IInvocationOperation operation, IMethodSymbol method)
        {
            var methodName = method.Name;
            var containing = method.ContainingType;
            if (containing is null) return null;

            var instanceType = operation.Instance?.Type as INamedTypeSymbol;

            if (EfCoreSymbols.ReadMethods.Contains(methodName))
            {
                var entityType = ResolveEntityTypeFromType(instanceType);
                if (entityType != null)
                {
                    var context = FindContextForEntity(entityType);
                    if (context != null)
                    {
                        var entityId = new EntityId(context.ContextId, ProductionClassScanner.SymbolName(entityType));
                        return new OperationInfo
                        {
                            Category = OperationCategory.Read,
                            Kind = methodName,
                            ContextId = context.ContextId,
                            EntityId = entityId,
                            ApiSignature = $"{ProductionClassScanner.SymbolName(containing)}.{methodName}",
                            SupportStatus = OperationSupportStatus.Supported,
                        };
                    }
                }
            }

            if (EfCoreSymbols.WriteAMethods.Contains(methodName))
            {
                if (IsEfCoreApiCall(operation, containing))
                {
                    var entityType = ResolveEntityTypeFromType(instanceType);
                    if (entityType != null)
                    {
                        var context = FindContextForEntity(entityType);
                        if (context != null)
                        {
                            var entityId = new EntityId(context.ContextId, ProductionClassScanner.SymbolName(entityType));
                            return new OperationInfo
                            {
                                Category = OperationCategory.WriteA,
                                Kind = methodName,
                                ContextId = context.ContextId,
                                EntityId = entityId,
                                ApiSignature = $"{ProductionClassScanner.SymbolName(containing)}.{methodName}",
                                SupportStatus = OperationSupportStatus.Supported,
                            };
                        }
                    }
                }
            }

            return null;
        }

        private bool IsEfCoreApiCall(IInvocationOperation operation, IMethodSymbol method)
        {
            var instance = operation.Instance;
            if (instance is null) return false;
            var instanceType = instance.Type as INamedTypeSymbol;
            if (instanceType is null) return false;

            if (EfCoreSymbols.IsDbContext(instanceType, _owner._compilation)) return true;
            if (EfCoreSymbols.IsDbSet(instanceType, _owner._compilation)) return true;

            if (instanceType.IsGenericType)
            {
                var queryableType = _owner._compilation.GetTypeByMetadataName("System.Linq.Queryable`1");
                if (queryableType is not null && SymbolEqualityComparer.Default.Equals(instanceType.ConstructedFrom, queryableType))
                    return true;
            }

            return false;
        }

        private INamedTypeSymbol? ResolveEntityTypeFromInstance(IOperation? instance, IMethodSymbol method)
        {
            if (instance is null) return null;
            var instanceType = instance.Type as INamedTypeSymbol;
            if (instanceType is null) return null;

            if (EfCoreSymbols.IsDbSet(instanceType, _owner._compilation))
                return EfCoreSymbols.GetDbSetEntityType(instanceType);

            if (instanceType.IsGenericType)
            {
                var queryableType = _owner._compilation.GetTypeByMetadataName("System.Linq.Queryable`1");
                if (queryableType is not null && SymbolEqualityComparer.Default.Equals(instanceType.ConstructedFrom, queryableType))
                    return instanceType.TypeArguments[0] as INamedTypeSymbol;

                var enumerableType = _owner._compilation.GetTypeByMetadataName("System.Collections.Generic.IEnumerable`1");
                if (enumerableType is not null && SymbolEqualityComparer.Default.Equals(instanceType.ConstructedFrom, enumerableType))
                    return instanceType.TypeArguments[0] as INamedTypeSymbol;
            }

            return null;
        }

        private DiscoveredContext? FindContextForEntity(INamedTypeSymbol entityType)
        {
            var entityTypeName = ProductionClassScanner.SymbolName(entityType);
            foreach (var context in _owner._contexts)
            {
                foreach (var entity in context.Entities)
                {
                    if (entity.EntityId.EntityType == entityTypeName)
                        return context;
                }
            }
            return null;
        }
    }

    private readonly struct OperationInfo
    {
        public required OperationCategory Category { get; init; }
        public required string Kind { get; init; }
        public required ContextId ContextId { get; init; }
        public required EntityId EntityId { get; init; }
        public required string ApiSignature { get; init; }
        public required OperationSupportStatus SupportStatus { get; init; }
    }

}
