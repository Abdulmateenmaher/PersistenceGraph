namespace PersistenceGraph.Fixtures.Features;

public class Solo
{
    public void A()
    {
        B();
    }

    public void B()
    {
    }
}

public class Outside
{
    public void Log()
    {
        System.Console.WriteLine("note");
    }
}
