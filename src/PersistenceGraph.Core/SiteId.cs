using System.Text.RegularExpressions;

namespace PersistenceGraph.Core;

/// <summary>Stable site identifier of the form site-0001, ordered deterministically.</summary>
public sealed record SiteId
{
    private static readonly Regex Pattern = new("^site-[0-9]{4,}$", RegexOptions.Compiled);

    public SiteId(string value)
    {
        if (!Pattern.IsMatch(value)) throw new ArgumentException($"SiteId '{value}' must match site-0001.", nameof(value));
        Value = value;
    }

    public string Value { get; }

    public override string ToString() => Value;

    public static SiteId Parse(string value) => new(value);
}
