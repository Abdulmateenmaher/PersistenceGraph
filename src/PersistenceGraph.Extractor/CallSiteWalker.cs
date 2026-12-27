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

            WalkInitializer(cls, member, compilation);
        }
    }

    /// <summary>
    /// Walks field and auto-property initializer expressions, which run as part of construction.
    /// Previously these sites were missed entirely.
    /// </summary>
    private void WalkInitializer(ProductionClass cls, ISymbol member, Compilation compilation)
    {
        foreach (var reference in member.DeclaringSyntaxReferences)
        {
            var syntax = reference.GetSyntax();
            ExpressionSyntax? expression = syntax switch
            {
                VariableDeclaratorSyntax declarator => declarator.Initializer?.Value,
                PropertyDeclarationSyntax propertyDeclaration => propertyDeclaration.Initializer?.Value,
                _ => null,
            };
            if (expression is null) continue;
            var model = compilation.GetSemanticModel(expression.SyntaxTree);
            var root = model.GetOperation(expression);
            if (root is null) continue;
            var visitor = new SiteVisitor(this, cls);
            visitor.Visit(root);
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
                root = methodDecl.Body is not null
                    ? model.GetOperation(methodDecl.Body)
                    : methodDecl.ExpressionBody is not null
                        ? model.GetOperation(methodDecl.ExpressionBody.Expression)
                        : model.GetOperation(methodDecl);
            }
            else if (syntax is AccessorDeclarationSyntax accessor && accessor.ExpressionBody is not null)
            {
                root = model.GetOperation(accessor.ExpressionBody.Expression);
            }
            else
            {
                root = model.GetOperation(syntax);
            }

            if (root is not null)
            {
                var visitor = new SiteVisitor(this, cls);
                visitor.Visit(root);
            }

            // Constructor initializer (: this(...) / : base(...)) invocations live outside the body.
            if (syntax is ConstructorDeclarationSyntax constructor && constructor.Initializer is not null)
            {
                var initializerRoot = model.GetOperation(constructor.Initializer);
                if (initializerRoot is not null)
                {
                    var initializerVisitor = new SiteVisitor(this, cls);
                    initializerVisitor.Visit(initializerRoot);
                }
            }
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

        // Use the compile-time target resolved by Roslyn. Preserve the distinction
        // between calls resolved to a base method and calls resolved to an overridden method.
        var root = method;
        var resolved = ResolveClass(containing);
        if (resolved is null)
        {
            RecordUnresolved("externalTarget", operation.Syntax, method.ToDisplayString() + " on " + containing.ToDisplayString());
            return;
        }

        Record(caller, resolved.ClassId, root.Name, DispatchOf(root), "invoke", operation.Syntax);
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

        var resolved = ResolveClass(containing);
        if (resolved is null)
        {
            RecordUnresolved("externalTarget", operation.Syntax, ctor.ToDisplayString());
            return;
        }

        Record(caller, resolved.ClassId, ".ctor", ctor.IsStatic ? "static" : "instance", "ctor", operation.Syntax);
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

        var targetKey = ResolveClass(containing)?.ClassId;
        if (targetKey is null)
        {
            RecordUnresolved("externalTarget", operation.Syntax, property.ToDisplayString());
            return;
        }

        // Apply the same compile-time-target resolution to property accessors.
        var accessor = read ? property.GetMethod : property.SetMethod;
        if (accessor is null) return;
        var root = accessor;
        Record(caller, targetKey, property.Name, DispatchOf(root), read ? "propget" : "propset", operation.Syntax);
    }

    public void RecordPropertyWrite(IPropertyReferenceOperation operation, ProductionClass caller, bool compound)
    {
        RecordPropertyAccess(operation, caller, read: false);
        if (compound) RecordPropertyAccess(operation, caller, read: true);
    }

    /// <summary>
    /// Resolves a type symbol to a production class using Roslyn symbol equality
    /// (assembly identity + symbol identity), not just a qualified name string.
    /// Symbols from different compilations (a source symbol in the owning project versus a
    /// metadata symbol in a referencing project) never compare equal, so when no exact symbol
    /// match exists we fall back to a unique match by fully qualified name + assembly name.
    /// Returns null when the type is external or cannot be uniquely resolved (ambiguous
    /// matches are unresolved, never guessed).
    /// </summary>
    private ProductionClass? ResolveClass(INamedTypeSymbol type)
    {
        // For generic types, use the generic type definition for class identity.
        var orig = type.IsGenericType ? type.ConstructedFrom : type;

        ProductionClass? match = null;
        foreach (var cls in _classes.Values)
        {
            var clsOrig = cls.Symbol.IsGenericType ? cls.Symbol.ConstructedFrom : cls.Symbol;
            if (SymbolEqualityComparer.Default.Equals(clsOrig, orig))
            {
                if (match is not null)
                {
                    // Same symbol resolved to two different classes: ambiguous.
                    return null;
                }
                match = cls;
            }
        }

        if (match is not null) return match;

        // Cross-compilation fallback: unique fully-qualified name + assembly match.
        var targetName = ProductionClassScanner.SymbolName(orig);
        var targetAssembly = orig.ContainingAssembly?.Name ?? "";
        foreach (var cls in _classes.Values)
        {
            var clsOrig = cls.Symbol.IsGenericType ? cls.Symbol.ConstructedFrom : cls.Symbol;
            if (string.Equals(ProductionClassScanner.SymbolName(clsOrig), targetName, StringComparison.Ordinal)
                && string.Equals(clsOrig.ContainingAssembly?.Name ?? "", targetAssembly, StringComparison.Ordinal))
            {
                if (match is not null)
                {
                    // Ambiguous name+assembly match across projects: unresolved.
                    return null;
                }
                match = cls;
            }
        }

        return match;
    }

    private static string DispatchOf(IMethodSymbol method) =>
        method.IsStatic ? "static" : (method.IsVirtual || method.IsAbstract || method.IsOverride ? "virtual" : "instance");
}
