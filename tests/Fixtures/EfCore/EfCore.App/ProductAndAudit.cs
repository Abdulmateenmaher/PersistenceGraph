using Microsoft.EntityFrameworkCore;
using PersistenceGraph.Fixtures.EfCore.Domain;

namespace PersistenceGraph.Fixtures.EfCore.App;

/// <summary>
/// Reads Product through DbContext.Set&lt;Product&gt;(). Expected: one supported Read (Sales|Product);
/// Product is registered in SalesDbContext through the Set&lt;Product&gt;()-backed ProductSet property.
/// </summary>
public sealed class ProductReader
{
    private readonly SalesDbContext _sales;

    public ProductReader(SalesDbContext sales) => _sales = sales;

    public List<Product> All() => _sales.Set<Product>().ToList();
}

/// <summary>
/// Writes through the AuditEntries DbSet inherited from the abstract AuditedDbContext base.
/// Expected: one Category A write (Sales|AuditEntry) — inheritance must resolve to SalesDbContext.
/// </summary>
public sealed class AuditWriter
{
    private readonly SalesDbContext _sales;

    public AuditWriter(SalesDbContext sales) => _sales = sales;

    public void Log(string message) => _sales.AuditEntries.Add(new AuditEntry { Message = message });
}

/// <summary>
/// Second writer of (Billing|Invoice); together with InvoiceClerk this entity has two distinct
/// writer classes. Expected: one Category A write (Billing|Invoice) via the Invoices DbSet.
/// </summary>
public sealed class BillingInvoiceWriter
{
    private readonly BillingDbContext _billing;

    public BillingInvoiceWriter(BillingDbContext billing) => _billing = billing;

    public void CreateInvoice(decimal amount) => _billing.Invoices.Add(new Invoice { Amount = amount });
}
