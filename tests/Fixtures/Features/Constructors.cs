namespace PersistenceGraph.Fixtures.Features;

public class Widget
{
    public Widget()
    {
    }

    public Widget(int size)
    {
        Size = size;
    }

    public int Size { get; set; }
}

public class Factory
{
    public Widget Make()
    {
        return new Widget();
    }

    public Widget MakeBig()
    {
        return new Widget(7);
    }
}
