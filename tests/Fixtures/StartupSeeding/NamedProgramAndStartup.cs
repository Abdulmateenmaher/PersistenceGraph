namespace PersistenceGraph.Fixtures.StartupSeeding;

// Classes merely NAMED Program/Startup but declared in this (other) file are
// NOT excluded: the startupSeeding rule matches declaration file names, never
// type names. Both classes below are production classes with one call site each.
public class Program
{
    public static void Seed()
    {
        Helper.Ping();
    }
}

public class Startup
{
    public static void Boot()
    {
        Helper.Ping();
    }
}
