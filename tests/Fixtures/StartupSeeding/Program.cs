namespace PersistenceGraph.Fixtures.StartupSeeding;

// Declared in a file named Program.cs: excluded (startupSeeding) even though
// the class name is not "Program". Its outgoing call must produce no site.
public class EntryPointFromProgram
{
    public static void Boot()
    {
        Helper.Ping();
    }
}

// Partial class spanning Program.cs and Spanning.Other.cs: excluded by the
// any-declaration rule (one declaration file is Program.cs).
public partial class Spanning
{
    public static void FromProgram()
    {
        Helper.Ping();
    }
}
