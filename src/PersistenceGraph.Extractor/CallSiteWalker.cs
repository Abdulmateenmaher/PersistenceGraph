using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using Microsoft.CodeAnalysis.Operations;

namespace PersistenceGraph.Extractor;

public sealed record RawSite(
    string File,
    int StartLine,
    int StartColumn,
    int EndLine,
    int EndColumn,
    string Caller,
    string Target,
    string Method,
    string Dispatch,
    string CallKind);

public sealed record UnresolvedSite(string File, int Line, int Column, string Reason, string Evidence);

public sealed class CallSiteWalker
{
    private readonly Dictionary<string, ProductionClass> _classes;
    private readonly ILookup<string, string> _classesBySymbol;
    private readonly string _rootPath;
    private readonly HashSet<string> _seen = new();
    private readonly List<RawSite> _sites = new();
    private readonly List<UnresolvedSite> _unresolved = new();
    private readonly Stack<IAssignmentOperation> _assignmentStack = new();
    private int _skipRead;

    public CallSiteWalker(List<ProductionClass> classes, string rootPath)
    {
        _classes = classes.ToDictionary(c => c.ClassId);
        _rootPath = rootPath;
        _classesBySymbol = classes.ToLookup(c => ProductionClassScanner.SymbolName(c.Symbol), c => c.ClassId);
    }

    public IReadOnlyList<RawSite> Sites => _sites;

    public IReadOnlyList<UnresolvedSite> Unresolved => _unresolved;

    public void WalkClass(ProductionClass cls, Compilation compilation)
    {
        foreach (var member in cls.Symbol.GetMembers())
        {
            WalkMember(cls, member, compilation);
            if (member is IPropertySymbol property)
            {
                if (property.GetMethod is not null) WalkMember(cls, property.GetMethod, compilation);
                if (property.SetMethod is not null) WalkMember(cls, property.SetMethod, compilation);
            }
        }
    }

    private void WalkMember(ProductionClass cls, ISymbol member, Compilation compilation)
    {
        if (member is not IMethodSymbol method) return;
        var allowed = method.MethodKind switch
        {
            MethodKind.Ordinary => true,
            MethodKind.Constructor => true,
            MethodKind.StaticConstructor => true,
            MethodKind.Conversion => true,
            MethodKind.UserDefinedOperator => true,
            MethodKind.Destructor => true,
            MethodKind.PropertyGet => true,
            MethodKind.PropertySet => true,
            _ => false,
        };
        if (!allowed) return;
        foreach (var reference in method.DeclaringSyntaxReferences)
        {
            var syntax = reference.GetSyntax();
            var tree = syntax.SyntaxTree;
            var model = compilation.GetSemanticModel(tree);
            IOperation? root = null;
            if (syntax is BaseMethodDeclarationSyntax methodDecl)
            {
                root = methodDecl.Body is not null ? model.GetOperation(methodDecl.Body) : model.GetOperation(methodDecl);
            }
            else
            {
                root = model.GetOperation(syntax);
            }

            if (root is null) continue;
            var visitor = new SiteVisitor(this, cls);
            visitor.Visit(root);
        }
    }

    private sealed class SiteVisitor : OperationWalker
    {
        private readonly CallSiteWalker _owner;
        private readonly ProductionClass _caller;

        public SiteVisitor(CallSiteWalker owner, ProductionClass caller)
        {
            _owner = owner;
            _caller = caller;
        }

        public override void VisitInvocation(IInvocationOperation operation)
        {
            _owner.RecordInvocation(operation, _caller);
            base.VisitInvocation(operation);
        }

        public override void VisitObjectCreation(IObjectCreationOperation operation)
        {
            _owner.RecordObjectCreation(operation, _caller);
            base.VisitObjectCreation(operation);
        }

        public override void VisitPropertyReference(IPropertyReferenceOperation operation)
        {
            if (_owner._skipRead == 0 && !_owner.IsAssignmentTarget(operation))
            {
                _owner.RecordPropertyAccess(operation, _caller, read: true);
            }

            base.VisitPropertyReference(operation);
        }

        public override void VisitSimpleAssignment(ISimpleAssignmentOperation operation)
        {
            HandleTarget(operation);
            _owner._assignmentStack.Push(operation);
            try
            {
                base.VisitSimpleAssignment(operation);
            }
            finally
            {
                _owner._assignmentStack.Pop();
            }
        }

        public override void VisitCompoundAssignment(ICompoundAssignmentOperation operation)
        {
            HandleTarget(operation);
            _owner._assignmentStack.Push(operation);
            try
            {
                base.VisitCompoundAssignment(operation);
            }
            finally
            {
                _owner._assignmentStack.Pop();
            }
        }

        public override void VisitCoalesceAssignment(ICoalesceAssignmentOperation operation)
        {
            HandleTarget(operation);
            _owner._assignmentStack.Push(operation);
            try
            {
                base.VisitCoalesceAssignment(operation);
            }
            finally
            {
                _owner._assignmentStack.Pop();
            }
        }

        public override void VisitDeconstructionAssignment(IDeconstructionAssignmentOperation operation)
        {
            HandleTarget(operation);
            _owner._assignmentStack.Push(operation);
            try
            {
                base.VisitDeconstructionAssignment(operation);
            }
            finally
            {
                _owner._assignmentStack.Pop();
            }
        }

        private void HandleTarget(IAssignmentOperation operation)
        {
            if (operation.Target is IPropertyReferenceOperation propertyTarget)
            {
                _owner.RecordPropertyWrite(propertyTarget, _caller, operation is ICompoundAssignmentOperation || operation is ICoalesceAssignmentOperation);
            }
        }

        public override void VisitIncrementOrDecrement(IIncrementOrDecrementOperation operation)
        {
            if (operation.Target is IPropertyReferenceOperation propertyTarget)
            {
                _owner.RecordPropertyAccess(propertyTarget, _caller, read: true);
                _owner.RecordPropertyAccess(propertyTarget, _caller, read: false);
                _owner._skipRead++;
                try
                {
                    base.VisitIncrementOrDecrement(operation);
                }
                finally
                {
                    _owner._skipRead--;
                }

                return;
            }

            base.VisitIncrementOrDecrement(operation);
        }
    }

    public bool IsAssignmentTarget(IPropertyReferenceOperation operation)
    {
        if (_assignmentStack.Count == 0) return false;
        var top = _assignmentStack.Peek();
        return ReferenceEquals(top.Target, operation);
    }

    private void Record(ProductionClass caller, string targetKey, string method, string dispatch, string callKind, SyntaxNode syntax)
    {
        var location = syntax.GetLocation();
        if (!location.IsInSource) return;
        var lineSpan = location.GetLineSpan();
        var file = ProductionClassScanner.Relative(_rootPath, lineSpan.Path);
        var startLine = lineSpan.StartLinePosition.Line + 1;
        var startCol = lineSpan.StartLinePosition.Character + 1;
        var endLine = lineSpan.EndLinePosition.Line + 1;
        var endCol = lineSpan.EndLinePosition.Character + 1;
        var key = $"{file}|{startLine}|{startCol}|{targetKey}|{callKind}";
        if (!_seen.Add(key)) return;
        _sites.Add(new RawSite(file, startLine, startCol, endLine, endCol, caller.ClassId, targetKey, method, dispatch, callKind));
    }

    private void RecordUnresolved(string reason, SyntaxNode syntax, string evidence)
    {
        var location = syntax.GetLocation();
        if (!location.IsInSource) return;
        var lineSpan = location.GetLineSpan();
        var file = ProductionClassScanner.Relative(_rootPath, lineSpan.Path);
        var line = lineSpan.StartLinePosition.Line + 1;
        var col = lineSpan.StartLinePosition.Character + 1;
        var key = $"{file}|{line}|{col}|{reason}";
        if (!_seen.Add("U:" + key)) return;
        _unresolved.Add(new UnresolvedSite(file, line, col, reason, evidence));
    }

    public void RecordInvocation(IInvocationOperation operation, ProductionClass caller)
    {
        var method = operation.TargetMethod;
        if (method is null) return;
        var containing = method.ContainingType;
        if (containing is null) return;
        if (containing.TypeKind == TypeKind.Interface)
        {
            var reason = method.Name == "Send" && containing.Name.Contains("Sender", StringComparison.OrdinalIgnoreCase)
                ? "sender"
                : "interface";
            RecordUnresolved(reason, operation.Syntax, method.ToDisplayString() + " on " + containing.ToDisplayString());
            return;
        }

        var root = DeclaredRoot(method);
        var declaredContaining = root.ContainingType;
        var targetKey = ClassKey(declaredContaining ?? containing);
        if (targetKey is null || !_classes.ContainsKey(targetKey))
        {
            targetKey = ClassKey(containing);
            if (targetKey is null || !_classes.ContainsKey(targetKey))
            {
                RecordUnresolved("externalTarget", operation.Syntax, method.ToDisplayString() + " on " + containing.ToDisplayString());
                return;
            }
        }

        Record(caller, targetKey, root.Name, DispatchOf(root), "invoke", operation.Syntax);
    }

    public void RecordObjectCreation(IObjectCreationOperation operation, ProductionClass caller)
    {
        var ctor = operation.Constructor;
        if (ctor is null) return;
        var containing = ctor.ContainingType;
        if (containing is null) return;
        if (containing.TypeKind == TypeKind.Interface)
        {
            RecordUnresolved("interface", operation.Syntax, ctor.ToDisplayString());
            return;
        }

        var targetKey = ClassKey(containing);
        if (targetKey is null || !_classes.ContainsKey(targetKey))
        {
            RecordUnresolved("externalTarget", operation.Syntax, ctor.ToDisplayString());
            return;
        }

        Record(caller, targetKey, ".ctor", ctor.IsStatic ? "static" : "instance", "ctor", operation.Syntax);
    }

    public void RecordPropertyAccess(IPropertyReferenceOperation operation, ProductionClass caller, bool read)
    {
        var property = operation.Property;
        if (property is null) return;
        var containing = property.ContainingType;
        if (containing is null) return;
        if (containing.TypeKind == TypeKind.Interface)
        {
            RecordUnresolved("interface", operation.Syntax, property.ToDisplayString() + " on " + containing.ToDisplayString());
            return;
        }

        var targetKey = ClassKey(containing);
        if (targetKey is null || !_classes.ContainsKey(targetKey))
        {
            RecordUnresolved("externalTarget", operation.Syntax, property.ToDisplayString());
            return;
        }

        var accessor = read ? property.GetMethod : property.SetMethod;
        if (accessor is null) return;
        var root = DeclaredRoot(accessor);
        var declaredContaining = root.ContainingType;
        var resolvedKey = ClassKey(declaredContaining ?? containing);
        if (resolvedKey is null || !_classes.ContainsKey(resolvedKey)) resolvedKey = targetKey;
        Record(caller, resolvedKey, property.Name, DispatchOf(root), read ? "propget" : "propset", operation.Syntax);
    }

    public void RecordPropertyWrite(IPropertyReferenceOperation operation, ProductionClass caller, bool compound)
    {
        RecordPropertyAccess(operation, caller, read: false);
        if (compound) RecordPropertyAccess(operation, caller, read: true);
    }

    private string? ClassKey(INamedTypeSymbol type)
    {
        var orig = type.IsGenericType ? type.ConstructedFrom : type;
        var symbol = ProductionClassScanner.SymbolName(orig);
        var candidates = _classesBySymbol[symbol].OrderBy(k => k, StringComparer.Ordinal).ToList();
        return candidates.Count == 0 ? null : candidates[0];
    }

    private static IMethodSymbol DeclaredRoot(IMethodSymbol method)
    {
        var current = method;
        while (current.IsOverride && current.OverriddenMethod is not null) current = current.OverriddenMethod;
        return current;
    }

    private static string DispatchOf(IMethodSymbol method) =>
        method.IsStatic ? "static" : (method.IsVirtual || method.IsAbstract || method.IsOverride ? "virtual" : "instance");
}
