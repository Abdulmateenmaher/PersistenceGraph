using System.Text.Json;
using PersistenceGraph.Core;
using PersistenceGraph.Extractor;
using Xunit;

namespace PersistenceGraph.Extractor.Tests;

/// <summary>
/// Stage 2 acceptance tests over the synthetic EF Core fixture (tests/Fixtures/EfCore).
/// Expected values below are derived by hand from the fixture sources, not from the extractor.
/// </summary>
public class EfCoreFixtureTests
{
    private static string RepoRoot()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null)
        {
            if (File.Exists(Path.Combine(dir.FullName, "PersistenceGraph.sln"))) return dir.FullName;
            dir = dir.Parent!;
        }

        throw new InvalidOperationException("Repository root not found.");
    }

    private static string EfCoreProject => Path.Combine(RepoRoot(), "tests", "Fixtures", "EfCore", "EfCore.App", "EfCore.App.csproj");

    private static string CallsProject => Path.Combine(RepoRoot(), "tests", "Fixtures", "Calls", "Calls.csproj");

    private static async Task<(ExtractionResult Result, string OutDir)> Extract(string project, string caseName)
    {
        WorkspaceLoader.EnsureLocator();
        var service = new ExtractionService();
        var outDir = Path.Combine(Path.GetTempPath(), "pg-tests-" + Guid.NewGuid().ToString("N"));
        var result = await service.ExtractAsync(new ExtractionOptions
        {
            ProjectOrSolution = project,
            Case = caseName,
            OutDirectory = outDir,
        });
        return (result, outDir);
    }

    private static string ClassName(string classId) => classId.Split('.').Last();

    private static List<PersistenceOperation> OpsOf(ExtractionResult result, string classShort) =>
        result.PersistenceOperations.Where(o => ClassName(o.ClassId) == classShort).ToList();

    private static bool IsEntity(PersistenceOperation op, string contextShort, string entityShort) =>
        op.ContextId.Contains(contextShort, StringComparison.Ordinal)
        && op.EntityId.EndsWith("." + entityShort, StringComparison.Ordinal);

    private static List<PersistenceOperation> Ops(ExtractionResult result, string classShort,
        OperationCategory category, string contextShort, string entityShort) =>
        OpsOf(result, classShort).Where(o => o.Category == category && IsEntity(o, contextShort, entityShort)).ToList();

    private static async Task<ExtractionResult> ExtractEfCore() => (await Extract(EfCoreProject, "efcore")).Result;

    [Fact]
    public async Task SharedSavePreservesSeparateLocalsAndGroupsAliasChanges()
    {
        var project = Path.Combine(RepoRoot(), "tests", "Fixtures", "SharedSave", "SharedSave.csproj");
        var first = (await Extract(project, "shared-save")).Result;
        var second = (await Extract(project, "shared-save")).Result;
        Assert.Equal(0, first.CompileErrors);
        var writes = first.PersistenceOperations.Where(o => o.Category == OperationCategory.WriteB).ToList();
        Assert.Equal(2, writes.Count);
        Assert.Single(writes.Select(o => (o.Span, o.ClassId, o.EntityId, o.ContextId)).Distinct());
        Assert.Equal(2, writes.Select(o => o.EpisodeId).Distinct().Count());
        Assert.All(writes, op => Assert.Matches("^[a-f0-9]{64}$", op.EpisodeId!));
        var evidence = writes.Select(op => first.TrackingEvidence.Single(e => e.Key == op.TrackingEvidenceKey))
            .ToDictionary(e => e.LocalInstance);
        Assert.Equal(2, evidence["debit"].ModificationLocations.Count);
        Assert.Single(evidence["credit"].ModificationLocations);
        Assert.Equal(writes.Select(o => o.EpisodeId),
            second.PersistenceOperations.Where(o => o.Category == OperationCategory.WriteB).Select(o => o.EpisodeId));
    }

    // ---- discovery -----------------------------------------------------------------

    [Fact]
    public async Task ContextsAndEntitiesDiscovered()
    {
        var result = await ExtractEfCore();
        Assert.Equal(0, result.Manifest.Counts["compileErrors"]);
        Assert.Equal(3, result.DiscoveredContexts.Count);

        var sales = result.DiscoveredContexts.Single(c => c.ContextId.Key.Contains("SalesDbContext"));
        var billing = result.DiscoveredContexts.Single(c => c.ContextId.Key.Contains("BillingDbContext"));
        var audited = result.DiscoveredContexts.Single(c => c.ContextId.Key.Contains("AuditedDbContext"));
        Assert.True(audited.IsAbstract);
        Assert.False(sales.IsAbstract);

        Assert.Equal(5, sales.Entities.Count);
        Assert.Equal(2, billing.Entities.Count);
        Assert.Single(audited.Entities);
        Assert.Equal(8, result.DiscoveredContexts.Sum(c => c.Entities.Count));

        // Inherited DbSet (declared on the abstract base) resolves into the derived context.
        Assert.Contains(sales.Entities, e => e.EntityId.EntityType.EndsWith(".AuditEntry"));
        // Fluent registration, not a DbSet property.
        Assert.Contains(sales.Entities, e => e.EntityId.EntityType.EndsWith(".Invoice") && e.DiscoveryMethod == "FluentApi");
        // Set<Product>()-backed property registered under Sales.
        Assert.Contains(sales.Entities, e => e.EntityId.EntityType.EndsWith(".Product"));
        Assert.Contains(billing.Entities, e => e.EntityId.EntityType.EndsWith(".Invoice"));
        Assert.Contains(billing.Entities, e => e.EntityId.EntityType.EndsWith(".Order"));
    }

    [Fact]
    public async Task MultipleContextsKeepSameEntityDistinct()
    {
        var result = await ExtractEfCore();
        var salesOrder = Ops(result, "InvoiceClerk", OperationCategory.Read, "SalesDbContext", "Order");
        Assert.Single(salesOrder);
        var billingOrderIds = result.PersistenceOperations
            .Where(o => o.ContextId.Contains("BillingDbContext") && o.EntityId.EndsWith(".Order"))
            .Select(o => o.EntityId).Distinct().ToList();
        var clerkInvoiceReads = Ops(result, "InvoiceClerk", OperationCategory.Read, "BillingDbContext", "Invoice");
        Assert.Single(clerkInvoiceReads);
        // Sales|Order (read by the clerk) is a different identity from Billing|Order.
        Assert.DoesNotContain(billingOrderIds, id => id == salesOrder[0].EntityId);
        Assert.NotEqual(
            clerkInvoiceReads[0].EntityId.Split('|')[1],
            salesOrder[0].EntityId.Split('|')[1]);
    }

    // ---- operation families ------------------------------------------------------------

    [Fact]
    public async Task OperationFamiliesCoveredByProbe()
    {
        var result = await ExtractEfCore();
        var probe = OpsOf(result, "OperationFamilyProbe");
        Assert.Equal(38, probe.Count);
        Assert.All(probe, o => Assert.Equal(OperationSupportStatus.Supported, o.SupportStatus));
        Assert.All(probe, o => Assert.True(IsEntity(o, "SalesDbContext", "Order")));

        var readKinds = probe.Where(o => o.Category == OperationCategory.Read).Select(o => o.OperationKind).OrderBy(k => k, StringComparer.Ordinal).ToList();
        Assert.Equal(new[]
        {
            "Any", "AnyAsync", "Count", "CountAsync",
            "Find", "FindAsync",
            "First", "FirstAsync", "FirstOrDefault", "FirstOrDefaultAsync",
            "Single", "SingleAsync", "SingleOrDefault", "SingleOrDefaultAsync",
            "ToArray", "ToArrayAsync", "ToHashSet", "ToHashSetAsync",
            "ToList", "ToListAsync",
        }, readKinds);

        var writeKinds = probe.Where(o => o.Category == OperationCategory.WriteA).Select(o => o.OperationKind).OrderBy(k => k, StringComparer.Ordinal).ToList();
        Assert.Equal(new[]
        {
            "Add", "Add", "AddAsync", "AddAsync", "AddRange", "AddRangeAsync",
            "EntityState.Added", "EntityState.Deleted", "EntityState.Modified",
            "ExecuteDelete", "ExecuteDeleteAsync", "ExecuteUpdate", "ExecuteUpdateAsync",
            "Remove", "Remove", "RemoveRange",
            "Update", "UpdateRange",
        }, writeKinds);
    }

    [Fact]
    public async Task MethodIdsAreFullyQualified()
    {
        var result = await ExtractEfCore();
        var probe = OpsOf(result, "OperationFamilyProbe");
        Assert.Contains(probe, o => o.MethodId.Contains(".FindById(int)", StringComparison.Ordinal));
        Assert.Contains(probe, o => o.MethodId.Contains(".AddOrdersAsync(", StringComparison.Ordinal));
        Assert.All(probe, o => Assert.StartsWith("PersistenceGraph.Fixtures.EfCore.App.OperationFamilyProbe.", o.MethodId, StringComparison.Ordinal));
    }

    // ---- writers, rules E and T -----------------------------------------------------------

    [Fact]
    public async Task DuplicateWriterElimination()
    {
        var result = await ExtractEfCore();
        var addOps = Ops(result, "OrderWriter", OperationCategory.WriteA, "SalesDbContext", "Order")
            .Where(o => o.OperationKind == "Add").ToList();
        Assert.Equal(2, addOps.Count); // two sites: DbContext.Add and DbSet.Add

        var writerPairsE = result.WritersE.Where(w => ClassName(w.ClassId) == "OrderWriter" && w.EntityId.EndsWith(".Order")).ToList();
        Assert.Single(writerPairsE); // one writer relationship despite five write sites on the entity

        var allWriteSites = Ops(result, "OrderWriter", OperationCategory.WriteA, "SalesDbContext", "Order");
        Assert.Equal(5, allWriteSites.Count); // 2 Add + ExecuteUpdateAsync + ExecuteDeleteAsync + EntityState.Modified
    }

    [Fact]
    public async Task TwoClassesWritingSameEntityAreDistinctWriters()
    {
        var result = await ExtractEfCore();
        var invoiceWriters = result.WritersE.Where(w => w.EntityId.EndsWith(".Invoice")).ToList();
        Assert.Equal(2, invoiceWriters.Count);
        Assert.Contains(invoiceWriters, w => ClassName(w.ClassId) == "InvoiceClerk");
        Assert.Contains(invoiceWriters, w => ClassName(w.ClassId) == "BillingInvoiceWriter");
    }

    [Fact]
    public async Task RuleEExcludesTrackedRuleTIncludesVerified()
    {
        var result = await ExtractEfCore();
        Assert.DoesNotContain(result.WritersE, w => ClassName(w.ClassId) == "OrderWriter" && w.EntityId.EndsWith(".Customer"));
        Assert.Contains(result.WritersT, w => ClassName(w.ClassId) == "OrderWriter" && w.EntityId.EndsWith(".Customer"));

        var tracked = Ops(result, "OrderWriter", OperationCategory.WriteB, "SalesDbContext", "Customer");
        var episode = Assert.Single(tracked);
        Assert.Equal("TrackedModification", episode.OperationKind);
        Assert.Equal(OperationSupportStatus.Supported, episode.SupportStatus);
        Assert.NotNull(episode.TrackingEvidenceKey);

        var evidence = result.TrackingEvidence.Single(e => e.Key == episode.TrackingEvidenceKey);
        Assert.Equal(new[] { "Name" }, evidence.ModifiedProperties);
        Assert.Equal(2, evidence.ModificationLocations.Count); // both assignments preserved
        Assert.True(evidence.SameContext);
        Assert.True(evidence.FeasiblePath);
        Assert.Contains("RenameCustomerTracked", episode.MethodId);
    }

    [Fact]
    public async Task IgnoredAndNotMappedPropertiesExcludedFromTrackedEpisode()
    {
        // Stage 4 regression: assignments to a fluent-Ignore property (ScratchNote, Sales only)
        // or a [NotMapped] property (TransientLabel) on a tracked instance are not mapped-property
        // modifications and must not enter the episode evidence or support a tracked write.
        var result = await ExtractEfCore();
        var sales = result.DiscoveredContexts.Single(c => c.ContextId.Key.Contains("SalesDbContext"));
        var customerEntity = sales.Entities.Single(e => e.EntityId.EntityType.EndsWith(".Customer"));
        Assert.DoesNotContain("ScratchNote", customerEntity.MappedProperties);
        Assert.DoesNotContain("TransientLabel", customerEntity.MappedProperties);
        Assert.Contains("Name", customerEntity.MappedProperties);

        var tracked = Ops(result, "OrderWriter", OperationCategory.WriteB, "SalesDbContext", "Customer");
        var episode = Assert.Single(tracked);
        var evidence = result.TrackingEvidence.Single(e => e.Key == episode.TrackingEvidenceKey);
        Assert.Equal(new[] { "Name" }, evidence.ModifiedProperties);
        Assert.Equal(2, evidence.ModificationLocations.Count);
    }

    [Fact]
    public async Task IdenticalReadInventoriesAcrossRules()
    {
        var (result, _) = await Extract(EfCoreProject, "efcore");
        var reads = result.PersistenceOperations
            .Where(o => o.Category == OperationCategory.Read && o.SupportStatus == OperationSupportStatus.Supported)
            .Select(o => o.ClassId + "|" + o.EntityId)
            .Distinct(StringComparer.Ordinal)
            .OrderBy(k => k, StringComparer.Ordinal)
            .ToList();
        Assert.Equal(36, result.PersistenceOperations.Count(o => o.Category == OperationCategory.Read && o.SupportStatus == OperationSupportStatus.Supported));
        Assert.Equal(26, result.PersistenceOperations.Count(o => o.Category == OperationCategory.WriteA && o.SupportStatus == OperationSupportStatus.Supported));
        Assert.Equal(1, result.PersistenceOperations.Count(o => o.Category == OperationCategory.WriteB));
        Assert.Equal(4, result.PersistenceOperations.Count(o => o.Category == OperationCategory.Unresolved));
        Assert.Equal(1, result.PersistenceOperations.Count(o => o.Category == OperationCategory.Unsupported));
        Assert.Equal(68, result.PersistenceOperations.Count);
        Assert.Equal(12, reads.Distinct(StringComparer.Ordinal).Count() > 0 ? result.AccessesE.Count : -1);
        // In this fixture the tracked write's entity (Customer) was already read by the same class,
        // so Rule E and Rule T access inventories coincide while writer inventories differ by one.
        Assert.Equal(
            result.AccessesE.Select(a => a.Key).OrderBy(k => k, StringComparer.Ordinal).ToList(),
            result.AccessesT.Select(a => a.Key).OrderBy(k => k, StringComparer.Ordinal).ToList());
        Assert.Equal(result.WritersE.Count + 1, result.WritersT.Count);
        Assert.Equal(5, result.WritersE.Count);
        Assert.Equal(6, result.WritersT.Count);
    }

    [Fact]
    public async Task WriterSubsetOfAccessInvariant()
    {
        var result = await ExtractEfCore();
        var accessesE = result.AccessesE.Select(a => a.Key).ToHashSet(StringComparer.Ordinal);
        var accessesT = result.AccessesT.Select(a => a.Key).ToHashSet(StringComparer.Ordinal);
        Assert.All(result.WritersE, w => Assert.Contains(w.Key, accessesE));
        Assert.All(result.WritersT, w => Assert.Contains(w.Key, accessesT));
    }

    // ---- tracked modification edge cases ------------------------------------------------------

    [Fact]
    public async Task NoTrackingModificationIsNotConfirmed()
    {
        var result = await ExtractEfCore();
        var ops = OpsOf(result, "OrderWriter").Where(o => o.MethodId.Contains("RenameOrderNoTrackingAsync")).ToList();
        Assert.Contains(ops, o => o.Category == OperationCategory.Read && o.OperationKind == "FirstAsync");
        Assert.DoesNotContain(ops, o => o.Category == OperationCategory.WriteB);
        var unresolved = Assert.Single(ops, o => o.Category == OperationCategory.Unresolved);
        Assert.Equal("noTrackingSource", unresolved.DiagnosticReason);
    }

    [Fact]
    public async Task ModificationWithoutSaveIsNotAWrite()
    {
        var result = await ExtractEfCore();
        var ops = OpsOf(result, "OrderWriter").Where(o => o.MethodId.Contains("ModifyWithoutSave")).ToList();
        Assert.Single(ops);
        Assert.Equal(OperationCategory.Read, ops[0].Category);
    }

    [Fact]
    public async Task SaveBeforeModificationIsNotAWrite()
    {
        var result = await ExtractEfCore();
        var ops = OpsOf(result, "OrderWriter").Where(o => o.MethodId.Contains("SaveBeforeModify")).ToList();
        Assert.DoesNotContain(ops, o => o.Category == OperationCategory.WriteB);
        Assert.Contains(ops, o => o.Category == OperationCategory.Unresolved && o.DiagnosticReason == "noFeasibleSave");
    }

    [Fact]
    public async Task DifferentContextInstanceIsNotAWrite()
    {
        var result = await ExtractEfCore();
        var ops = OpsOf(result, "OrderWriter").Where(o => o.MethodId.Contains("ModifyDifferentContextInstance")).ToList();
        Assert.DoesNotContain(ops, o => o.Category == OperationCategory.WriteB);
        Assert.DoesNotContain(result.PersistenceOperations,
            o => o.Category == OperationCategory.WriteB && o.ContextId.Contains("BillingDbContext"));
        Assert.Contains(ops, o => o.Category == OperationCategory.Unresolved && o.DiagnosticReason == "noFeasibleSave");
    }

    [Fact]
    public async Task SaveAloneAttachAloneAndListAddProduceNoOperations()
    {
        var result = await ExtractEfCore();
        var writerOps = OpsOf(result, "OrderWriter");
        Assert.DoesNotContain(writerOps, o => o.MethodId.Contains("SaveOnly"));
        Assert.DoesNotContain(writerOps, o => o.MethodId.Contains("AttachOnly"));
        Assert.DoesNotContain(writerOps, o => o.MethodId.Contains("ListAddNegative"));
    }

    // ---- reads / sources -------------------------------------------------------------------------

    [Fact]
    public async Task JoinedQueryEmitsOneReadPerSource()
    {
        var result = await ExtractEfCore();
        var joined = OpsOf(result, "OrderReader").Where(o => o.MethodId.Contains("CountJoined") && o.Category == OperationCategory.Read).ToList();
        Assert.Equal(2, joined.Count);
        Assert.Equal(joined[0].File, joined[1].File);
        Assert.Equal(joined[0].Span, joined[1].Span);
        Assert.Contains(joined, o => IsEntity(o, "SalesDbContext", "Order"));
        Assert.Contains(joined, o => IsEntity(o, "SalesDbContext", "Customer"));
    }

    [Fact]
    public async Task LocalQueryVariableReadTraced()
    {
        var result = await ExtractEfCore();
        var ops = OpsOf(result, "OrderReader").Where(o => o.MethodId.Contains("ListFiltered")).ToList();
        var read = Assert.Single(ops);
        Assert.Equal(OperationCategory.Read, read.Category);
        Assert.True(IsEntity(read, "SalesDbContext", "Order"));
    }

    [Fact]
    public async Task SetAndInheritedDbSetSourcesResolve()
    {
        var result = await ExtractEfCore();
        var productRead = Ops(result, "ProductReader", OperationCategory.Read, "SalesDbContext", "Product");
        Assert.Single(productRead);
        var auditWrite = Ops(result, "AuditWriter", OperationCategory.WriteA, "SalesDbContext", "AuditEntry");
        Assert.Single(auditWrite);
        // The context's own CountOrders() read is attributed to SalesDbContext itself.
        var selfRead = Ops(result, "SalesDbContext", OperationCategory.Read, "SalesDbContext", "Order");
        Assert.Single(selfRead);
    }

    [Fact]
    public async Task UntraceableQuerySourceIsUnresolvedNotARead()
    {
        var result = await ExtractEfCore();
        var ops = OpsOf(result, "InvoiceClerk").Where(o => o.MethodId.Contains("CountFromAsync")).ToList();
        var unresolved = Assert.Single(ops);
        Assert.Equal(OperationCategory.Unresolved, unresolved.Category);
        Assert.Equal("untraceableQuerySource", unresolved.DiagnosticReason);
    }

    [Fact]
    public async Task RepositoryWrapperDeduplication()
    {
        var result = await ExtractEfCore();
        Assert.Empty(OpsOf(result, "OrderService"));
        var repo = OpsOf(result, "OrderRepository");
        var read = Assert.Single(repo);
        Assert.Equal(OperationCategory.Read, read.Category);
        Assert.Equal("ToList", read.OperationKind);
    }

    [Fact]
    public async Task RawSqlIsUnsupportedNotAWrite()
    {
        var result = await ExtractEfCore();
        var ops = OpsOf(result, "OrderWriter").Where(o => o.MethodId.Contains("RawSqlUpdate")).ToList();
        var raw = Assert.Single(ops);
        Assert.Equal(OperationCategory.Unsupported, raw.Category);
        Assert.Equal(OperationSupportStatus.Unsupported, raw.SupportStatus);
        Assert.Equal("ExecuteSqlRaw", raw.OperationKind);
        Assert.Contains("SalesDbContext", raw.ContextId);
        Assert.Contains(result.PersistenceDiagnostics, d => d.Reason == "rawSqlUnsupported");
    }

    // ---- cross-project, identifiers, diagnostics ------------------------------------------------------

    [Fact]
    public async Task CrossProjectResolution()
    {
        var result = await ExtractEfCore();
        var clerkRead = Ops(result, "InvoiceClerk", OperationCategory.Read, "SalesDbContext", "Order");
        var read = Assert.Single(clerkRead);
        Assert.StartsWith("EfCore.App|", read.ClassId, StringComparison.Ordinal);
        Assert.StartsWith("EfCore.Domain|", read.ContextId, StringComparison.Ordinal);
    }

    [Fact]
    public async Task CrossProjectCallSitesResolveToDomainClasses()
    {
        // App code constructs Domain entities (new Order { ... }); the walker must resolve the
        // compile-time target to the Domain production class across compilations.
        var result = await ExtractEfCore();
        Assert.Contains(result.Sites, s => s.CallKind == "ctor"
            && s.Caller.StartsWith("EfCore.App|", StringComparison.Ordinal)
            && s.Target.StartsWith("EfCore.Domain|", StringComparison.Ordinal));
    }

    [Fact]
    public async Task OperationIdsGloballyUniqueAndSequential()
    {
        var result = await ExtractEfCore();
        var ids = result.PersistenceOperations.Select(o => o.OperationId).ToList();
        Assert.Equal(ids.Count, ids.Distinct(StringComparer.Ordinal).Count());
        Assert.Equal("op-0001", ids[0]);
        Assert.Equal("op-0068", ids[^1]);
    }

    [Fact]
    public async Task DiagnosticsCarryReasons()
    {
        var result = await ExtractEfCore();
        var reasons = result.PersistenceDiagnostics.GroupBy(d => d.Reason).ToDictionary(g => g.Key, g => g.Count(), StringComparer.Ordinal);
        Assert.Equal(1, reasons["rawSqlUnsupported"]);
        Assert.Equal(1, reasons["noTrackingSource"]);
        Assert.Equal(2, reasons["noFeasibleSave"]);
        Assert.Equal(1, reasons["untraceableQuerySource"]);
        Assert.Equal(5, result.PersistenceDiagnostics.Count);
        Assert.Equal(5, result.Manifest.Counts["persistenceDiagnostics"]);
    }

    [Fact]
    public async Task ManifestCountsHashesAndVersions()
    {
        var result = await ExtractEfCore();
        var counts = result.Manifest.Counts;
        Assert.Equal(3, counts["contexts"]);
        Assert.Equal(8, counts["entities"]);
        Assert.Equal(68, counts["persistenceOperations"]);
        Assert.Equal(36, counts["reads"]);
        Assert.Equal(26, counts["writesA"]);
        Assert.Equal(1, counts["writesB"]);
        Assert.Equal(4, counts["unresolvedOperations"]);
        Assert.Equal(1, counts["unsupportedOperations"]);
        Assert.Equal(12, counts["accessesE"]);
        Assert.Equal(12, counts["accessesT"]);
        Assert.Equal(5, counts["writersE"]);
        Assert.Equal(6, counts["writersT"]);
        Assert.Contains("EfCore.App", result.Manifest.InputHashes.Keys);
        Assert.Contains("EfCore.Domain", result.Manifest.InputHashes.Keys);
        Assert.True(result.Manifest.InputHashes.Values.All(h => h.Length == 64));
        Assert.Contains("microsoftEntityFrameworkCore", result.Manifest.Versions.Keys);
    }

    // ---- exports ---------------------------------------------------------------------------------------

    [Fact]
    public async Task JsonlFilesParseAndCsvShapes()
    {
        var (result, outDir) = await Extract(EfCoreProject, "efcore");
        var operationsPath = Path.Combine(outDir, "operations.jsonl");
        var lines = File.ReadAllLines(operationsPath).Where(l => l.Length > 0).ToList();
        Assert.Equal(68, lines.Count);
        foreach (var line in lines)
        {
            using var doc = JsonDocument.Parse(line);
            Assert.True(doc.RootElement.ValueKind == JsonValueKind.Object);
            Assert.True(doc.RootElement.TryGetProperty("OperationId", out _));
        }

        foreach (var file in new[]
        {
            "classes.jsonl", "calls.jsonl", "unresolved.jsonl", "contexts.jsonl", "entities.jsonl",
            "tracking-evidence.jsonl", "persistence-diagnostics.jsonl", "manifest.json", "persistence-summary.json",
            "accesses-E.csv", "accesses-T.csv", "writers-E.csv", "writers-T.csv",
        })
        {
            Assert.True(File.Exists(Path.Combine(outDir, file)), $"missing export {file}");
        }

        var writersT = File.ReadAllLines(Path.Combine(outDir, "writers-T.csv"));
        Assert.Equal(7, writersT.Length); // header + 6 writers
        Assert.Equal("Rule,ContextId,EntityId,WriterClassId,SupportingOperationIds", writersT[0]);
        var accessesE = File.ReadAllLines(Path.Combine(outDir, "accesses-E.csv"));
        Assert.Equal(13, accessesE.Length); // header + 12 accesses
        Assert.Equal(result.WritersT.Count + 1, writersT.Length);

        var summary = JsonDocument.Parse(File.ReadAllText(Path.Combine(outDir, "persistence-summary.json")));
        Assert.True(summary.RootElement.TryGetProperty("E", out _));
        Assert.True(summary.RootElement.TryGetProperty("T", out _));
        Assert.Equal(0, summary.RootElement.GetProperty("E").GetProperty("WriteBCount").GetInt32());
        Assert.Equal(1, summary.RootElement.GetProperty("T").GetProperty("WriteBCount").GetInt32());
    }

    [Fact]
    public async Task DeterministicReplay()
    {
        var first = await Extract(EfCoreProject, "efcore");
        var second = await Extract(EfCoreProject, "efcore");
        foreach (var file in new[] { "operations.jsonl", "writers-T.csv", "writers-E.csv", "accesses-E.csv", "contexts.jsonl", "entities.jsonl", "tracking-evidence.jsonl" })
        {
            Assert.Equal(
                File.ReadAllText(Path.Combine(first.OutDir, file)),
                File.ReadAllText(Path.Combine(second.OutDir, file)));
        }
    }

    [Fact]
    public async Task OutputOverwriteProtection()
    {
        WorkspaceLoader.EnsureLocator();
        var outDir = Path.Combine(Path.GetTempPath(), "pg-tests-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(outDir);
        File.WriteAllText(Path.Combine(outDir, "existing.txt"), "do not overwrite");
        var service = new ExtractionService();
        await Assert.ThrowsAsync<InvalidOperationException>(() => service.ExtractAsync(new ExtractionOptions
        {
            ProjectOrSolution = EfCoreProject,
            Case = "efcore",
            OutDirectory = outDir,
        }));
        Assert.True(File.Exists(Path.Combine(outDir, "existing.txt")));
    }

    [Fact]
    public async Task EmptyPersistenceInventoriesForNonEfFixture()
    {
        var (result, outDir) = await Extract(CallsProject, "synthetic");
        Assert.Empty(result.DiscoveredContexts);
        Assert.Empty(result.PersistenceOperations);
        Assert.Empty(result.WritersE);
        Assert.Empty(result.WritersT);
        Assert.Equal(0, result.Manifest.Counts["reads"]);
        Assert.True(File.Exists(Path.Combine(outDir, "operations.jsonl")));
        Assert.Equal(0, File.ReadAllLines(Path.Combine(outDir, "operations.jsonl")).Count(l => l.Length > 0));
        Assert.Single(File.ReadAllLines(Path.Combine(outDir, "writers-E.csv"))); // header only
    }
}
