using Microsoft.EntityFrameworkCore;

namespace SharedSave;

public sealed class Account
{
    public int Id { get; set; }
    public int Balance { get; set; }
}

public sealed class Accounts : DbContext
{
    public DbSet<Account> Rows { get; set; } = null!;
}

public sealed class Transfer
{
    public void Apply(Accounts context)
    {
        var debit = context.Rows.Find(1);
        var credit = context.Rows.Find(2);
        if (debit is null || credit is null) return;
        var alias = debit;
        debit.Balance -= 10;
        alias.Balance -= 1;
        credit.Balance += 10;
        context.SaveChanges();
    }
}
