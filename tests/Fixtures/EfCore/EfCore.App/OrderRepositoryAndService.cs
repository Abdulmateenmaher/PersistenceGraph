using PersistenceGraph.Fixtures.EfCore.Domain;

namespace PersistenceGraph.Fixtures.EfCore.App;

/// <summary>
/// Repository holding the actual EF Core read. Expected: one supported Read (Sales|Order),
/// attributed to OrderRepository (expression-bodied member over a DbSet property).
/// </summary>
public sealed class OrderRepository
{
    private readonly SalesDbContext _sales;

    public OrderRepository(SalesDbContext sales) => _sales = sales;

    public List<Order> All() => _sales.Orders.ToList();
}

/// <summary>
/// Wrapper delegating to the repository. Expected: NO persistence operations of its own —
/// the underlying repository operation is counted once, at the repository.
/// </summary>
public sealed class OrderService
{
    private readonly OrderRepository _repository;

    public OrderService(OrderRepository repository) => _repository = repository;

    public List<Order> GetOrders() => _repository.All();
}
