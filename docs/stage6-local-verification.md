# Windows verification and replay

Run from the integrated D: repository. The commands below use a fresh temporary root, the project interpreter and process-scoped PowerShell policy. They do not need a formal checkout or pilot data. Stop at any nonzero exit code.

```powershell
$py = (Resolve-Path .\analysis\.venv\Scripts\python.exe).Path
$out = Join-Path $env:TEMP ("pg stage6 " + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $out | Out-Null
dotnet build -c Release
dotnet test -c Release
& $py -m unittest discover -s analysis/tests
& $py -m analysis.verify_protocol
& $py -m analysis.stage6 gate-check
& $py -m unittest analysis.tests.test_stage6_evidence analysis.tests.test_review_lock analysis.tests.test_stage6_integration
```

## Safe modes

```powershell
$entry = (Resolve-Path .\scripts\Complete-Stage6.ps1).Path
@("A","B") | Set-Content "$out\classes.txt" -Encoding ASCII
'{"A":"synthetic-fixture"}' | Set-Content "$out\labels.json" -Encoding ASCII
foreach ($shell in @("powershell.exe","pwsh.exe")) {
    $dest = Join-Path $out $shell
    foreach ($mode in @("Preflight","Plan","SyntheticTest","Validate","Readiness")) {
        $params = @("-Mode",$mode,"-OutputDir",$dest,"-PythonExecutable",$py)
        if ($mode -eq "Validate") {
            $params += @("-ClassesPath","$out\classes.txt","-LabelsPath","$out\labels.json")
        }
        & $shell -NoProfile -ExecutionPolicy Bypass -File $entry @params
        if ($LASTEXITCODE -ne 0) { throw "Failed $shell $mode" }
    }
}
```

The equivalent Python subcommands are `preflight`, `plan --output <new-dir>`, `synthetic-test --output <new-dir>`, `validate-labels --classes <txt> --labels <json> --output <new-file>` and `readiness --output <new-dir>`. Use `& $py -m analysis.stage6` before each. The PowerShell wrapper creates mode-specific subdirectories. `Validate` checks import and coverage only. Use the separate provenance lock for a research handoff.

## Synthetic EF Core replay

```powershell
$project = "tests\Fixtures\EfCore\EfCore.App\EfCore.App.csproj"
dotnet run --project src/PersistenceGraph.Cli -c Release --no-build -- extract --project $project --case efcore --out "$out\extract" --documents "$out\compiled.json"
if ($LASTEXITCODE) { throw "Extraction failed" }
& $py -m analysis.build_graphs --input "$out\extract" --output "$out\graphs" --case efcore
if ($LASTEXITCODE) { throw "Graph construction failed" }
foreach ($pass in @("first","second")) {
    & $py -m analysis.partition_graphs --input "$out\graphs" --output "$out\$pass" --case efcore --seeds 1-10
    if ($LASTEXITCODE) { throw "Partitioning failed" }
}
foreach ($file in @("memberships.csv","communities.csv","partition-summary.csv","reproducibility-checks.json","partition-manifest.json")) {
    if ((Get-FileHash "$out\first\$file").Hash -ne (Get-FileHash "$out\second\$file").Hash) {
        throw "Replay mismatch $file"
    }
}
```

## Recorded on 29 December 2026

Windows 11, SDK 10.0.402, CPython 3.12.10, python-igraph 0.11.9, igraph C 0.10.16, Windows PowerShell 5.1.26100.9818 and PowerShell 7.7.0. The proposal records preliminary Linux SDK 10.0.405. No equivalence of formal environments is inferred.

| Check | Observed |
|---|---|
| D: starting Python suite | 394 run, 391 passed, 3 timer wrapper failures, 0 skipped |
| C# Release build | 0 errors, 0 warnings |
| Standard VSTest | 64 passed, 0 failed, 0 skipped, 0 unavailable. Core 19 and Extractor 45 |
| Integrated Python suite | 429 passed, 0 failed, 0 skipped, 0 unavailable |
| Both PowerShell hosts | All five safe modes succeeded on each. Reusing plan or validation outputs failed as required. |
| Draft gate | Valid draft, execution blocked, 140 planned records with blank results |
| Synthetic extraction | 17 classes, 82 call sites, 87 unresolved, 3 contexts, 8 entities, 68 operations. Read 36, WriteA 26, WriteB 1, unresolved 4, unsupported 1, E/T writers 5/6 |
| Graphs and partitioning | 10/10 invariants. Each of two processes succeeded on 70/70 synthetic attempts with zero failed or unavailable. All five listed files matched. |
| Four-class demonstration | Real Leiden seed 1. Crossing 1/11 on each primary graph. 1,000 shuffles per partition. Unavailable module rates remain null without independent labels. |
| Evidence protection | D: 473 artifact files, including 79 in the original run. C: 971 artifact files, including 117 working review files. Both sets of nine protocol files unchanged against their own baselines. |

Timing fields and machine-specific paths can differ across executions. Retain the raw ledger and diagnostics. The original MyMeetings run was hash-checked only. No human work, pilot rerun or formal data collection was performed.
