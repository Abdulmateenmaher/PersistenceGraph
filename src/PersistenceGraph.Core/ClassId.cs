using System.Text.RegularExpressions;

namespace PersistenceGraph.Core;

/// <summary>Stable identifier for a production class: project name plus fully qualified symbol.</summary>
public sealed record ClassId
{
    private static readonly Regex ProjectPattern = new("^[A-Za-z0-9_.\\-]+$", RegexOptions.Compiled);

    public ClassId(string project, string symbol)
    {
        if (string.IsNullOrWhiteSpace(project)) throw new ArgumentException("Project must be non-empty.", nameof(project));
        if (!ProjectPattern.IsMatch(project)) throw new ArgumentException($"Project '{project}' contains invalid characters.", nameof(project));
        if (string.IsNullOrWhiteSpace(symbol)) throw new ArgumentException("Symbol must be non-empty.", nameof(symbol));
        Project = project;
        Symbol = symbol;
        Key = project + "|" + symbol;
    }

    public string Project { get; }

    public string Symbol { get; }

    public string Key { get; }

    public override string ToString() => Key;

    public static ClassId Parse(string key)
    {
        var parts = key.Split('|', 2);
        if (parts.Length != 2) throw new ArgumentException($"ClassId '{key}' must be 'project|symbol'.", nameof(key));
        return new ClassId(parts[0], parts[1]);
    }
}
