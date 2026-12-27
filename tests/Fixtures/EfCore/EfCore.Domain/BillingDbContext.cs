using Microsoft.EntityFrameworkCore;

namespace PersistenceGraph.Fixtures.EfCore.Domain;

/// <summary>
/// Billing context: maps Invoice through a DbSet (also fluent-registered in Sales) and Order
/// (also mapped in Sales), so identical CLR types carry distinct context-scoped identities.
/// </summary>
public class BillingDbContext : DbContext
{
    public DbSet<Invoice> Invoices { get; set; } = null!;

    public DbSet<Order> Orders { get; set; } = null!;
}
