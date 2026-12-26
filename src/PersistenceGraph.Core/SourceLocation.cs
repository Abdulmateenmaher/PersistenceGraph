namespace PersistenceGraph.Core;

/// <summary>A validated source location: relative file path plus 1-based line and column span.</summary>
public sealed record SourceLocation
{
    public SourceLocation(string file, int startLine, int startColumn, int endLine, int endColumn)
    {
        if (string.IsNullOrWhiteSpace(file)) throw new ArgumentException("File must be non-empty.", nameof(file));
        if (startLine < 1) throw new ArgumentException("startLine must be >= 1.", nameof(startLine));
        if (startColumn < 1) throw new ArgumentException("startColumn must be >= 1.", nameof(startColumn));
        if (endLine < startLine) throw new ArgumentException("endLine must be >= startLine.", nameof(endLine));
        if (endLine == startLine && endColumn < startColumn) throw new ArgumentException("endColumn must be >= startColumn on the same line.", nameof(endColumn));
        File = file.Replace('\\', '/');
        StartLine = startLine;
        StartColumn = startColumn;
        EndLine = endLine;
        EndColumn = endColumn;
    }

    public string File { get; }

    public int StartLine { get; }

    public int StartColumn { get; }

    public int EndLine { get; }

    public int EndColumn { get; }

    public int Line => StartLine;

    public override string ToString() => $"{File}:{StartLine}";
}
