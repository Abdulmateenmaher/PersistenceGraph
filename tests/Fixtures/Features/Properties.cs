namespace PersistenceGraph.Fixtures.Features;

public class Meter
{
    public int Value { get; set; }

    public int Doubled => Value * 2;
}

public class Registry
{
    public void Use(Meter meter)
    {
        meter.Value = 3;
        meter.Value += 4;
        var read = meter.Value;
        var doubled = meter.Doubled;
    }
}
