namespace PersistenceGraph.Fixtures.StartupSeeding;

// Second declaration of the partial class Spanning (see Program.cs). Excluded
// together with the Program.cs declaration; this call must produce no site.
public partial class Spanning
{
    public static void FromOther()
    {
        Helper.Ping();
    }
}
