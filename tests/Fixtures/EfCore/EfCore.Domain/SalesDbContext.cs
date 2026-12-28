using Microsoft.EntityFrameworkCore;

namespace PersistenceGraph.Fixtures.EfCore.Domain;

/// <summary>Abstract base context: demonstrates inherited DbSet discovery.</summary>
public abstract class AuditedDbContext : DbContext
{
    public DbSet<AuditEntry> AuditEntries { get; set; } = null!;
}

/// <summary>
/// Sales context: DbSet properties for Order/Customer, a Set&lt;Product&gt;()-backed DbSet property,
/// a fluent-only registration for Invoice, and an inherited AuditEntries set.
/// </summary>
public class SalesDbContext : AuditedDbContext
{
    public DbSet<Order> Orders { get; set; } = null!;

    public DbSet<Customer> Customers { get; set; } = null!;

    public DbSet<Product> ProductSet => Set<Product>();

    /// <summary>Read issued from inside the context itself (this.Orders receiver).</summary>
    public int CountOrders() => Orders.Count();

    protected override void OnModelCreating(ModelBuilder modelBuilder)
    {
        modelBuilder.Entity<Invoice>();
        // Stage 4 regression fixture: ScratchNote is not a mapped property of Sales|Customer,
        // so assigning it on a tracked instance must not support a Category B write.
        modelBuilder.Entity<Customer>().Ignore(c => c.ScratchNote);
        base.OnModelCreating(modelBuilder);
    }
}
