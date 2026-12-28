namespace PersistenceGraph.Fixtures.StartupSeeding;

// Declared in a file named Startup.cs: excluded (startupSeeding). Its
// outgoing call must produce no site.
public class EntryPointFromStartup
{
    public static void Configure()
    {
        Helper.Ping();
    }
}
