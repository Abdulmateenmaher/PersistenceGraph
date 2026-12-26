namespace PersistenceGraph.Fixtures.Features;

public interface IRepo
{
    int Count { get; }
}

public record struct RecordPoint(int X, int Y);

[System.CodeDom.Compiler.GeneratedCode("Fixture", "1.0")]
public class GeneratedHelper
{
    public static void Touch()
    {
    }
}

public class Startup
{
    public static void Boot()
    {
    }
}

public class Program
{
    public static void Seed()
    {
    }
}

public interface ISender
{
    void Send(string message);
}

public class Mailer
{
    private readonly ISender _sender;

    public Mailer(ISender sender)
    {
        _sender = sender;
    }

    public void Go()
    {
        _sender.Send("hello");
    }
}
