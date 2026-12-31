using System.Collections.Immutable;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.FlowAnalysis;
using Microsoft.CodeAnalysis.Operations;
using PersistenceGraph.Core;

namespace PersistenceGraph.Extractor;

/// <summary>Result of a full persistence analysis pass over all production classes.</summary>
public sealed class PersistenceAnalysisResult
{
    public required IReadOnlyList<PersistenceOperation> Operations { get; init; }

    public required IReadOnlyList<TrackingEvidence> Evidence { get; init; }

    public required IReadOnlyList<ExtractionDiagnostic> Diagnostics { get; init; }
}

/// <summary>
/// Semantic EF Core persistence analysis (Stage 2).
///
/// Pipeline per method: (1) collect local bindings (declarations, assignments, foreach elements),
/// (2) evaluate read / explicit-write / bulk-write / raw-SQL invocations by resolved API symbol,
/// containing type and traced query source, (3) evaluate tracked-modification episodes from
/// retrieval, property-assignment and save events in source order with control-flow reachability.
/// Context and entity identity are always resolved from the actual receiver expression; a context
/// is never guessed from the first matching entity. Uncertain cases become Category U records with
/// diagnostics instead of confirmed writes.
///
/// Operation and evidence identifiers are assigned once, after deterministic sorting of all
/// findings, so identifiers are globally unique and stable across runs.
/// </summary>
public sealed class PersistenceOperationDetector
{
    private readonly IReadOnlyList<DiscoveredContext> _contexts;
    private readonly string _rootPath;
    private readonly List<RawOperation> _rawOperations = new();
    private readonly List<ExtractionDiagnostic> _diagnostics = new();
    private readonly Dictionary<Compilation, EfTypes> _typeCache = new();

    public PersistenceOperationDetector(IReadOnlyList<DiscoveredContext> contexts, string rootPath)
    {
        _contexts = contexts;
        _rootPath = rootPath;
    }

    /// <summary>Analyzes one method body (the operation root for the whole body).</summary>
    public void AnalyzeMethod(ProductionClass caller, IMethodSymbol method, SemanticModel model, IOperation root)
    {
        var analysis = new MethodAnalysis(this, caller, method, model, root);
        analysis.Run();
    }

    /// <summary>
    /// Sorts all findings deterministically, assigns globally unique operation IDs (op-0001, ...)
    /// and evidence keys (track-0001, ...), and materializes the public result records.
    /// </summary>
    public PersistenceAnalysisResult Finish()
    {
        // Deduplicate identical findings (e.g. a self-join that traces the same mapped source twice
        // at one terminal span yields one record per distinct context+entity there).
        var seen = new HashSet<string>(StringComparer.Ordinal);
        var distinct = new List<RawOperation>();
        foreach (var raw in _rawOperations)
        {
            // Two tracked locals can share the same entity type and closing save.
            // Losing either here would also discard its assignment evidence.
            if (raw.EpisodeId is { } episodeId)
            {
                if (!seen.Add(episodeId))
                    throw new InvalidOperationException($"Ambiguous tracked episode {episodeId}. Adjudication required.");
                distinct.Add(raw);
                continue;
            }
            var key = string.Join("|",
                raw.Location.File, raw.Location.StartLine, raw.Location.StartColumn,
                raw.Location.EndLine, raw.Location.EndColumn,
                raw.Category, raw.ContextId, raw.EntityId, raw.OperationKind);
            if (seen.Add(key)) distinct.Add(raw);
        }

        distinct.Sort(CompareRawOperations);

        // Assign evidence keys in deterministic order; evidence objects are shared with operations.
        var evidenceList = new List<TrackingEvidence>();
        var evidenceSeen = new HashSet<TrackingEvidence>();
        foreach (var raw in distinct)
        {
            if (raw.Evidence is not null && evidenceSeen.Add(raw.Evidence)) evidenceList.Add(raw.Evidence);
        }

        evidenceList.Sort(CompareEvidence);
        // Records are immutable, so assigning a key creates a copy; capture the
        // original-reference -> key mapping BEFORE replacing entries, because the
        // raw operations still reference the original instances.
        var keyByInstance = new Dictionary<TrackingEvidence, string>(ReferenceEqualityComparer.Instance);
        for (var i = 0; i < evidenceList.Count; i++)
        {
            var key = $"track-{i + 1:0000}";
            keyByInstance[evidenceList[i]] = key;
            evidenceList[i] = evidenceList[i] with { Key = key };
        }

        var operations = new List<PersistenceOperation>(distinct.Count);
        for (var i = 0; i < distinct.Count; i++)
        {
            var raw = distinct[i];
            operations.Add(new PersistenceOperation
            {
                OperationId = $"op-{i + 1:0000}",
                EpisodeId = raw.EpisodeId,
                ClassId = raw.ClassId,
                MethodId = raw.MethodId,
                ContextId = raw.ContextId,
                EntityId = raw.EntityId,
                Category = raw.Category,
                OperationKind = raw.OperationKind,
                ApiSignature = raw.ApiSignature,
                File = raw.Location.File,
                Span = SpanOf(raw.Location),
                Line = raw.Location.StartLine,
                SupportStatus = raw.SupportStatus,
                TrackingEvidenceKey = raw.Evidence is not null && keyByInstance.TryGetValue(raw.Evidence, out var evidenceKey) ? evidenceKey : null,
                SaveEvidence = raw.SaveEvidence,
                ResolutionStatus = raw.ResolutionStatus,
                DiagnosticReason = raw.Reason,
                EvidenceLocations = raw.EvidenceLocations,
            });
        }

        var diagnostics = _diagnostics
            .OrderBy(d => d.File, StringComparer.Ordinal)
            .ThenBy(d => d.Line)
            .ThenBy(d => d.Reason, StringComparer.Ordinal)
            .ThenBy(d => d.Message, StringComparer.Ordinal)
            .ToList();

        return new PersistenceAnalysisResult
        {
            Operations = operations,
            Evidence = evidenceList,
            Diagnostics = diagnostics,
        };
    }

    private static int CompareRawOperations(RawOperation a, RawOperation b)
    {
        var c = string.CompareOrdinal(a.Location.File, b.Location.File);
        if (c != 0) return c;
        c = a.Location.StartLine.CompareTo(b.Location.StartLine);
        if (c != 0) return c;
        c = a.Location.StartColumn.CompareTo(b.Location.StartColumn);
        if (c != 0) return c;
        c = a.Location.EndLine.CompareTo(b.Location.EndLine);
        if (c != 0) return c;
        c = a.Location.EndColumn.CompareTo(b.Location.EndColumn);
        if (c != 0) return c;
        c = string.CompareOrdinal(a.Category.ToString(), b.Category.ToString());
        if (c != 0) return c;
        c = string.CompareOrdinal(a.ContextId, b.ContextId);
        if (c != 0) return c;
        c = string.CompareOrdinal(a.EntityId, b.EntityId);
        if (c != 0) return c;
        c = string.CompareOrdinal(a.OperationKind, b.OperationKind);
        return c != 0 ? c : string.CompareOrdinal(a.EpisodeId, b.EpisodeId);
    }

    private static int CompareEvidence(TrackingEvidence a, TrackingEvidence b)
    {
        var c = string.CompareOrdinal(a.SaveLocation.File, b.SaveLocation.File);
        if (c != 0) return c;
        c = a.SaveLocation.StartLine.CompareTo(b.SaveLocation.StartLine);
        if (c != 0) return c;
        c = a.SaveLocation.StartColumn.CompareTo(b.SaveLocation.StartColumn);
        if (c != 0) return c;
        c = string.CompareOrdinal(a.RetrievalLocation.File, b.RetrievalLocation.File);
        if (c != 0) return c;
        c = a.RetrievalLocation.StartLine.CompareTo(b.RetrievalLocation.StartLine);
        if (c != 0) return c;
        c = string.CompareOrdinal(a.LocalInstance, b.LocalInstance);
        if (c != 0) return c;
        c = string.CompareOrdinal(a.EntityId, b.EntityId);
        if (c != 0) return c;
        c = string.CompareOrdinal(string.Join(",", a.ModifiedProperties), string.Join(",", b.ModifiedProperties));
        if (c != 0) return c;
        return string.CompareOrdinal(a.RetrievalSite, b.RetrievalSite);
    }

    // ------------------------------------------------------------------ helpers shared across methods

    private EfTypes TypesFor(Compilation compilation)
    {
        if (!_typeCache.TryGetValue(compilation, out var types))
        {
            types = new EfTypes(compilation);
            _typeCache[compilation] = types;
        }

        return types;
    }

    private SourceLocation? LocationOf(IOperation operation)
    {
        var location = operation.Syntax.GetLocation();
        if (!location.IsInSource) return null;
        var span = location.GetLineSpan();
        var file = ProductionClassScanner.Relative(_rootPath, span.Path);
        return new SourceLocation(
            file,
            span.StartLinePosition.Line + 1, span.StartLinePosition.Character + 1,
            span.EndLinePosition.Line + 1, span.EndLinePosition.Character + 1);
    }

    private static string SpanOf(SourceLocation location) =>
        $"{location.StartLine}:{location.StartColumn}-{location.EndLine}:{location.EndColumn}";

    private static string TypeName(ITypeSymbol type) =>
        type.ToDisplayString(SymbolDisplayFormat.FullyQualifiedFormat.WithGlobalNamespaceStyle(SymbolDisplayGlobalNamespaceStyle.Omitted));

    private static string ApiSignatureOf(IMethodSymbol method)
    {
        var containing = method.ContainingType is not null ? TypeName(method.ContainingType) : "";
        var name = method.MethodKind == MethodKind.Constructor ? ".ctor" : method.Name;
        var parameters = string.Join(", ", method.Parameters.Select(p => TypeName(p.Type)));
        return $"{containing}.{name}({parameters})";
    }

    /// <summary>
    /// Resolves a DbContext-typed receiver (or interface statically implemented by exactly one
    /// discovered context) to its discovered context. Returns null with a diagnostic reason when
    /// the context cannot be determined reliably; the first matching context is never chosen.
    /// </summary>
    private DiscoveredContext? ResolveContextByType(INamedTypeSymbol? type, Compilation compilation, out string? failReason)
    {
        failReason = "unresolvedContext";
        if (type is null) return null;

        if (type.TypeKind == TypeKind.Interface)
        {
            var construct = type.IsGenericType ? type.ConstructedFrom : type;
            var implementers = _contexts.Where(c =>
                c.ContextSymbol.AllInterfaces.Any(i => SymbolEqualityComparer.Default.Equals(i.ConstructedFrom ?? i, construct))).ToList();
            if (implementers.Count == 1)
            {
                failReason = null;
                return implementers[0];
            }

            failReason = implementers.Count == 0 ? "unresolvedContext" : "ambiguousContext";
            return null;
        }

        if (!EfCoreSymbols.IsDbContext(type, compilation)) return null;

        // Exact symbol match first (same-compilation symbols unify across projects in a workspace).
        var exact = _contexts.Where(c => SymbolEqualityComparer.Default.Equals(c.ContextSymbol, type)).ToList();
        if (exact.Count == 1)
        {
            failReason = null;
            return exact[0];
        }

        if (exact.Count > 1) return null; // cannot happen for true symbol identity; treat as unresolved.

        var targetName = ProductionClassScanner.SymbolName(type);
        var targetAssembly = type.ContainingAssembly?.Name ?? "";
        var byNameAndAssembly = _contexts.Where(c =>
            string.Equals(ProductionClassScanner.SymbolName(c.ContextSymbol), targetName, StringComparison.Ordinal)
            && string.Equals(c.ContextSymbol.ContainingAssembly?.Name ?? "", targetAssembly, StringComparison.Ordinal)).ToList();
        if (byNameAndAssembly.Count == 1)
        {
            failReason = null;
            return byNameAndAssembly[0];
        }

        var byName = _contexts.Where(c =>
            string.Equals(ProductionClassScanner.SymbolName(c.ContextSymbol), targetName, StringComparison.Ordinal)).ToList();
        if (byName.Count == 1)
        {
            failReason = null;
            return byName[0];
        }

        return null;
    }

    private DiscoveredContext? ResolveContextForReceiver(IOperation? receiver, Compilation compilation, out string? failReason)
    {
        failReason = "unresolvedContext";
        if (receiver is null) return null;
        receiver = Unwrap(receiver);
        if (receiver is IPropertyReferenceOperation property && property.Property?.Name == "Database")
        {
            return ResolveContextForReceiver(property.Instance, compilation, out failReason);
        }

        if (receiver.Type is INamedTypeSymbol receiverType)
        {
            return ResolveContextByType(receiverType, compilation, out failReason);
        }

        return null;
    }

    private static IOperation Unwrap(IOperation operation)
    {
        while (operation is IConversionOperation conversion) operation = conversion.Operand;
        return operation;
    }

    private static IOperation? ReceiverArgument(IInvocationOperation invocation)
    {
        if (invocation.Instance is not null) return invocation.Instance;
        foreach (var argument in invocation.Arguments)
        {
            if (argument.Parameter is { Ordinal: 0 }) return argument.Value;
        }

        return invocation.Arguments.Length > 0 ? invocation.Arguments[0].Value : null;
    }

    private DiscoveredEntity? FindMappedEntity(DiscoveredContext context, INamedTypeSymbol entityType)
    {
        var name = ProductionClassScanner.SymbolName(entityType);
        return context.Entities.FirstOrDefault(e => string.Equals(e.EntityId.EntityType, name, StringComparison.Ordinal));
    }

    private void AddDiagnostic(string reason, string message, SourceLocation location, string evidence)
    {
        _diagnostics.Add(new ExtractionDiagnostic
        {
            Severity = "Warning",
            Message = message,
            File = location.File,
            Line = location.StartLine,
            Reason = reason,
            Evidence = evidence,
        });
    }

    // ------------------------------------------------------------------ internal record types

    private sealed class EfTypes
    {
        public EfTypes(Compilation compilation)
        {
            DbSet = compilation.GetTypeByMetadataName(EfCoreSymbols.DbSetType);
            Queryable = compilation.GetTypeByMetadataName(EfCoreSymbols.QueryableType);
            Enumerable = compilation.GetTypeByMetadataName(EfCoreSymbols.EnumerableType);
            IQueryable = compilation.GetTypeByMetadataName(EfCoreSymbols.IQueryableType);
            EntityState = compilation.GetTypeByMetadataName(EfCoreSymbols.EntityStateType);
            EntityEntry = compilation.GetTypeByMetadataName(EfCoreSymbols.EntityEntryType);
            EntityEntryNonGeneric = compilation.GetTypeByMetadataName(EfCoreSymbols.EntityEntryNonGenericType);
            ChangeTracker = compilation.GetTypeByMetadataName("Microsoft.EntityFrameworkCore.ChangeTracking.ChangeTracker");
        }

        public INamedTypeSymbol? DbSet { get; }
        public INamedTypeSymbol? Queryable { get; }
        public INamedTypeSymbol? Enumerable { get; }
        public INamedTypeSymbol? IQueryable { get; }
        public INamedTypeSymbol? EntityState { get; }
        public INamedTypeSymbol? EntityEntry { get; }
        public INamedTypeSymbol? EntityEntryNonGeneric { get; }
        public INamedTypeSymbol? ChangeTracker { get; }
    }

    private sealed class RawOperation
    {
        public string? EpisodeId { get; set; }
        public required string ClassId { get; init; }
        public required string MethodId { get; init; }
        public required string ContextId { get; init; }
        public required string EntityId { get; init; }
        public required OperationCategory Category { get; init; }
        public required string OperationKind { get; init; }
        public required string ApiSignature { get; init; }
        public required SourceLocation Location { get; init; }
        public required OperationSupportStatus SupportStatus { get; init; }
        public required string ResolutionStatus { get; init; }
        public string? Reason { get; init; }
        public string? SaveEvidence { get; init; }
        public TrackingEvidence? Evidence { get; set; }
        public List<SourceLocation> EvidenceLocations { get; init; } = new();
    }

    private enum InstanceProvenance
    {
        Tracked,
        NoTracking,
        Untraceable,
    }

    private sealed class InstanceRecord
    {
        public int Id { get; init; }
        public string LocalName { get; set; } = "";
        public INamedTypeSymbol? EntityType { get; init; }
        public DiscoveredContext? Context { get; init; }
        public string ContextToken { get; init; } = "";
        public InstanceProvenance Provenance { get; init; }
        public bool IsCollection { get; init; }
        public required SourceLocation RetrievalLocation { get; init; }
        public required string RetrievalKind { get; init; }
        public HashSet<string> MappedPropertyNames { get; init; } = new(StringComparer.Ordinal);

        /// <summary>
        /// True when MappedPropertyNames came from the discovered entity of the retrieval context
        /// (so fluent Ignore(property) exclusions of that context are already applied). An empty
        /// known set then means "no mapped property may be credited", whereas an empty fallback
        /// set (untraceable source, no discovered entity) keeps the legacy permissive behaviour.
        /// </summary>
        public bool MappedPropertiesKnown { get; init; }
        public List<ModificationEvent> Modifications { get; } = new();
        public List<int> InvalidationSpanStarts { get; } = new();
        public bool Detached { get; set; }
        public bool SuppressedByExplicitWrite { get; set; }
    }

    private sealed class ModificationEvent
    {
        public required InstanceRecord Record { get; init; }
        public required string PropertyName { get; init; }
        public required IOperation Operation { get; init; }
        public required SourceLocation Location { get; init; }
    }

    private sealed class SaveEvent
    {
        public required string ContextToken { get; init; }
        public required IOperation Operation { get; init; }
        public required SourceLocation Location { get; init; }
        public required string ApiSignature { get; init; }
    }

    private sealed class QuerySource
    {
        public required DiscoveredContext Context { get; init; }
        public required INamedTypeSymbol EntityType { get; init; }
        public required string ContextToken { get; init; }
    }

    private sealed class TraceResult
    {
        public List<QuerySource> Sources { get; } = new();
        public bool HasAsNoTracking { get; set; }
        public string? UnresolvedReason { get; set; }
    }

    // ------------------------------------------------------------------ per-method analysis

    private sealed class MethodAnalysis
    {
        private readonly PersistenceOperationDetector _owner;
        private readonly ProductionClass _caller;
        private readonly IMethodSymbol _method;
        private readonly SemanticModel _model;
        private readonly IOperation _root;
        private readonly Compilation _compilation;
        private readonly EfTypes _types;
        private readonly string _methodId;

        private readonly Dictionary<ISymbol, List<IOperation>> _bindings = new(SymbolEqualityComparer.Default);
        private readonly Dictionary<ISymbol, IOperation> _foreachCollections = new(SymbolEqualityComparer.Default);
        private readonly Dictionary<ISymbol, InstanceRecord?> _locals = new(SymbolEqualityComparer.Default);
        private readonly List<InstanceRecord> _records = new();
        private readonly List<SaveEvent> _saves = new();
        private int _nextRecordId = 1;
        private ControlFlowGraph? _graph;
        private bool _graphComputed;
        private string? _graphFailure;
        private bool _blockMappingFailed;

        public MethodAnalysis(PersistenceOperationDetector owner, ProductionClass caller, IMethodSymbol method, SemanticModel model, IOperation root)
        {
            _owner = owner;
            _caller = caller;
            _method = method;
            _model = model;
            _root = root;
            _compilation = model.Compilation;
            _types = owner.TypesFor(_compilation);
            _methodId = ApiSignatureOf(method);
        }

        public void Run()
        {
            CollectBindingsAndEvents();
            ProcessTimeline();
            EmitTrackedEpisodes();
        }

        // ---- structure discovery -------------------------------------------------

        private enum EventKind { Binding, Invocation, PropertyAssignment }

        private sealed class TimelineEvent
        {
            public required EventKind Kind { get; init; }
            public required int SpanStart { get; init; }
            public required int SpanLength { get; init; }
            public ISymbol? Symbol { get; init; }
            public IOperation? Value { get; init; }
            public IOperation? Operation { get; init; }
            public bool IsForeachElement { get; init; }
        }

        private readonly List<TimelineEvent> _events = new();

        private void CollectBindingsAndEvents()
        {
            var declaredSyntax = new HashSet<SyntaxNode>();
            foreach (var operation in DescendantsAndSelf(_root))
            {
                switch (operation)
                {
                    case IVariableDeclarationGroupOperation group:
                        foreach (var declaration in group.Declarations)
                        {
                            foreach (var declarator in declaration.Declarators)
                            {
                                var initializer = declarator.Initializer;
                                if (initializer is null) continue;
                                if (!declaredSyntax.Add(declarator.Syntax)) continue;
                                AddBinding(declarator.Symbol, initializer.Value);
                                _events.Add(new TimelineEvent
                                {
                                    Kind = EventKind.Binding,
                                    SpanStart = declarator.Syntax.SpanStart,
                                    SpanLength = declarator.Syntax.Span.Length,
                                    Symbol = declarator.Symbol,
                                    Value = initializer.Value,
                                });
                            }
                        }
                        break;

                    case IVariableDeclaratorOperation single when single.Initializer is not null:
                        if (declaredSyntax.Add(single.Syntax))
                        {
                            AddBinding(single.Symbol, single.Initializer.Value);
                            _events.Add(new TimelineEvent
                            {
                                Kind = EventKind.Binding,
                                SpanStart = single.Syntax.SpanStart,
                                SpanLength = single.Syntax.Span.Length,
                                Symbol = single.Symbol,
                                Value = single.Initializer.Value,
                            });
                        }
                        break;

                    case IForEachLoopOperation forEach:
                        var elementSymbol = DeclaredSymbolOf(forEach.LoopControlVariable);
                        if (elementSymbol is not null)
                        {
                            AddBinding(elementSymbol, forEach.Collection);
                            _events.Add(new TimelineEvent
                            {
                                Kind = EventKind.Binding,
                                SpanStart = forEach.LoopControlVariable.Syntax.SpanStart,
                                SpanLength = forEach.LoopControlVariable.Syntax.Span.Length,
                                Symbol = elementSymbol,
                                Value = forEach.Collection,
                                IsForeachElement = true,
                            });
                        }
                        break;

                    case IAssignmentOperation assignment:
                        if (TryGetBindableSymbol(assignment.Target, out var boundSymbol))
                        {
                            AddBinding(boundSymbol, assignment.Value);
                            _events.Add(new TimelineEvent
                            {
                                Kind = EventKind.Binding,
                                SpanStart = assignment.Syntax.SpanStart,
                                SpanLength = assignment.Syntax.Span.Length,
                                Symbol = boundSymbol,
                                Value = assignment.Value,
                            });
                        }

                        if (assignment.Target is IPropertyReferenceOperation propertyTarget)
                        {
                            _events.Add(new TimelineEvent
                            {
                                Kind = EventKind.PropertyAssignment,
                                SpanStart = assignment.Syntax.SpanStart,
                                SpanLength = assignment.Syntax.Span.Length,
                                Operation = assignment,
                                Value = propertyTarget,
                            });
                        }
                        break;

                    case IIncrementOrDecrementOperation increment when increment.Target is IPropertyReferenceOperation:
                        _events.Add(new TimelineEvent
                        {
                            Kind = EventKind.PropertyAssignment,
                            SpanStart = increment.Syntax.SpanStart,
                            SpanLength = increment.Syntax.Span.Length,
                            Operation = increment,
                            Value = increment.Target,
                        });
                        break;

                    case IInvocationOperation invocation:
                        _events.Add(new TimelineEvent
                        {
                            Kind = EventKind.Invocation,
                            SpanStart = invocation.Syntax.SpanStart,
                            SpanLength = invocation.Syntax.Span.Length,
                            Operation = invocation,
                        });
                        break;
                }
            }

            _events.Sort((a, b) =>
            {
                var c = a.SpanStart.CompareTo(b.SpanStart);
                return c != 0 ? c : a.SpanLength.CompareTo(b.SpanLength);
            });
        }

        /// <summary>Gets the symbol bound by an assignment/declaration target (locals and parameters only).</summary>
        private static bool TryGetBindableSymbol(IOperation target, out ISymbol symbol)
        {
            switch (target)
            {
                case ILocalReferenceOperation local:
                    symbol = local.Local;
                    return true;
                case IParameterReferenceOperation parameter:
                    symbol = parameter.Parameter;
                    return true;
                default:
                    symbol = null!;
                    return false;
            }
        }

        /// <summary>The symbol declared by a loop control variable or declaration expression.</summary>
        private static ISymbol? DeclaredSymbolOf(IOperation operation)
        {
            switch (operation)
            {
                case IVariableDeclaratorOperation declarator:
                    return declarator.Symbol;
                case ILocalReferenceOperation local when local.IsDeclaration:
                    return local.Local;
                default:
                    return null;
            }
        }

        private void AddBinding(ISymbol symbol, IOperation value)
        {
            if (!_bindings.TryGetValue(symbol, out var list))
            {
                list = new List<IOperation>();
                _bindings[symbol] = list;
            }

            list.Add(value);
        }

        private static IEnumerable<IOperation> DescendantsAndSelf(IOperation root)
        {
            var stack = new Stack<IOperation>();
            stack.Push(root);
            while (stack.Count > 0)
            {
                var operation = stack.Pop();
                yield return operation;
                if (operation is IAnonymousFunctionOperation or ILocalFunctionOperation) continue;
                var children = operation.ChildOperations.ToImmutableArray();
                for (var i = children.Length - 1; i >= 0; i--) stack.Push(children[i]);
            }
        }

        // ---- timeline ------------------------------------------------------------

        private void ProcessTimeline()
        {
            foreach (var timelineEvent in _events)
            {
                switch (timelineEvent.Kind)
                {
                    case EventKind.Binding:
                        ProcessBinding(timelineEvent);
                        break;
                    case EventKind.Invocation:
                        ProcessInvocation((IInvocationOperation)timelineEvent.Operation!);
                        break;
                    case EventKind.PropertyAssignment:
                        ProcessPropertyAssignment(timelineEvent);
                        break;
                }
            }
        }

        private void ProcessBinding(TimelineEvent timelineEvent)
        {
            var symbol = timelineEvent.Symbol!;
            var value = timelineEvent.Value;
            if (value is null)
            {
                _locals[symbol] = null;
                return;
            }

            InstanceRecord? record;
            if (timelineEvent.IsForeachElement)
            {
                // Element of a tracked collection (or of an untracked collection: unknown).
                record = EvaluateInstance(value, elementOfCollection: true);
            }
            else
            {
                record = EvaluateInstance(value, elementOfCollection: false);
            }

            if (record is not null && record.LocalName.Length == 0) record.LocalName = symbol.Name;
            _locals[symbol] = record;
        }

        /// <summary>
        /// Evaluates whether an expression denotes a tracked entity instance (or collection of
        /// tracked entities), a no-tracking instance, or an instance from an untraceable query.
        /// Returns null for anything else (unknown provenance).
        /// </summary>
        private InstanceRecord? EvaluateInstance(IOperation expression, bool elementOfCollection, bool awaited = false)
        {
            expression = Unwrap(expression);
            switch (expression)
            {
                case IAwaitOperation awaitOp:
                    return EvaluateInstance(awaitOp.Operation, elementOfCollection, awaited: true);
                case ILocalReferenceOperation local:
                    return _locals.TryGetValue(local.Local, out var current) ? current : null;
                case IArrayElementReferenceOperation elementAccess:
                {
                    var collectionExpression = elementAccess.ArrayReference;
                    return collectionExpression is null ? null : EvaluateInstance(collectionExpression, elementOfCollection: true);
                }
                case IInvocationOperation invocation:
                    return EvaluateTerminalResult(invocation, elementOfCollection, awaited);
                default:
                    return null;
            }
        }

        private InstanceRecord? EvaluateTerminalResult(IInvocationOperation invocation, bool elementOfCollection, bool awaited = false)
        {
            var method = invocation.TargetMethod;
            if (method?.ContainingType is null) return null;
            var name = method.Name;
            if (!EfCoreSymbols.ReadMethods.Contains(name)) return null;
            if (!IsTerminalReadGate(method)) return null;

            var resultType = invocation.Type;
            if (!awaited && resultType is INamedTypeSymbol { IsGenericType: true } genericResult
                && _compilation.GetTypeByMetadataName("System.Threading.Tasks.Task`1") is { } taskDef
                && SymbolEqualityComparer.Default.Equals(genericResult.ConstructedFrom, taskDef))
            {
                return null; // unawaited task: the instance is not yet materialized here.
            }

            if (awaited && resultType is INamedTypeSymbol { IsGenericType: true } taskResult
                && _compilation.GetTypeByMetadataName("System.Threading.Tasks.Task`1") is { } taskDef2
                && SymbolEqualityComparer.Default.Equals(taskResult.ConstructedFrom, taskDef2))
            {
                resultType = taskResult.TypeArguments.Length == 1 ? taskResult.TypeArguments[0] : resultType;
            }

            var receiver = ReceiverArgument(invocation);
            var trace = receiver is null ? new TraceResult() : TraceQuery(receiver, new HashSet<ISymbol>(SymbolEqualityComparer.Default));
            var validSources = trace.Sources
                .Where(s => _owner.FindMappedEntity(s.Context, s.EntityType) is not null)
                .ToList();

            INamedTypeSymbol? entityType = null;
            var isCollection = false;
            if (name is "Find" or "FindAsync")
            {
                entityType = EfCoreSymbols.GetDbSetEntityType(method.ContainingType);
            }
            else
            {
                (entityType, isCollection) = ElementTypeOfResult(resultType, validSources);
            }

            if (entityType is null && validSources.Count > 0) entityType = validSources[0].EntityType;
            if (entityType is null) return null;

            QuerySource? source = validSources.FirstOrDefault(s => SymbolEqualityComparer.Default.Equals(s.EntityType, entityType))
                ?? validSources.FirstOrDefault();

            var location = _owner.LocationOf(invocation);
            if (location is null) return null;

            InstanceProvenance provenance;
            if (source is not null)
            {
                provenance = trace.HasAsNoTracking ? InstanceProvenance.NoTracking : InstanceProvenance.Tracked;
            }
            else if (trace.UnresolvedReason is not null || IsQueryableTyped(receiver))
            {
                provenance = InstanceProvenance.Untraceable;
            }
            else
            {
                return null;
            }

            // Prefer the mapped properties of the entity as discovered in the retrieval context:
            // DbContextDiscovery has already applied that context's fluent Ignore(property)
            // configurations (and NotMapped exclusions) to it. Recomputing the property list from
            // the CLR type alone would silently re-admit fluent-ignored properties as tracked
            // modifications. The CLR-type computation is only the fallback for untraceable sources.
            var discoveredEntity = source?.Context is not null
                ? _owner.FindMappedEntity(source.Context, entityType)
                : null;
            var record = new InstanceRecord
            {
                Id = _nextRecordId++,
                EntityType = entityType,
                Context = source?.Context,
                ContextToken = source?.ContextToken ?? "",
                Provenance = provenance,
                IsCollection = isCollection && !elementOfCollection,
                RetrievalLocation = location,
                RetrievalKind = name,
                MappedPropertyNames = new HashSet<string>(
                    discoveredEntity?.MappedProperties ?? DbContextDiscovery.MappedPropertyNames(entityType),
                    StringComparer.Ordinal),
                MappedPropertiesKnown = discoveredEntity is not null,
            };
            _records.Add(record);
            return record;
        }

        private (INamedTypeSymbol? EntityType, bool IsCollection) ElementTypeOfResult(
            ITypeSymbol? resultType, IReadOnlyList<QuerySource> validSources)
        {
            if (resultType is null) return (null, false);
            if (resultType is INamedTypeSymbol namedResult)
            {
                // Single entity result (primitives such as Count()/Any() results are excluded).
                if (namedResult.SpecialType != SpecialType.None) return (null, false);
                if (validSources.Any(s => SymbolEqualityComparer.Default.Equals(s.EntityType, namedResult)))
                    return (namedResult, false);
                if (!namedResult.IsGenericType) return (namedResult, false);
            }

            if (resultType is IArrayTypeSymbol arrayType)
            {
                return (arrayType.ElementType as INamedTypeSymbol, true);
            }

            if (resultType is INamedTypeSymbol generic && generic.IsGenericType && generic.TypeArguments.Length == 1)
            {
                // List<T>, IReadOnlyList<T>, IEnumerable<T>, HashSet<T>, ICollection<T>, ...
                return (generic.TypeArguments[0] as INamedTypeSymbol, true);
            }

            return (null, false);
        }

        private bool IsQueryableTyped(IOperation? expression) =>
            expression is not null && EfCoreSymbols.TryGetQueryableElementType(expression.Type, _compilation, out _);

        /// <summary>True when the type is a sequence of entity-like elements (Join/GroupJoin inner sources).</summary>
        private bool IsSequenceOfEntity(ITypeSymbol? type)
        {
            if (type is not INamedTypeSymbol named) return false;
            var enumerable = _compilation.GetTypeByMetadataName("System.Collections.Generic.IEnumerable`1");
            var queryable = _compilation.GetTypeByMetadataName("System.Linq.IQueryable`1");
            var candidates = new List<INamedTypeSymbol> { named };
            candidates.AddRange(named.Interfaces);
            candidates.AddRange(named.AllInterfaces);
            foreach (var candidate in candidates)
            {
                var definition = candidate.ConstructedFrom ?? candidate;
                if ((enumerable is not null && SymbolEqualityComparer.Default.Equals(definition, enumerable))
                    || (queryable is not null && SymbolEqualityComparer.Default.Equals(definition, queryable)))
                {
                    if (candidate.TypeArguments.Length == 1 && candidate.TypeArguments[0] is INamedTypeSymbol element
                        && element.TypeKind == TypeKind.Class && element.SpecialType == SpecialType.None)
                    {
                        return true;
                    }
                }
            }

            return false;
        }

        private bool IsTerminalReadGate(IMethodSymbol method)
        {
            var containing = method.ContainingType;
            if (containing is null) return false;
            if (_types.Queryable is not null && SymbolEqualityComparer.Default.Equals(containing.ConstructedFrom, _types.Queryable)) return true;
            if (_types.Enumerable is not null && SymbolEqualityComparer.Default.Equals(containing.ConstructedFrom, _types.Enumerable)) return true;
            if (_types.DbSet is not null && SymbolEqualityComparer.Default.Equals(containing.ConstructedFrom, _types.DbSet)) return true;
            return EfCoreSymbols.IsEntityFrameworkMethod(method);
        }

        // ---- invocation classification ------------------------------------------

        private void ProcessInvocation(IInvocationOperation invocation)
        {
            var method = invocation.TargetMethod;
            if (method?.ContainingType is null) return;
            var containing = method.ContainingType;
            var name = method.Name;
            var location = _owner.LocationOf(invocation);
            if (location is null) return;

            // SaveChanges / SaveChangesAsync on a DbContext receiver: save event only.
            if ((name is "SaveChanges" or "SaveChangesAsync") && EfCoreSymbols.IsDbContext(containing, _compilation))
            {
                var receiver = ReceiverArgument(invocation);
                _saves.Add(new SaveEvent
                {
                    ContextToken = ContextTokenFor(receiver),
                    Operation = invocation,
                    Location = location,
                    ApiSignature = ApiSignatureOf(method),
                });
                return;
            }

            // ChangeTracker.Clear(): invalidates tracked instances of that context.
            if (name == "Clear" && _types.ChangeTracker is not null
                && SymbolEqualityComparer.Default.Equals(containing.ConstructedFrom, _types.ChangeTracker))
            {
                var receiver = ReceiverArgument(invocation);
                var token = receiver is IPropertyReferenceOperation { Property.Name: "ChangeTracker" } trackerProperty
                    ? ContextTokenFor(trackerProperty.Instance)
                    : ContextTokenFor(receiver);
                foreach (var record in _records.Where(r => r.ContextToken == token))
                {
                    record.Detached = true;
                    record.InvalidationSpanStarts.Add(invocation.Syntax.SpanStart);
                }

                return;
            }

            // Find / FindAsync on DbSet<T>.
            if ((name is "Find" or "FindAsync") && _types.DbSet is not null
                && SymbolEqualityComparer.Default.Equals(containing.ConstructedFrom, _types.DbSet))
            {
                var entityType = EfCoreSymbols.GetDbSetEntityType(containing);
                EmitRead(invocation, method, name, location,
                    ReceiverArgument(invocation), entityType, isFind: true);
                return;
            }

            // Bulk writes (ExecuteUpdate/Delete and async forms) on IQueryable<T>.
            if (EfCoreSymbols.BulkWriteMethods.Contains(name) && EfCoreSymbols.IsEntityFrameworkMethod(method))
            {
                EmitBulkWrite(invocation, method, name, location);
                return;
            }

            // Raw SQL execution: confirmed EF Core API, unsupported by the Stage 2 rules.
            if (EfCoreSymbols.RawSqlMethods.Contains(name) && EfCoreSymbols.IsEntityFrameworkMethod(method))
            {
                var context = _owner.ResolveContextForReceiver(ReceiverArgument(invocation), _compilation, out _);
                Emit(_caller.ClassId, context?.ContextId.Key ?? "", "", OperationCategory.Unsupported, name,
                    ApiSignatureOf(method), location, OperationSupportStatus.Unsupported, "Unsupported",
                    "rawSqlUnsupported", null);
                _owner.AddDiagnostic("rawSqlUnsupported",
                    $"Raw SQL operation '{name}' is outside the supported Stage 2 operation families.",
                    location, ApiSignatureOf(method));
                return;
            }

            // Terminal reads.
            if (EfCoreSymbols.ReadMethods.Contains(name) && IsTerminalReadGate(method))
            {
                EmitRead(invocation, method, name, location, ReceiverArgument(invocation), entityTypeHint: null, isFind: false);
                return;
            }

            // Explicit writes on DbContext / DbSet<T>.
            if (EfCoreSymbols.WriteAMethods.Contains(name)
                && (EfCoreSymbols.IsDbContext(containing, _compilation)
                    || (_types.DbSet is not null && SymbolEqualityComparer.Default.Equals(containing.ConstructedFrom, _types.DbSet))))
            {
                EmitExplicitWrite(invocation, method, name, location, containing);
                return;
            }
        }

        private void EmitRead(IInvocationOperation invocation, IMethodSymbol method, string name, SourceLocation location,
            IOperation? receiver, INamedTypeSymbol? entityTypeHint, bool isFind)
        {
            var trace = receiver is null
                ? new TraceResult()
                : TraceQuery(receiver, new HashSet<ISymbol>(SymbolEqualityComparer.Default));
            var emitted = false;
            foreach (var source in trace.Sources)
            {
                var entityType = isFind && entityTypeHint is not null ? entityTypeHint : source.EntityType;
                if (_owner.FindMappedEntity(source.Context, entityType) is null) continue;
                emitted = true;
                Emit(_caller.ClassId, source.Context.ContextId.Key,
                    new EntityId(source.Context.ContextId, ProductionClassScanner.SymbolName(entityType)).Key,
                    OperationCategory.Read, name, ApiSignatureOf(method), location,
                    OperationSupportStatus.Supported, "Resolved", null, null);
            }

            if (emitted) return;

            string reason;
            if (trace.Sources.Count > 0) reason = "entityNotMappedInContext";
            else if (trace.UnresolvedReason is not null) reason = trace.UnresolvedReason;
            else if (isFind) reason = "untraceableDbSetSource";
            else if (IsQueryableTyped(receiver)) reason = "untraceableQuerySource";
            else return; // plain LINQ-to-objects over a non-EF source: not a persistence operation.

            // Entity (for Find) may be known while the context is not: no EntityId can be formed.
            Emit(_caller.ClassId, "", "", OperationCategory.Unresolved, name, ApiSignatureOf(method), location,
                OperationSupportStatus.Unresolved, "Unresolved", reason, null);
            _owner.AddDiagnostic(reason,
                $"Read operation '{name}' in method '{_method.Name}' could not be traced to a mapped EF Core source ({reason}).",
                location, ApiSignatureOf(method));
        }

        private void EmitBulkWrite(IInvocationOperation invocation, IMethodSymbol method, string name, SourceLocation location)
        {
            var receiver = ReceiverArgument(invocation);
            var trace = receiver is null
                ? new TraceResult()
                : TraceQuery(receiver, new HashSet<ISymbol>(SymbolEqualityComparer.Default));
            var emitted = false;
            foreach (var source in trace.Sources)
            {
                if (_owner.FindMappedEntity(source.Context, source.EntityType) is null) continue;
                emitted = true;
                Emit(_caller.ClassId, source.Context.ContextId.Key,
                    new EntityId(source.Context.ContextId, ProductionClassScanner.SymbolName(source.EntityType)).Key,
                    OperationCategory.WriteA, name, ApiSignatureOf(method), location,
                    OperationSupportStatus.Supported, "Resolved", null, null);
            }

            if (emitted) return;
            if (trace.Sources.Count > 0)
            {
                EmitUnresolvedWrite(invocation, method, name, location, "entityNotMappedInContext");
            }
            else if (trace.UnresolvedReason is not null)
            {
                EmitUnresolvedWrite(invocation, method, name, location, trace.UnresolvedReason);
            }
            else if (IsQueryableTyped(receiver))
            {
                EmitUnresolvedWrite(invocation, method, name, location, "untraceableQuerySource");
            }
        }

        private void EmitUnresolvedWrite(IInvocationOperation invocation, IMethodSymbol method, string name, SourceLocation location, string reason)
        {
            Emit(_caller.ClassId, "", "", OperationCategory.Unresolved, name, ApiSignatureOf(method), location,
                OperationSupportStatus.Unresolved, "Unresolved", reason, null);
            _owner.AddDiagnostic(reason,
                $"Write operation '{name}' in method '{_method.Name}' could not be resolved to a mapped entity ({reason}).",
                location, ApiSignatureOf(method));
        }

        private void EmitExplicitWrite(IInvocationOperation invocation, IMethodSymbol method, string name, SourceLocation location, INamedTypeSymbol containing)
        {
            var receiver = ReceiverArgument(invocation);
            var isDbSet = _types.DbSet is not null
                && SymbolEqualityComparer.Default.Equals(containing.ConstructedFrom, _types.DbSet);

            // Timeline side effect: an explicit write on a tracked local covers later modifications.
            MarkSuppressedIfLocalArgument(invocation);

            if (isDbSet)
            {
                var entityType = EfCoreSymbols.GetDbSetEntityType(containing);
                var trace = receiver is null
                ? new TraceResult()
                : TraceQuery(receiver, new HashSet<ISymbol>(SymbolEqualityComparer.Default));
                var emitted = false;
                foreach (var source in trace.Sources)
                {
                    var mappedType = entityType ?? source.EntityType;
                    if (_owner.FindMappedEntity(source.Context, mappedType) is null) continue;
                    emitted = true;
                    Emit(_caller.ClassId, source.Context.ContextId.Key,
                        new EntityId(source.Context.ContextId, ProductionClassScanner.SymbolName(mappedType)).Key,
                        OperationCategory.WriteA, name, ApiSignatureOf(method), location,
                        OperationSupportStatus.Supported, "Resolved", null, null);
                }

                if (emitted) return;
                if (trace.Sources.Count > 0) EmitUnresolvedWrite(invocation, method, name, location, "entityNotMappedInContext");
                else if (trace.UnresolvedReason is not null) EmitUnresolvedWrite(invocation, method, name, location, trace.UnresolvedReason);
                else EmitUnresolvedWrite(invocation, method, name, location, "untraceableDbSetSource");
                return;
            }

            // DbContext mutation: context from the receiver, entity from the argument.
            var context = _owner.ResolveContextForReceiver(receiver, _compilation, out var failReason);
            var entityTypeFromArgument = EntityTypeOfWriteArgument(invocation);
            if (context is null)
            {
                EmitUnresolvedWrite(invocation, method, name, location, failReason ?? "unresolvedContext");
                return;
            }

            if (entityTypeFromArgument is null)
            {
                EmitUnresolvedWrite(invocation, method, name, location, "unresolvedEntityType");
                return;
            }

            if (_owner.FindMappedEntity(context, entityTypeFromArgument) is null)
            {
                Emit(_caller.ClassId, context.ContextId.Key, "", OperationCategory.Unresolved, name, ApiSignatureOf(method), location,
                    OperationSupportStatus.Unresolved, "Unresolved", "entityNotMappedInContext", null);
                _owner.AddDiagnostic("entityNotMappedInContext",
                    $"Entity '{ProductionClassScanner.SymbolName(entityTypeFromArgument)}' is not mapped in context '{context.ContextId.Key}' (write '{name}').",
                    location, ApiSignatureOf(method));
                return;
            }

            Emit(_caller.ClassId, context.ContextId.Key,
                new EntityId(context.ContextId, ProductionClassScanner.SymbolName(entityTypeFromArgument)).Key,
                OperationCategory.WriteA, name, ApiSignatureOf(method), location,
                OperationSupportStatus.Supported, "Resolved", null, null);
        }

        private INamedTypeSymbol? EntityTypeOfWriteArgument(IInvocationOperation invocation)
        {
            if (invocation.Arguments.Length == 0) return null;
            var value = invocation.Arguments[0].Value;
            // A conversion to IEnumerable<object> hides the element type; unwrap it to the operand.
            while (value is IConversionOperation conversion && conversion.Operand is not null)
            {
                value = conversion.Operand;
            }

            var argumentType = value.Type;
            return ExtractEntityArgumentType(argumentType);
        }

        private INamedTypeSymbol? ExtractEntityArgumentType(ITypeSymbol? type)
        {
            if (type is null) return null;
            if (type is IArrayTypeSymbol array) return array.ElementType as INamedTypeSymbol;
            if (type is INamedTypeSymbol named && named.IsGenericType && named.TypeArguments.Length >= 1)
            {
                var definitionName = named.ConstructedFrom?.ToDisplayString() ?? "";
                if (definitionName.Contains("IEnumerable") || definitionName.Contains("IReadOnlyCollection")
                    || definitionName.Contains("ICollection") || definitionName.Contains("List")
                    || definitionName.Contains("IReadOnlyList"))
                {
                    return named.TypeArguments[0] as INamedTypeSymbol;
                }
            }

            return type as INamedTypeSymbol;
        }

        private void MarkSuppressedIfLocalArgument(IInvocationOperation invocation)
        {
            if (invocation.Arguments.Length == 0) return;
            var symbol = RootLocalSymbol(invocation.Arguments[0].Value);
            if (symbol is not null && _locals.TryGetValue(symbol, out var record) && record is not null)
            {
                record.SuppressedByExplicitWrite = true;
            }
        }

        private ISymbol? RootLocalSymbol(IOperation? expression)
        {
            var current = expression is null ? null : Unwrap(expression);
            while (current is not null)
            {
                switch (current)
                {
                    case ILocalReferenceOperation local:
                        return local.Local;
                    case IParameterReferenceOperation:
                        return null;
                    case IPropertyReferenceOperation property:
                        current = property.Instance is null ? null : Unwrap(property.Instance);
                        break;
                    case IFieldReferenceOperation field:
                        current = field.Instance is null ? null : Unwrap(field.Instance);
                        break;
                    case IArrayElementReferenceOperation elementAccess:
                        current = elementAccess.ArrayReference is null ? null : Unwrap(elementAccess.ArrayReference);
                        break;
                    default:
                        return null;
                }
            }

            return null;
        }

        // ---- Entry(...).State assignments ----------------------------------------

        private void ProcessPropertyAssignment(TimelineEvent timelineEvent)
        {
            var operation = timelineEvent.Operation!;
            var target = (IPropertyReferenceOperation)timelineEvent.Value!;

            // Entry(...).State writes are explicit writes (Category A), handled separately.
            // Increments/decrements on mapped properties are tracked modifications like assignments.
            if (operation is IAssignmentOperation assignment
                && target.Property?.Name == "State" && TryHandleEntryStateAssignment(assignment, target))
            {
                return;
            }

            // Tracked modification candidate.
            var rootSymbol = RootLocalSymbol(target.Instance);
            if (rootSymbol is null) return;
            if (!_locals.TryGetValue(rootSymbol, out var record) || record is null) return;
            if (record.Detached) return;
            var propertyName = target.Property?.Name;
            if (propertyName is null) return;
            // A property outside the known mapped set (NotMapped, or fluent Ignore in the retrieval
            // context) is not a mapped-property modification and cannot support a tracked write.
            if ((record.MappedPropertiesKnown || record.MappedPropertyNames.Count > 0)
                && !record.MappedPropertyNames.Contains(propertyName)) return;

            var location = _owner.LocationOf(operation);
            if (location is null) return;
            record.Modifications.Add(new ModificationEvent
            {
                Record = record,
                PropertyName = propertyName,
                Operation = operation,
                Location = location,
            });
        }

        private bool TryHandleEntryStateAssignment(IAssignmentOperation assignment, IPropertyReferenceOperation target)
        {
            var instanceType = target.Instance?.Type as INamedTypeSymbol;
            if (instanceType is null) return false;
            var isEntry = (_types.EntityEntry is not null
                            && SymbolEqualityComparer.Default.Equals(instanceType.ConstructedFrom, _types.EntityEntry))
                || (_types.EntityEntryNonGeneric is not null
                    && SymbolEqualityComparer.Default.Equals(instanceType.ConstructedFrom, _types.EntityEntryNonGeneric));
            if (!isEntry) return false;

            var value = Unwrap(assignment.Value);
            if (value is not IFieldReferenceOperation fieldReference) return false;
            var field = fieldReference.Field;
            if (field?.ContainingType is null) return false;
            if (_types.EntityState is null
                || !SymbolEqualityComparer.Default.Equals(field.ContainingType.ConstructedFrom, _types.EntityState))
            {
                return false;
            }

            var stateName = field.Name;
            var location = _owner.LocationOf(assignment);
            if (location is null) return true;

            // Find the Entry(...) invocation behind the instance (direct or through a local).
            var entryInvocation = FindEntryInvocation(target.Instance);
            var contextReceiver = entryInvocation is null ? null : ReceiverArgument(entryInvocation);
            var context = contextReceiver is null
                ? null
                : _owner.ResolveContextForReceiver(contextReceiver, _compilation, out _);

            INamedTypeSymbol? entityType = null;
            if (instanceType.IsGenericType && instanceType.TypeArguments.Length == 1)
            {
                entityType = instanceType.TypeArguments[0] as INamedTypeSymbol;
            }

            entityType ??= entryInvocation is { Arguments.Length: > 0 }
                ? ExtractEntityArgumentType(Unwrap(entryInvocation.Arguments[0].Value).Type)
                : null;

            if (stateName == "Detached")
            {
                var argumentSymbol = entryInvocation is { Arguments.Length: > 0 }
                    ? RootLocalSymbol(entryInvocation.Arguments[0].Value)
                    : null;
                if (argumentSymbol is not null && _locals.TryGetValue(argumentSymbol, out var record) && record is not null)
                {
                    record.Detached = true;
                    record.InvalidationSpanStarts.Add(assignment.Syntax.SpanStart);
                }

                return true;
            }

            if (!EfCoreSymbols.TrackedEntityStates.Contains(stateName)) return true;

            var kind = $"EntityState.{stateName}";
            if (context is null || entityType is null)
            {
                EmitUnresolvedAssignment(assignment, kind, location);
                return true;
            }

            if (_owner.FindMappedEntity(context, entityType) is null)
            {
                Emit(_caller.ClassId, context.ContextId.Key, "", OperationCategory.Unresolved, kind,
                    $"Entry().State = EntityState.{stateName}", location,
                    OperationSupportStatus.Unresolved, "Unresolved", "entityNotMappedInContext", null);
                _owner.AddDiagnostic("entityNotMappedInContext",
                    $"Entity '{ProductionClassScanner.SymbolName(entityType)}' is not mapped in context '{context.ContextId.Key}' (state write '{kind}').",
                    location, $"Entry().State = EntityState.{stateName}");
                return true;
            }

            Emit(_caller.ClassId, context.ContextId.Key,
                new EntityId(context.ContextId, ProductionClassScanner.SymbolName(entityType)).Key,
                OperationCategory.WriteA, kind, $"Entry().State = EntityState.{stateName}", location,
                OperationSupportStatus.Supported, "Resolved", null, null);

            // The explicit state write covers the instance: suppress a duplicate tracked episode.
            var localSymbol = entryInvocation is { Arguments.Length: > 0 }
                ? RootLocalSymbol(entryInvocation.Arguments[0].Value)
                : null;
            if (localSymbol is not null && _locals.TryGetValue(localSymbol, out var entityRecord) && entityRecord is not null)
            {
                entityRecord.SuppressedByExplicitWrite = true;
            }

            return true;
        }

        private void EmitUnresolvedAssignment(IAssignmentOperation assignment, string kind, SourceLocation location)
        {
            Emit(_caller.ClassId, "", "", OperationCategory.Unresolved, kind,
                $"Entry().State assignment", location, OperationSupportStatus.Unresolved, "Unresolved",
                "unresolvedContext", null);
            _owner.AddDiagnostic("unresolvedContext",
                $"EntityState assignment in method '{_method.Name}' could not be resolved to a context.",
                location, assignment.Syntax.ToString());
        }

        private IInvocationOperation? FindEntryInvocation(IOperation? instance) =>
            FindEntryInvocation(instance, new HashSet<ISymbol>(SymbolEqualityComparer.Default));

        private IInvocationOperation? FindEntryInvocation(IOperation? instance, HashSet<ISymbol> visited)
        {
            if (instance is null) return null;
            var current = Unwrap(instance);
            if (current is IInvocationOperation invocation && invocation.TargetMethod?.Name == "Entry")
            {
                return invocation;
            }

            if (current is ILocalReferenceOperation local && visited.Add(local.Local)
                && _bindings.TryGetValue(local.Local, out var boundExpressions))
            {
                foreach (var bound in boundExpressions)
                {
                    var candidate = FindEntryInvocation(bound, visited);
                    if (candidate is not null) return candidate;
                }
            }

            return null;
        }

        // ---- tracked episodes ----------------------------------------------------

        private void EmitTrackedEpisodes()
        {
            var orderedSaves = _saves.OrderBy(s => s.Operation.Syntax.SpanStart).ToList();
            foreach (var record in _records)
            {
                if (record.Modifications.Count == 0) continue;
                var mods = record.Modifications.OrderBy(m => m.Operation.Syntax.SpanStart).ToList();

                if (record.Provenance == InstanceProvenance.Tracked && !record.SuppressedByExplicitWrite)
                {
                    var episodes = new Dictionary<SaveEvent, List<ModificationEvent>>();
                    var leftover = new List<ModificationEvent>();
                    // CanReach resets _blockMappingFailed on every probe; accumulate it here so the
                    // leftover diagnostic below reflects every probe, not only the last one. This
                    // affects only the recorded unresolved reason, never confirmation.
                    var anyBlockMappingFailure = false;
                    foreach (var mod in mods)
                    {
                        SaveEvent? save = null;
                        foreach (var candidate in orderedSaves)
                        {
                            if (candidate.ContextToken != record.ContextToken
                                || candidate.Operation.Syntax.SpanStart <= mod.Operation.Syntax.SpanStart
                                || InvalidatedBetween(record, mod, candidate))
                            {
                                continue;
                            }

                            var canReach = CanReach(mod.Operation, candidate.Operation);
                            anyBlockMappingFailure |= _blockMappingFailed;
                            if (canReach)
                            {
                                save = candidate;
                                break;
                            }
                        }
                        if (save is null)
                        {
                            leftover.Add(mod);
                        }
                        else
                        {
                            if (!episodes.TryGetValue(save, out var list))
                            {
                                list = new List<ModificationEvent>();
                                episodes[save] = list;
                            }

                            list.Add(mod);
                        }
                    }

                    foreach (var (save, episodeMods) in episodes.OrderBy(kv => kv.Key.Operation.Syntax.SpanStart))
                    {
                        EmitTrackedEpisode(record, episodeMods, save, confirmed: true, reason: null);
                    }

                    if (leftover.Count > 0 && orderedSaves.Count > 0)
                    {
                        var leftoverReason = !GraphAvailable()
                            ? "controlFlowUnavailable"
                            : anyBlockMappingFailure ? "operationBlockMappingUnavailable" : "noFeasibleSave";
                        EmitTrackedEpisode(record, leftover, null, confirmed: false, reason: leftoverReason);
                    }
                }
                else if (record.Provenance == InstanceProvenance.NoTracking && !record.SuppressedByExplicitWrite)
                {
                    var episodes = new Dictionary<SaveEvent, List<ModificationEvent>>();
                    foreach (var mod in mods)
                    {
                    var save = orderedSaves.FirstOrDefault(s =>
                        s.ContextToken == record.ContextToken
                        && s.Operation.Syntax.SpanStart > mod.Operation.Syntax.SpanStart);
                    if (save is null) continue;
                        if (!episodes.TryGetValue(save, out var list))
                        {
                            list = new List<ModificationEvent>();
                            episodes[save] = list;
                        }

                        list.Add(mod);
                    }

                    foreach (var (save, episodeMods) in episodes.OrderBy(kv => kv.Key.Operation.Syntax.SpanStart))
                    {
                        EmitTrackedEpisode(record, episodeMods, save, confirmed: false, reason: "noTrackingSource");
                    }
                }
                else if (record.Provenance == InstanceProvenance.Untraceable && !record.SuppressedByExplicitWrite)
                {
                    var save = orderedSaves.FirstOrDefault(s => s.Operation.Syntax.SpanStart > mods[0].Operation.Syntax.SpanStart);
                    if (save is not null)
                    {
                        EmitTrackedEpisode(record, mods, save, confirmed: false, reason: "untraceableTrackingSource");
                    }
                }
            }
        }

        private bool InvalidatedBetween(InstanceRecord record, ModificationEvent mod, SaveEvent save)
        {
            foreach (var spanStart in record.InvalidationSpanStarts)
            {
                if (spanStart > mod.Operation.Syntax.SpanStart && spanStart < save.Operation.Syntax.SpanStart) return true;
            }

            return false;
        }

        private void EmitTrackedEpisode(InstanceRecord record, List<ModificationEvent> mods, SaveEvent? save, bool confirmed, string? reason)
        {
            var anchorLocation = save?.Location ?? mods[0].Location;
            var entityIdKey = record.Context is not null && record.EntityType is not null
                ? new EntityId(record.Context.ContextId, ProductionClassScanner.SymbolName(record.EntityType)).Key
                : "";
            var contextIdKey = record.Context?.ContextId.Key ?? "";
            var sameContext = save is not null && record.ContextToken.Length > 0 && save.ContextToken == record.ContextToken;
            var feasible = save is not null && GraphAvailable() && mods.Any(m => CanReach(m.Operation, save.Operation));
            var mappedEntityResolvable = record.Context is not null && record.EntityType is not null
                && _owner.FindMappedEntity(record.Context, record.EntityType) is not null;
            var knownLocal = record.LocalName.Length > 0;

            var supporting = new List<string>
            {
                $"retrieved via {record.RetrievalKind} at {record.RetrievalLocation.File}:{SpanOf(record.RetrievalLocation)}",
            };
            foreach (var mod in mods)
            {
                supporting.Add($"modified '{mod.PropertyName}' at {mod.Location.File}:{SpanOf(mod.Location)}");
            }

            if (save is not null)
            {
                supporting.Add($"saved at {save.Location.File}:{SpanOf(save.Location)}");
                supporting.Add(GraphAvailable()
                    ? "control-flow reachability verified"
                    : "control-flow graph unavailable: path not confirmed");
            }

            var evidence = new TrackingEvidence
            {
                Key = "",
                RetrievalSite = $"{record.RetrievalLocation.File}:{SpanOf(record.RetrievalLocation)}",
                RetrievalLocation = record.RetrievalLocation,
                LocalInstance = record.LocalName.Length > 0 ? record.LocalName : "(unknown)",
                EntityId = entityIdKey,
                ContextId = contextIdKey,
                ModifiedProperties = mods.Select(m => m.PropertyName).Distinct(StringComparer.Ordinal).OrderBy(p => p, StringComparer.Ordinal).ToList(),
                ModificationLocations = mods.Select(m => m.Location).ToList(),
                SaveSite = save is null ? "" : $"{save.Location.File}:{SpanOf(save.Location)}",
                SaveLocation = save?.Location ?? mods[0].Location,
                SameContext = sameContext,
                FeasiblePath = feasible,
                UnresolvedReason = reason,
                SupportingEvidence = supporting,
            };

            if (confirmed && feasible && sameContext && mappedEntityResolvable && knownLocal)
            {
                var raw = Emit(_caller.ClassId, contextIdKey, entityIdKey, OperationCategory.WriteB,
                    "TrackedModification", save!.ApiSignature, save.Location,
                    OperationSupportStatus.Supported, "Resolved", null, $"{save.Location.File}:{SpanOf(save.Location)}");
                // Lookup distinguishes rebindings. Aliases of one record retain its original local.
                var identity = string.Join('\0', "tracked-v1", raw.Location.File, raw.ClassId,
                    raw.MethodId, contextIdKey, entityIdKey, evidence.LocalInstance,
                    SpanOf(record.RetrievalLocation), SpanOf(save.Location));
                raw.EpisodeId = Convert.ToHexStringLower(System.Security.Cryptography.SHA256.HashData(
                    System.Text.Encoding.UTF8.GetBytes(identity)));
                raw.Evidence = evidence;
                raw.EvidenceLocations.AddRange(mods.Select(m => m.Location));
            }
            else if (confirmed)
            {
                // Sufficient evidence could not be established for every required element.
                var insufficient = !feasible ? "controlFlowUnavailable"
                    : !sameContext ? "differentContextInstance"
                    : !mappedEntityResolvable ? "entityNotMappedInContext"
                    : "unknownLocalInstance";
                var raw = Emit(_caller.ClassId, contextIdKey, entityIdKey, OperationCategory.Unresolved,
                    "TrackedModification", "TrackedModification", anchorLocation,
                    OperationSupportStatus.Unresolved, "Unresolved", insufficient,
                    save is null ? null : $"{save.Location.File}:{SpanOf(save.Location)}");
                raw.Evidence = evidence;
                raw.EvidenceLocations.AddRange(mods.Select(m => m.Location));
                _owner.AddDiagnostic(insufficient,
                    $"Tracked modification in method '{_method.Name}' lacks sufficient evidence ({insufficient}).",
                    anchorLocation, string.Join("; ", supporting));
            }
            else
            {
                var raw = Emit(_caller.ClassId, contextIdKey, entityIdKey, OperationCategory.Unresolved,
                    "TrackedModification", "TrackedModification", anchorLocation,
                    OperationSupportStatus.Unresolved, "Unresolved", reason, save is null ? null : $"{save.Location.File}:{SpanOf(save.Location)}");
                raw.Evidence = evidence;
                raw.EvidenceLocations.AddRange(mods.Select(m => m.Location));
                _owner.AddDiagnostic(reason ?? "noFeasibleSave",
                    $"Tracked modification in method '{_method.Name}' is not a confirmed write ({reason}).",
                    anchorLocation, string.Join("; ", supporting));
            }
        }

        private bool GraphAvailable() => GetGraph() is not null;

        /// <summary>
        /// Feasibility: a save is feasible for a modification when it occurs later in source order
        /// and its basic block is reachable from the modification's block through the Roslyn
        /// control-flow successors (FallThroughSuccessor / ConditionalSuccessor destinations), so
        /// early returns, null guards and mutually exclusive branches are handled. A missing
        /// control-flow graph, an unreachable save or an unmapped operation never confirms a path.
        /// </summary>
        private bool CanReach(IOperation from, IOperation to)
        {
            _blockMappingFailed = false;
            if (to.Syntax.SpanStart < from.Syntax.SpanStart) return false;
            var graph = GetGraph();
            if (graph is null) return false;

            var fromBlock = FindBlock(graph, from.Syntax, _model);
            var toBlock = FindBlock(graph, to.Syntax, _model);
            if (fromBlock is null || toBlock is null)
            {
                _blockMappingFailed = true;
                return false;
            }

            var visited = new HashSet<int>();
            var queue = new Queue<BasicBlock>();
            queue.Enqueue(fromBlock);
            while (queue.Count > 0)
            {
                var block = queue.Dequeue();
                if (!visited.Add(block.Ordinal)) continue;
                if (block == toBlock) return true;
                foreach (var next in Successors(block))
                {
                    if (next is not null) queue.Enqueue(next);
                }
            }

            return false;
        }

        /// <summary>Supported control-flow successors of a basic block (null destinations skipped).</summary>
        private static IEnumerable<BasicBlock?> Successors(BasicBlock block)
        {
            yield return block.FallThroughSuccessor?.Destination;
            yield return block.ConditionalSuccessor?.Destination;
        }

        private ControlFlowGraph? GetGraph()
        {
            if (!_graphComputed)
            {
                _graphComputed = true;
                _graphFailure = null;
                try
                {
                    _graph = CreateControlFlowGraph(_root);
                }
                catch (Exception ex)
                {
                    _graph = null;
                    _graphFailure = ex.GetType().Name + ": " + ex.Message;
                }
            }

            return _graph;
        }

        /// <summary>
        /// Builds the control-flow graph from the valid operation root actually analyzed: method
        /// bodies, constructors, accessors and the other supported operation roots. SemanticModel
        /// .AnalyzeControlFlow returns a data-flow analysis result, not a control-flow graph.
        /// </summary>
        private ControlFlowGraph? CreateControlFlowGraph(IOperation root)
        {
            switch (root)
            {
                case Microsoft.CodeAnalysis.Operations.IMethodBodyOperation methodBody:
                    return ControlFlowGraph.Create(methodBody);
                case Microsoft.CodeAnalysis.Operations.IConstructorBodyOperation constructorBody:
                    return ControlFlowGraph.Create(constructorBody);
                case Microsoft.CodeAnalysis.Operations.IBlockOperation block:
                    return ControlFlowGraph.Create(block);
                case Microsoft.CodeAnalysis.Operations.IFieldInitializerOperation fieldInitializer:
                    return ControlFlowGraph.Create(fieldInitializer);
                case Microsoft.CodeAnalysis.Operations.IPropertyInitializerOperation propertyInitializer:
                    return ControlFlowGraph.Create(propertyInitializer);
                case Microsoft.CodeAnalysis.Operations.IParameterInitializerOperation parameterInitializer:
                    return ControlFlowGraph.Create(parameterInitializer);
                case Microsoft.CodeAnalysis.Operations.IAttributeOperation attribute:
                    return ControlFlowGraph.Create(attribute);
                default:
                    return ControlFlowGraph.Create(root.Syntax, _model);
            }
        }

        /// <summary>
        /// Maps a source syntax node to the basic block whose operations contain it. Operations are
        /// searched recursively because a source operation is not necessarily directly contained in
        /// the top-level block operation list; nested anonymous functions and local functions are
        /// resolved through their own control-flow graphs.
        /// </summary>
        private BasicBlock? FindBlock(ControlFlowGraph graph, SyntaxNode target, SemanticModel model)
        {
            var direct = FindBlockDirect(graph, target);
            if (direct is not null) return direct;

            foreach (var localFunction in graph.LocalFunctions)
            {
                ControlFlowGraph? nested;
                try
                {
                    nested = graph.GetLocalFunctionControlFlowGraph(localFunction);
                }
                catch (Exception)
                {
                    nested = null;
                }

                if (nested is null) continue;
                var found = FindBlock(nested, target, model);
                if (found is not null) return found;
            }

            foreach (var block in graph.Blocks)
            {
                foreach (var operation in block.Operations)
                {
                    foreach (var anonymous in AnonymousFunctionsIn(operation))
                    {
                        ControlFlowGraph? nested;
                        try
                        {
                            nested = graph.GetAnonymousFunctionControlFlowGraph(anonymous);
                        }
                        catch (Exception)
                        {
                            nested = null;
                        }

                        if (nested is null) continue;
                        var found = FindBlock(nested, target, model);
                        if (found is not null) return found;
                    }
                }
            }

            return null;
        }

        private static BasicBlock? FindBlockDirect(ControlFlowGraph graph, SyntaxNode target)
        {
            BasicBlock? exact = null;
            BasicBlock? ancestor = null;
            var ancestorSpan = int.MaxValue;
            foreach (var block in graph.Blocks)
            {
                foreach (var operation in block.Operations)
                {
                    if (ReferenceEquals(operation.Syntax, target))
                    {
                        exact ??= block;
                    }
                    else if (ContainsDescendant(operation, target, depth: 0))
                    {
                        var span = operation.Syntax.Span.Length;
                        if (span < ancestorSpan)
                        {
                            ancestorSpan = span;
                            ancestor = block;
                        }
                    }
                }
            }

            return exact ?? ancestor;
        }

        /// <summary>True when the operation subtree contains the target node.</summary>
        private static bool ContainsDescendant(IOperation operation, SyntaxNode target, int depth)
        {
            if (depth > 24) return false;
            if (!operation.Syntax.Span.Contains(target.Span)) return false;
            foreach (var child in operation.ChildOperations)
            {
                if (ContainsDescendant(child, target, depth + 1)) return true;
            }

            return true;
        }

        private static IEnumerable<IFlowAnonymousFunctionOperation> AnonymousFunctionsIn(IOperation operation)
        {
            if (operation is IFlowAnonymousFunctionOperation anonymous)
            {
                yield return anonymous;
                yield break;
            }

            foreach (var child in operation.ChildOperations)
            {
                foreach (var found in AnonymousFunctionsIn(child))
                {
                    yield return found;
                }
            }
        }

        // ---- query source tracing --------------------------------------------------

        private TraceResult TraceQuery(IOperation expression, HashSet<ISymbol> visited)
        {
            var result = new TraceResult();
            expression = Unwrap(expression);

            switch (expression)
            {
                case IPropertyReferenceOperation property when IsDbSetProperty(property):
                {
                    var entityType = EfCoreSymbols.GetDbSetEntityType(property.Property!.Type as INamedTypeSymbol);
                    if (entityType is null) break;
                    var context = _owner.ResolveContextForDbSetProperty(property, _compilation, out var failReason);
                    if (context is not null)
                    {
                        result.Sources.Add(new QuerySource
                        {
                            Context = context,
                            EntityType = entityType,
                            ContextToken = ContextTokenFor(property.Instance),
                        });
                    }
                    else
                    {
                        result.UnresolvedReason = failReason;
                    }

                    break;
                }

                case IFieldReferenceOperation field when _types.DbSet is not null
                    && field.Field?.Type is INamedTypeSymbol fieldType
                    && SymbolEqualityComparer.Default.Equals(fieldType.ConstructedFrom, _types.DbSet):
                {
                    var entityType = EfCoreSymbols.GetDbSetEntityType(fieldType);
                    if (entityType is null) break;
                    var context = ResolveContextForDbSetField(field, out var failReason);
                    if (context is not null)
                    {
                        result.Sources.Add(new QuerySource
                        {
                            Context = context,
                            EntityType = entityType,
                            ContextToken = ContextTokenFor(field.Instance),
                        });
                    }
                    else
                    {
                        result.UnresolvedReason = failReason;
                    }

                    break;
                }

                case IInvocationOperation invocation:
                    return TraceInvocation(invocation, visited);

                case ITranslatedQueryOperation translated:
                    return TraceQuery(translated.Operation, visited);

                case ILocalReferenceOperation local:
                    if (!visited.Add(local.Local)) break;
                    if (_bindings.TryGetValue(local.Local, out var boundExpressions))
                    {
                        foreach (var bound in boundExpressions)
                        {
                            var sub = TraceQuery(bound, visited);
                            MergeInto(result, sub);
                        }
                    }

                    break;

                default:
                    break;
            }

            return result;
        }

        private bool IsDbSetProperty(IPropertyReferenceOperation property) =>
            property.Property?.Type is INamedTypeSymbol propertyType
            && _types.DbSet is not null
            && SymbolEqualityComparer.Default.Equals(propertyType.ConstructedFrom, _types.DbSet);

        private DiscoveredContext? ResolveContextForDbSetField(IFieldReferenceOperation field, out string? failReason)
        {
            failReason = "unresolvedContext";
            var instanceType = field.Instance?.Type as INamedTypeSymbol;
            var context = instanceType is null ? null : _owner.ResolveContextByType(instanceType, _compilation, out failReason);
            context ??= field.Field?.ContainingType is null
                ? null
                : _owner.ResolveContextByType(field.Field.ContainingType, _compilation, out failReason);
            return context;
        }

        private TraceResult TraceInvocation(IInvocationOperation invocation, HashSet<ISymbol> visited)
        {
            var result = new TraceResult();
            var method = invocation.TargetMethod;
            if (method?.ContainingType is null) return result;
            var name = method.Name;

            // DbContext.Set<TEntity>() source.
            if (name == "Set" && method.IsGenericMethod && method.TypeArguments.Length == 1
                && EfCoreSymbols.IsDbContext(method.ContainingType, _compilation))
            {
                var entityType = method.TypeArguments[0] as INamedTypeSymbol;
                if (entityType is null) return result;
                var receiver = ReceiverArgument(invocation);
                var context = _owner.ResolveContextForReceiver(receiver, _compilation, out var failReason);
                if (context is not null)
                {
                    result.Sources.Add(new QuerySource
                    {
                        Context = context,
                        EntityType = entityType,
                        ContextToken = ContextTokenFor(receiver),
                    });
                }
                else
                {
                    result.UnresolvedReason = failReason;
                }

                return result;
            }

            // Materializing terminal: tracing stops (its elements are no longer a query).
            if (EfCoreSymbols.MaterializingMethods.Contains(name)) return result;

            // Composition operators continue the chain; anything else breaks it.
            if (!EfCoreSymbols.QueryCompositionMethods.Contains(name)) return result;

            var receiverExpression = ReceiverArgument(invocation);
            if (receiverExpression is not null)
            {
                MergeInto(result, TraceQuery(receiverExpression, visited));
            }

            if (name == "AsNoTracking") result.HasAsNoTracking = true;

            // Joined queries carry additional query sources as sequence arguments (Join/GroupJoin).
            foreach (var argument in invocation.Arguments)
            {
                if (argument.Parameter?.Ordinal == 0) continue;
                var traceInner = IsQueryLikeType(argument.Value.Type)
                    || ((name is "Join" or "GroupJoin") && IsSequenceOfEntity(argument.Value.Type));
                if (traceInner)
                {
                    MergeInto(result, TraceQuery(argument.Value, visited));
                }
            }

            return result;
        }

        /// <summary>
        /// True when a type could be an EF Core query sequence: IQueryable&lt;T&gt;, DbSet&lt;T&gt;, or any
        /// type implementing IQueryable&lt;T&gt; (the Join inner-sequence argument is declared as
        /// IEnumerable&lt;T&gt; but the actual expression is usually a DbSet&lt;T&gt; property).
        /// </summary>
        private bool IsQueryLikeType(ITypeSymbol? type)
        {
            if (type is null) return false;
            if (EfCoreSymbols.TryGetQueryableElementType(type, _compilation, out _)) return true;
            if (type is INamedTypeSymbol named)
            {
                if (_types.DbSet is not null && SymbolEqualityComparer.Default.Equals(named.ConstructedFrom, _types.DbSet)) return true;
                if (_types.IQueryable is not null)
                {
                    return named.AllInterfaces.Any(i => SymbolEqualityComparer.Default.Equals(i.ConstructedFrom, _types.IQueryable));
                }
            }

            return false;
        }

        private static void MergeInto(TraceResult target, TraceResult source)
        {
            target.Sources.AddRange(source.Sources);
            target.HasAsNoTracking |= source.HasAsNoTracking;
            target.UnresolvedReason ??= source.UnresolvedReason;
        }

        // ---- context instance tokens ----------------------------------------------

        /// <summary>
        /// Structural identity of a context receiver expression within a method. Two receivers with
        /// the same token are treated as the same context instance; distinct call sites never match.
        /// </summary>
        private string ContextTokenFor(IOperation? expression)
        {
            if (expression is null) return "expr:?";
            expression = Unwrap(expression);
            switch (expression)
            {
                case IInstanceReferenceOperation:
                    return "this";
                case ILocalReferenceOperation local:
                    return "local:" + local.Local.Name;
                case IParameterReferenceOperation parameter:
                    return "param:" + parameter.Parameter.Name;
                case IFieldReferenceOperation field:
                    return ContextTokenFor(field.Instance) + ".field:" + field.Field?.Name;
                case IPropertyReferenceOperation property:
                    return ContextTokenFor(property.Instance) + ".prop:" + (property.Property?.Name ?? "?");
                case IInvocationOperation:
                    return "call@" + expression.Syntax.SpanStart;
                default:
                    return "expr:" + expression.Syntax.SpanStart;
            }
        }

        // ---- emit helpers ------------------------------------------------------------

        private RawOperation Emit(string classId, string contextId, string entityId, OperationCategory category,
            string kind, string apiSignature, SourceLocation location, OperationSupportStatus support,
            string resolution, string? reason, string? saveEvidence)
        {
            var raw = new RawOperation
            {
                ClassId = classId,
                MethodId = _methodId,
                ContextId = contextId,
                EntityId = entityId,
                Category = category,
                OperationKind = kind,
                ApiSignature = apiSignature,
                Location = location,
                SupportStatus = support,
                ResolutionStatus = resolution,
                Reason = reason,
                SaveEvidence = saveEvidence,
            };
            _owner._rawOperations.Add(raw);
            return raw;
        }
    }

    private DiscoveredContext? ResolveContextForDbSetProperty(IPropertyReferenceOperation property, Compilation compilation, out string? failReason)
    {
        failReason = "unresolvedContext";
        var instanceType = property.Instance?.Type as INamedTypeSymbol;
        if (instanceType is not null)
        {
            var context = ResolveContextByType(instanceType, compilation, out failReason);
            if (context is not null) return context;
            if (failReason == "ambiguousContext") return null;
        }

        if (property.Property?.ContainingType is not null)
        {
            return ResolveContextByType(property.Property.ContainingType, compilation, out failReason);
        }

        return null;
    }
}


