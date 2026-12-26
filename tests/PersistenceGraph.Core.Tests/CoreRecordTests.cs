using PersistenceGraph.Core;
using Xunit;

namespace PersistenceGraph.Core.Tests;

public class ClassIdTests
{
    [Fact]
    public void ValidClassIdRoundTrips()
    {
        var id = new ClassId("Calls", "PersistenceGraph.Fixtures.Calls.A");
        Assert.Equal("Calls|PersistenceGraph.Fixtures.Calls.A", id.Key);
        Assert.Equal(id, ClassId.Parse(id.Key));
    }

    [Fact]
    public void EmptyProjectThrows() => Assert.Throws<ArgumentException>(() => new ClassId("", "X"));

    [Fact]
    public void InvalidProjectCharactersThrow() => Assert.Throws<ArgumentException>(() => new ClassId("Call s", "X"));

    [Fact]
    public void EmptySymbolThrows() => Assert.Throws<ArgumentException>(() => new ClassId("Calls", " "));

    [Fact]
    public void ParseMalformedThrows() => Assert.Throws<ArgumentException>(() => ClassId.Parse("nopipe"));
}

public class SiteIdTests
{
    [Fact]
    public void ValidSiteIdParses() => Assert.Equal("site-0001", new SiteId("site-0001").Value);

    [Fact]
    public void InvalidSiteIdThrows() => Assert.Throws<ArgumentException>(() => new SiteId("site1"));
}

public class SourceLocationTests
{
    [Fact]
    public void ValidLocationConstructs() => new SourceLocation("a/b.cs", 1, 1, 2, 5);

    [Fact]
    public void EmptyFileThrows() => Assert.Throws<ArgumentException>(() => new SourceLocation(" ", 1, 1, 1, 1));

    [Fact]
    public void ZeroLineThrows() => Assert.Throws<ArgumentException>(() => new SourceLocation("a.cs", 0, 1, 1, 1));

    [Fact]
    public void EndBeforeStartThrows() => Assert.Throws<ArgumentException>(() => new SourceLocation("a.cs", 3, 1, 2, 1));

    [Fact]
    public void BackslashesNormalized() => Assert.Equal("a/b.cs", new SourceLocation(@"a\b.cs", 1, 1, 1, 1).File);
}
