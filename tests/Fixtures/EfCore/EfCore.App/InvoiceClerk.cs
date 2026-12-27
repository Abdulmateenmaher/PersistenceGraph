using Microsoft.EntityFrameworkCore;
using PersistenceGraph.Fixtures.EfCore.Domain;

namespace PersistenceGraph.Fixtures.EfCore.App;

/// <summary>
/// Cross-context fixture class: writes Invoice through BillingDbContext while reading Order
/// through SalesDbContext.Set&lt;Order&gt;(). The same CLR Order type in two contexts must keep
/// two distinct entity identities.
/// </summary>
public sealed class InvoiceClerk
{
    private readonly SalesDbContext _sales;
    private readonly BillingDbContext _billing;

    public InvoiceClerk(SalesDbContext sales, BillingDbContext billing)
    {
        _sales = sales;
        _billing = billing;
    }

    /// <summary>Expected: one Category A write (Billing|Invoice); with BillingInvoiceWriter this makes two writers.</summary>
    public async Task BillAsync()
    {
        _billing.Add(new Invoice { Amount = 10m });
        await _billing.SaveChangesAsync();
    }

    /// <summary>
    /// Expected: two reads — (Billing|Invoice) via the Invoices DbSet and (Sales|Order) via
    /// DbContext.Set&lt;Order&gt;().CountAsync().
    /// </summary>
    public async Task<int> CountInvoicesAndOrdersAsync()
    {
        var invoices = await _billing.Invoices.CountAsync();
        var orders = await _sales.Set<Order>().CountAsync();
        return invoices + orders;
    }

    /// <summary>
    /// Expected: one Category U read (untraceableQuerySource) — the IQueryable&lt;Order&gt; arrives as a
    /// parameter, so no mapped source can be determined.
    /// </summary>
    public async Task<int> CountFromAsync(IQueryable<Order> query)
        => await query.CountAsync();
}
