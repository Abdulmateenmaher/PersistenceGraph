# Windows verification and reproduction

These are engineering checks, run on the integrated Windows checkout. The starting commit was `e882873` and the tested Stage 7 code commit was `2c1922b7765d873f4e35479faf20743737693b65`. Documentation commits change Git HEAD and therefore the manifest. Compare two new directories from the same checkout and runtime.

|Check|Observed result|
|---|---|
|Toolchain|.NET SDK 10.0.402, Python 3.12.10, python-igraph 0.11.9, igraph C 0.10.16, Windows PowerShell 5.1.26100.9818 and PowerShell 7.7.0|
|Baseline reproduced|Release clean, 19 Core + 45 Extractor + 429 Python passed|
|Final regression|Release clean with zero warnings and errors, 19 Core + 45 Extractor + 474 Python passed. 538 total with zero failures and skips|
|Earlier engineering|Synthetic EF Core extraction, ten graph checks passed, 70 successful partitions in each of two processes. Membership, community, partition summary, reproducibility checks and partition manifest were byte-identical. All five Stage 6 wrapper modes passed on both hosts.|
|Stage 7 wrapper|All six modes on each host from a separate working directory with spaces and Unicode in paths. Both hosts refused invalid validation and reused destinations.|
|Stage 7 replay|70 successes per process, 280 fixed comparisons, 40 matched rebuild comparisons including separate scopes, 30 primary partitions × 1,000 allocations, four rates per allocation. All 19 files identical.|
|Manifest SHA-256 at tested commit|`9d01be79718b1e991eeef2ae2cb22e26370b89609a5a7bf3c1b8dac4921df07d`|
|Integrity|Fresh SHA-256 snapshots of each protected tree before and after. D primary artifacts 473 including 79 original pilot files, C recovery artifacts 971 including 117 working review files. Nine protocol files in each checkout. Zero changes against each tree's own baseline.|
|Protocol|Valid draft `72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8`. Formal mode refused.|
|Static checks|Ruff check and format on the 12 changed Python files, Git whitespace checks. Ruff was temporary tooling and adds no runtime dependency.|

## Exact commands

Run in PowerShell at the integrated repository root with the existing Windows virtual environment. All evaluation outputs below go into fresh temporary folders.

```powershell
$py = (Resolve-Path .\analysis\.venv\Scripts\python.exe).Path
$entry = (Resolve-Path .\scripts\Complete-Stage7.ps1).Path
$root = Join-Path $env:TEMP ("pg7 " + [guid]::NewGuid().ToString("N"))
dotnet build PersistenceGraph.sln -c Release
if ($LASTEXITCODE) { throw "Build failed" }
dotnet test PersistenceGraph.sln -c Release
if ($LASTEXITCODE) { throw "C# tests failed" }
& $py -m unittest discover -s analysis/tests
if ($LASTEXITCODE) { throw "Python tests failed" }
& $py -m analysis.verify_protocol
if ($LASTEXITCODE) { throw "Protocol verification failed" }
foreach ($shell in @("powershell.exe","pwsh.exe")) {
    $dest = Join-Path $root $shell
    foreach ($mode in @("Preflight","Plan","SyntheticTest","Validate","Replay","Readiness")) {
        $params = @("-Mode",$mode,"-PythonExecutable",$py)
        if ($mode -in @("Validate","Replay")) { $params += @("-InputDir","$dest\SyntheticTest") }
        if ($mode -ne "Validate") { $params += @("-OutputDir",(Join-Path $dest $mode)) }
        & $shell -NoProfile -ExecutionPolicy Bypass -File $entry @params
        if ($LASTEXITCODE) { throw "Failed $shell $mode" }
    }
}
```

For a shorter Python replay in the same shell, choose a fresh destination.

```powershell
$dest = Join-Path $env:TEMP ("stage7-" + [guid]::NewGuid().ToString("N"))
& $py -m analysis.stage7 preflight
& $py -m analysis.stage7 plan
& $py -m analysis.stage7 synthetic-test --output "$dest\first"
& $py -m analysis.stage7 validate --input "$dest\first"
& $py -m analysis.stage7 replay --input "$dest\first" --output "$dest\second"
& $py -m analysis.stage7 readiness
```

The command `& $py -m analysis.stage7 formal` deliberately exits nonzero. Other successful commands return zero. Planning and readiness do no measurements. Input directories are accepted only for validation and replay, and must contain the exact approved-by-code synthetic fixture. Validation writes nothing. Existing destinations, linked paths, repository paths and protected research directories are refused.

For the original synthetic EF Core and Stage 6 checks, see [Stage 6 local verification](stage6-local-verification.md). No private material is needed to run these commands.

## Linux verification (29 December 2026)

An independent re-verification ran on Linux x86_64 with Python 3.11.2, python-igraph 0.11.9 (C library 0.10.16) and pytest 9.2.0, from the merged code at `82b8eb9` plus the fixes below. This does not replace the Windows record above; it adds a second-platform reproduction.

|Check|Observed result|
|---|---|
|Full Python suite|`469 passed, 12 skipped, 0 failed` (481 collected). All 12 skips are platform-gated: no .NET SDK and no PowerShell runtime in the sandbox. C# build/tests were not run on Linux.|
|Stage 7 CLI|`preflight` and `readiness` report `BLOCKED_BY_PROTOCOL` with fingerprint `72df430c…`; `formal` exited 1 with nine blocking reasons and wrote nothing.|
|Synthetic pipeline|`synthetic-test` into an isolated `/tmp` directory: 70 attempts, 30 controlled partitions, 19 files. `validate` returned VALID with the same manifest hash.|
|Fresh-process replay|`replay` under `PYTHONHASHSEED=random` returned IDENTICAL; `diff -rq` showed all 19 deterministic artifacts byte-identical between the two runs.|
|Protocol|`python -m analysis.verify_protocol` returned valid draft `72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8`.|
|Proposal identity|Attached `Abdulmatin_Maher_MSCS_Proposal_v3_Final.pdf` SHA-256 `683fdafae9ab109e3e673133debb3efaf220abbf23389c789686f99a3fbf93cd`, 49 pages; spot-checks confirmed Tables C1/C6/C9/C11, the 1,000-permutation controls and inclusion-probability sampling.|

Two changes came out of this verification. First, `analysis/stage7.py` called `Path.is_junction()` directly, which exists only from Python 3.12; both call sites now use the `getattr` fallback already used by the Stage 6 modules, so Python 3.11 runs and Windows behaviour is unchanged. Second, `analysis/tests/test_powershell_stage7_script.py` adds the static Stage 6-style contract tests for `Complete-Stage7.ps1` (ASCII-only, six safe modes, delegation, output verification, no formal bypass); the runtime PowerShell behaviours remain covered by `WindowsWorkflow` in `test_stage7_integration.py` on Windows. Because manifests bind the code and checkout revision, compare fresh directories produced by the same checkout and runtime rather than the Windows manifest hash recorded above.
