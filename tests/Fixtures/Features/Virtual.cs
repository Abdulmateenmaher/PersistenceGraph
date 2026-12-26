namespace PersistenceGraph.Fixtures.Features;

public class VirtBase
{
    public virtual void M()
    {
    }
}

public class VirtDerived : VirtBase
{
    public override void M()
    {
    }
}

public class InvokerDerived
{
    public void Run(VirtDerived derived)
    {
        derived.M();
    }
}

public class Invoker
{
    public void Run(VirtBase target)
    {
        target.M();
    }
}

