namespace PersistenceGraph.Fixtures.Calls;

public interface IFoo
{
    void Compute();
}

public static class B
{
    public static void Gamma(IFoo foo)
    {
        foo.Compute();
        A.Delta();
    }

    public static void One()
    {
    }

    public static void Two()
    {
    }
}
