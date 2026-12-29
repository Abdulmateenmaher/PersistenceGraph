# Windows PowerShell guide (synthetic pipeline)

Exact commands for the full synthetic pipeline on Windows, from the repository
root in PowerShell. Nothing here touches real codebases (MyMeetings/Todo/
Jellyfin are Stage 5+); outputs land under `artifacts/manual/<timestamp>/` and
are git-ignored. The one-click version is `scripts/run-synthetic.ps1`
(section 11); the manual steps below show exactly what it runs.

## 1. Environment setup (once)

```powershell
dotnet --list-sdks          # expect a 10.0.x SDK
dotnet --version            # expect 10.0.x
py -3.12 --version          # expect Python 3.12.x (install via winget if missing)
git --version
```

```powershell
winget install --id Python.Python.3.12 -e   # only if py -3.12 is missing
```

## 2. NuGet restoration

```powershell
dotnet restore PersistenceGraph.sln
```

## 3. C# build

```powershell
dotnet build PersistenceGraph.sln -c Release
```

## 4. C# testing

```powershell
dotnet test PersistenceGraph.sln -c Release
```

Expect all tests green (60 tests at Stage 4 handover, plus 1 new regression
test for ignored/NotMapped tracked properties — 61 total).

## 5. Python environment setup (once)

```powershell
py -3.12 -m venv analysis\.venv
analysis\.venv\Scripts\python.exe -m pip install --upgrade pip
analysis\.venv\Scripts\python.exe -m pip install -r analysis\requirements.lock.txt
analysis\.venv\Scripts\python.exe analysis\check_environment.py
```

Expect `python_igraph=0.11.9`, `igraph_c_library=0.10.16`, `leiden_available=True`.
For the rest of this guide, start each PowerShell session with:

```powershell
$py = "analysis\.venv\Scripts\python.exe"
```

## 6. Python testing

```powershell
& $py -m unittest discover -s analysis/tests -v
```

Expect `OK` (the dotnet end-to-end test runs, not skips, because `dotnet` is on
PATH in this environment).

## 7. Synthetic EF Core extraction

```powershell
$stamp = Get-Date -Format yyyyMMdd_HHmmss
$run = "artifacts\manual\$stamp"
dotnet run --project src\PersistenceGraph.Cli -c Release -- `
  extract --project tests\Fixtures\EfCore\EfCore.App\EfCore.App.csproj `
  --case efcore --out "$run\efcore"
```

Expected console line (counts): `contexts=3 entities=8 operations=68 reads=36
writesA=26 writesB=1 unresolvedOps=4 unsupportedOps=1 writersE=5 writersT=6`.

## 8. Weighted graph construction

```powershell
& $py -m analysis.build_graphs --input "$run\efcore" --output "$run\graphs" --case efcore
```

Expect `Invariants: 10/10 passed` and positive pairs G0=16, G1–G4/E-replays=28
at handover (recorded local results; a mismatch is a finding, not a reason to
edit the model).

## 9. Leiden clustering

```powershell
& $py -m analysis.partition_graphs --input "$run\graphs" --output "$run\partitions" --case efcore --seeds 1-10
```

Expect `Runs: total=70 success=70 failure=0 unavailable=0` and
`Reproducibility checks passed: true`. Subsets: `--graphs G0,T-G2`,
`--seeds 3`, `--seeds 1,4,7`, `--attempt 2` (fresh output directory per try).

## 10. Reproducibility verification (fresh process)

```powershell
& $py -m analysis.partition_graphs --input "$run\graphs" --output "$run\partitions-replay" --case efcore --seeds 1-10
foreach ($f in "memberships.csv","communities.csv","partition-summary.csv","reproducibility-checks.json","partition-manifest.json") {
  $h1 = (Get-FileHash "$run\partitions\$f").Hash
  $h2 = (Get-FileHash "$run\partitions-replay\$f").Hash
  if ($h1 -ne $h2) { throw "Replay mismatch: $f" }
}
"deterministic files identical across fresh processes"
```

`run-ledger.csv`/`partition-diagnostics.jsonl` legitimately differ only in
their duration values.

## 11. One-click script

```powershell
powershell -ExecutionPolicy Bypass -File scripts\run-synthetic.ps1
```

Runs steps 2–4, 6–10 into a fresh `artifacts/manual/<timestamp>/` tree with
progress messages and stop-on-error exit-code checks. It never deletes output
directories. It assumes the .NET 10 SDK and `analysis\.venv` from sections 1/5
already exist, and fails with instructions if they do not.

## 12. Viewing generated results

```powershell
Get-Content "$run\partitions\partition-summary.csv" | Select-Object -First 15
Get-Content "$run\partitions\run-ledger.csv" | Select-Object -First 15
Get-Content "$run\partitions\reproducibility-checks.json"
Import-Csv "$run\partitions\communities.csv" | Format-Table RunId, CanonicalCommunityId, Size, Members
```

`partition-summary.csv` is the quickest defence artefact: one row per
successful partition (graph, seed, community count/sizes, collapsed flag,
modularity). `memberships.csv` is the full class-by-class assignment.

## 13. Stage 5 completion workflow (`Complete-Stage5.ps1`)

`scripts/Complete-Stage5.ps1` is the single guided entry point for the
remaining Stage 5 work (Preflight, Review, Validate, Workload, Readiness,
Guided). It reuses the existing Python modules and never duplicates business
rules.

**Encoding requirement (important):** all PowerShell executable scripts in
`scripts/` are kept **pure ASCII**. Windows PowerShell 5.1 reads a UTF-8 file
*without BOM* as ANSI (cp1252); any non-ASCII byte such as an em dash can
decode to a quotation-mark character and break string literals, producing
`CommandNotFoundException` errors. Do not reintroduce em dashes, en dashes or
smart quotes into `.ps1` files. If you edit a script, save it as ASCII (or
UTF-8 with BOM) and keep punctuation ASCII.

**Preflight** (non-destructive prerequisite check):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\Complete-Stage5.ps1 `
    -Mode Preflight -RunId "20261228_122615" `
    -SourceRoot "D:\Research\Pilot\modular-monolith-with-ddd"
```

**Readiness** (generates `stage5-readiness.json` and `stage5-readiness.md`
into `artifacts\pilot\MyMeetings\<run-id>\stage5-output\`). The script now
verifies both files exist before reporting success; if either is missing it
fails instead of printing a false success:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\Complete-Stage5.ps1 `
    -Mode Readiness -RunId "20261228_122615"
```

Note that **report generation succeeding is not the same as Stage 5 being
complete**: the report's overall status may still be `PENDING` or
`PENDING_WITH_BLOCKERS`. The script prints this distinction explicitly.

**Guided** (interactive one-file-at-a-time review with a real timer):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\Complete-Stage5.ps1 `
    -Mode Guided -RunId "20261228_122615" `
    -SourceRoot "D:\Research\Pilot\modular-monolith-with-ddd"
```

**Verification of the two fixes (Windows PowerShell 5.1 and 7):**

```powershell
# 1. Confirm every .ps1 script is pure ASCII (no byte > 0x7F).
Get-ChildItem scripts\*.ps1 | ForEach-Object {
    $bytes = [System.IO.File]::ReadAllBytes($_.FullName)
    $bad = $bytes | Where-Object { $_ -gt 127 }
    if ($bad) { Write-Error "$($_.Name) has non-ASCII bytes: $bad" }
    else { Write-Host "$($_.Name) OK (ASCII)" }
}

# 2. Confirm the Readiness mode verifies both output files before success.
Select-String -Path scripts\Complete-Stage5.ps1 -Pattern "Verify-ReadinessOutput"

# 3. Run Readiness and confirm both report files are created.
powershell -ExecutionPolicy Bypass -File scripts\Complete-Stage5.ps1 `
    -Mode Readiness -RunId "20261228_122615"
Test-Path "artifacts\pilot\MyMeetings\20261228_122615\stage5-output\stage5-readiness.json"
Test-Path "artifacts\pilot\MyMeetings\20261228_122615\stage5-output\stage5-readiness.md"
```

**Action/mode casing normalization (PowerShell-to-Python boundary):**

PowerShell `ValidateSet` and `switch` comparisons are case-insensitive and
preserve the caller's casing, while the Python CLIs' argparse choices
(`start`/`pause`/`resume`/`finish`/`status`/`reset` and
`StructureOnly`/`Completed`) are case-sensitive. The wrappers therefore
normalize at the boundary: `Start-PilotReviewTimer.ps1` lowercases `-Action`
(`$Action.ToLowerInvariant()`), and `Validate-PilotReviewCsvs.ps1` maps
`-Mode` to the exact canonical spelling. Every documented spelling
(`Start`, `START`, `start`, `StructureOnly`, `structureonly`, ...) keeps
working. The Guided mode additionally probes the timer state (`-Action
Status`) before starting a timer, so a skip with a running timer continues
instead of double-starting, skipped files are explicitly reported as *not
completed* in a session summary, and starting a different file after a
finished timer archives the previous state automatically.

```powershell
# Regression tests include real PowerShell runtime tests; run the suite
# (they execute wherever a PowerShell runtime exists and skip elsewhere):
analysis\.venv\Scripts\python.exe -m unittest analysis.tests.test_powershell_stage5_scripts -v

# Manual check of the exact reported failure against a SYNTHETIC directory
# (never the real pilot review package; must exit 0 and print JSON):
$tmp = Join-Path $env:TEMP "timer-case-check"
New-Item -ItemType Directory -Force -Path $tmp | Out-Null
powershell -ExecutionPolicy Bypass -File scripts\Start-PilotReviewTimer.ps1 `
    -Action Start -StateFile (Join-Path $tmp "state.json") `
    -RunId "synthetic" -FileId "PILOT-0000000000" -RelativePath "src/Probe.cs" -Group 1
# Clean the synthetic state afterwards:
powershell -ExecutionPolicy Bypass -File scripts\Start-PilotReviewTimer.ps1 `
    -Action Reset -StateFile (Join-Path $tmp "state.json")
Remove-Item -Recurse -Force $tmp
```
