using Microsoft.EntityFrameworkCore;
using PersistenceGraph.Fixtures.EfCore.Domain;

namespace PersistenceGraph.Fixtures.EfCore.App;

/// <summary>Read-only access to SalesDbContext data. Expected: only supported Read operations.</summary>
public sealed class OrderReader
{
    private readonly SalesDbContext _sales;

    public OrderReader(SalesDbContext sales) => _sales = sales;

    /// <summary>AsNoTracking query with a filter, materialized asynchronously (Read, Sales|Order).</summary>
    public async Task<List<Order>> ListOrdersAsync()
        => await _sales.Orders.AsNoTracking().Where(o => o.Total > 10m).ToListAsync();

    /// <summary>DbSet.Find (Read, Sales|Order).</summary>
    public Order? FindOrder(int id) => _sales.Orders.Find(id);

    /// <summary>EF Core async Count over a DbSet property (Read, Sales|Customer).</summary>
    public async Task<int> CountCustomersAsync() => await _sales.Customers.CountAsync();

    /// <summary>Terminal operation over a local query variable (Read, Sales|Order).</summary>
    public List<Order> ListFiltered()
    {
        var query = _sales.Orders.Where(o => o.Total > 5m);
        return query.ToList();
    }

    /// <summary>
    /// Joined query: the single materialization emits two reads at the terminal span,
    /// (Sales|Order) and (Sales|Customer).
    /// </summary>
    public int CountJoined()
    {
        var joined = (from order in _sales.Orders
                      join customer in _sales.Customers on order.CustomerId equals customer.Id
                      select new { order, customer }).ToList();
        return joined.Count;
    }
}
