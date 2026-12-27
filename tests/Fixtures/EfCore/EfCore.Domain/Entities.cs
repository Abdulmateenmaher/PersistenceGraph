namespace PersistenceGraph.Fixtures.EfCore.Domain;

/// <summary>Mapped in both SalesDbContext and BillingDbContext: same CLR type, different persistence identities.</summary>
public class Order
{
    public int Id { get; set; }

    public int CustomerId { get; set; }

    public decimal Total { get; set; }

    public string Status { get; set; } = "";

    public Customer? Customer { get; set; }
}

public class Customer
{
    public int Id { get; set; }

    public string Name { get; set; } = "";
}

/// <summary>Registered in SalesDbContext through DbContext.Set&lt;Product&gt;() (see SalesDbContext.ProductSet).</summary>
public class Product
{
    public int Id { get; set; }

    public string Name { get; set; } = "";

    public decimal Price { get; set; }
}

/// <summary>
/// Registered in SalesDbContext only through a fluent ModelBuilder.Entity&lt;Invoice&gt;() call, and in
/// BillingDbContext through a DbSet property. The two registries must stay distinct identities.
/// </summary>
public class Invoice
{
    public int Id { get; set; }

    public int OrderId { get; set; }

    public decimal Amount { get; set; }
}

/// <summary>Mapped through the AuditEntries DbSet declared on the abstract AuditedDbContext base.</summary>
public class AuditEntry
{
    public int Id { get; set; }

    public string Message { get; set; } = "";
}
