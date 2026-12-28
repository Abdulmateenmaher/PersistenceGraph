using Microsoft.EntityFrameworkCore;
using PersistenceGraph.Fixtures.EfCore.Domain;

namespace PersistenceGraph.Fixtures.EfCore.App;

/// <summary>
/// Write-focused fixture class. Each method isolates one Stage 2 rule; the comments state the
/// expected classification that the automated tests assert independently.
/// </summary>
public sealed class OrderWriter
{
    private readonly SalesDbContext _sales;
    private readonly BillingDbContext _billing;

    public OrderWriter(SalesDbContext sales, BillingDbContext billing)
    {
        _sales = sales;
        _billing = billing;
    }

    /// <summary>
    /// Expected: two Category A operation sites (DbContext.Add and DbSet.Add) for (Sales|Order),
    /// deduplicated into ONE writer relationship.
    /// </summary>
    public async Task AddTwoOrdersAsync()
    {
        _sales.Add(new Order { Total = 1m, Status = "new" });
        await _sales.SaveChangesAsync();
        _sales.Orders.Add(new Order { Total = 2m, Status = "new" });
    }

    /// <summary>
    /// Expected: one Category B tracked-modification episode (two modification sites preserved as
    /// evidence) plus the Find read. Writer under Rule T only. The ScratchNote (fluent-ignored in
    /// Sales) and TransientLabel ([NotMapped]) assignments are not mapped-property modifications:
    /// they must appear neither in the episode's ModifiedProperties nor in its location count
    /// (Stage 4 regression fixture; total operation counts are unchanged).
    /// </summary>
    public void RenameCustomerTracked(int id, string name)
    {
        var customer = _sales.Customers.Find(id);
        if (customer is null) return;
        customer.Name = name;
        customer.ScratchNote = name;
        customer.TransientLabel = name;
        customer.Name = name.Trim();
        _sales.SaveChanges();
    }

    /// <summary>
    /// Expected: supported FirstAsync read, NO Category B write (AsNoTracking source), and one
    /// Category U tracked-modification record with reason noTrackingSource.
    /// </summary>
    public async Task RenameOrderNoTrackingAsync(int id, string status)
    {
        var order = await _sales.Orders.AsNoTracking().FirstAsync(o => o.Id == id);
        order.Status = status;
        await _sales.SaveChangesAsync();
    }

    /// <summary>Expected: Find read only; a modification without any save is not a write.</summary>
    public void ModifyWithoutSave(int id, string status)
    {
        var order = _sales.Orders.Find(id);
        if (order is null) return;
        order.Status = status;
    }

    /// <summary>
    /// Expected: Find read and one Category U record (noFeasibleSave); the save precedes the
    /// modification, so no Category B write is confirmed.
    /// </summary>
    public void SaveBeforeModify(int id, string status)
    {
        var order = _sales.Orders.Find(id);
        if (order is null) return;
        _sales.SaveChanges();
        order.Status = status;
    }

    /// <summary>
    /// Expected: Find read and one Category U record (noFeasibleSave); the save runs on a different
    /// context instance (_billing) than the retrieval (_sales), so nothing is attributed to Billing.
    /// </summary>
    public void ModifyDifferentContextInstance(int id, string status)
    {
        var order = _sales.Orders.Find(id);
        if (order is null) return;
        order.Status = status;
        _billing.SaveChanges();
    }

    /// <summary>Expected: one Category A bulk update (ExecuteUpdateAsync, Sales|Order).</summary>
    public async Task BulkUpdateAsync()
        => await _sales.Orders.Where(o => o.Total > 100m)
            .ExecuteUpdateAsync(s => s.SetProperty(o => o.Status, "big"));

    /// <summary>Expected: one Category A bulk delete (ExecuteDeleteAsync, Sales|Order).</summary>
    public async Task BulkDeleteAsync()
        => await _sales.Orders.Where(o => o.Total < 0m).ExecuteDeleteAsync();

    /// <summary>Expected: one Category A write (EntityState.Modified, Sales|Order).</summary>
    public void MarkOrderModified(Order order) => _sales.Entry(order).State = EntityState.Modified;

    /// <summary>Expected: one Unsupported operation (ExecuteSqlRaw); never a confirmed write.</summary>
    public void RawSqlUpdate() => _sales.Database.ExecuteSqlRaw("UPDATE Orders SET Status = 'raw'");

    /// <summary>Expected: no persistence operations at all (List&lt;T&gt; is not an EF Core source).</summary>
    public void ListAddNegative()
    {
        var list = new List<Order>();
        list.Add(new Order());
        _ = list.First();
    }

    /// <summary>Expected: no persistence operations (a save alone is not an entity write).</summary>
    public void SaveOnly() => _sales.SaveChanges();

    /// <summary>Expected: no persistence operations (Attach alone is not a write).</summary>
    public void AttachOnly(Order order) => _sales.Attach(order);
}
