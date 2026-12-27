using Microsoft.EntityFrameworkCore;
using PersistenceGraph.Fixtures.EfCore.Domain;

namespace PersistenceGraph.Fixtures.EfCore.App;

/// <summary>
/// One method per supported Table C6 operation family, all against SalesDbContext and all
/// attributed to (Sales|Order). The automated tests assert exactly one operation per method:
/// 20 supported reads and 18 Category A writes (including 3 EntityState assignments and 4 bulk ops).
/// </summary>
public sealed class OperationFamilyProbe
{
    private readonly SalesDbContext _sales;

    public OperationFamilyProbe(SalesDbContext sales) => _sales = sales;

    // ---- Read families -----------------------------------------------------------

    public Order? FindById(int id) => _sales.Orders.Find(id);

    public async Task<Order?> FindByIdAsync(int id) => await _sales.Orders.FindAsync(id);

    public List<Order> ToListAll() => _sales.Orders.ToList();

    public async Task<List<Order>> ToListAllAsync() => await _sales.Orders.ToListAsync();

    public Order[] ToArrayAll() => _sales.Orders.ToArray();

    public async Task<Order[]> ToArrayAllAsync() => await _sales.Orders.ToArrayAsync();

    public HashSet<Order> ToHashSetAll() => _sales.Orders.ToHashSet();

    public async Task<HashSet<Order>> ToHashSetAllAsync() => await _sales.Orders.ToHashSetAsync();

    public Order FirstOrder() => _sales.Orders.First();

    public async Task<Order> FirstOrderAsync() => await _sales.Orders.FirstAsync();

    public Order? FirstOrDefaultOrder() => _sales.Orders.FirstOrDefault();

    public async Task<Order?> FirstOrDefaultOrderAsync() => await _sales.Orders.FirstOrDefaultAsync();

    public Order SingleOrder() => _sales.Orders.Single();

    public async Task<Order> SingleOrderAsync() => await _sales.Orders.SingleAsync();

    public Order? SingleOrDefaultOrder() => _sales.Orders.SingleOrDefault();

    public async Task<Order?> SingleOrDefaultOrderAsync() => await _sales.Orders.SingleOrDefaultAsync();

    public bool AnyOrder() => _sales.Orders.Any();

    public async Task<bool> AnyOrderAsync() => await _sales.Orders.AnyAsync();

    public int CountOrders() => _sales.Orders.Count();

    public async Task<int> CountOrdersAsync() => await _sales.Orders.CountAsync();

    // ---- Category A families (DbContext and DbSet receivers) ----------------------

    public void AddOrder(Order order) => _sales.Add(order);

    public async Task AddOrderAsync(Order order) => await _sales.AddAsync(order);

    public void AddOrders(List<Order> orders) => _sales.Orders.AddRange(orders);

    public async Task AddOrdersAsync(List<Order> orders) => await _sales.AddRangeAsync(orders);

    public void UpdateOrder(Order order) => _sales.Update(order);

    public void UpdateOrders(List<Order> orders) => _sales.Orders.UpdateRange(orders);

    public void RemoveOrder(Order order) => _sales.Remove(order);

    public void RemoveOrders(List<Order> orders) => _sales.Orders.RemoveRange(orders);

    public void AddViaDbSet(Order order) => _sales.Orders.Add(order);

    public async Task AddViaDbSetAsync(Order order) => await _sales.Orders.AddAsync(order);

    public void RemoveViaDbSet(Order order) => _sales.Orders.Remove(order);

    // ---- Bulk writes --------------------------------------------------------------

    public int ExecuteUpdateOrders()
        => _sales.Orders.ExecuteUpdate(s => s.SetProperty(o => o.Status, "x"));

    public async Task<int> ExecuteUpdateOrdersAsync()
        => await _sales.Orders.ExecuteUpdateAsync(s => s.SetProperty(o => o.Status, "x"));

    public int ExecuteDeleteOrders() => _sales.Orders.ExecuteDelete();

    public async Task<int> ExecuteDeleteOrdersAsync() => await _sales.Orders.ExecuteDeleteAsync();

    // ---- EntityState writes ---------------------------------------------------------

    public void StateAdded(Order order) => _sales.Entry(order).State = EntityState.Added;

    public void StateModified(Order order) => _sales.Entry(order).State = EntityState.Modified;

    public void StateDeleted(Order order) => _sales.Entry(order).State = EntityState.Deleted;
}
