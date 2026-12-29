# Stage 6 Local Verification (Windows)

Stage 6 engineering was implemented and test-verified in a Linux sandbox
(CPython 3.11.2, igraph 0.11.9) with **no .NET SDK and no PowerShell**. The
commands below are the exact researcher-machine verification battery. Until
they are run on Windows, C# builds/tests and live PowerShell execution are
**pending local verification** — do not report them as passed.

Prerequisites: .NET 10 SDK; Python 3.12 venv at `analysis\.venv` built from
`analysis\requirements.lock.txt` (see `docs/reproducibility.md`).

```powershell
# 0. Restore/build/test the unchanged C# side (regression guard; baseline 63 tests)
dotnet restore PersistenceGraph.sln
dotnet build PersistenceGraph.sln -c Release
dotnet test PersistenceGraph.sln -c Release

# 1. Python suite (expect 377 tests; the PowerShell-parse test runs only with pwsh present,
#    the dotnet end-to-end test runs only with the SDK present)
analysis\.venv\Scripts\python.exe -m unittest discover -s analysis/tests -v

# 2. Protocol integrity (must stay valid; fingerprint 72df430c... unchanged)
analysis\.venv\Scripts\python.exe -m analysis.verify_protocol
analysis\.venv\Scripts\python.exe -m analysis.stage6 preflight

# 3. Stage 6 entry point: safe modes only (no formal execution exists in any mode)
powershell -ExecutionPolicy Bypass -File scripts\Complete-Stage6.ps1 -Mode Preflight
powershell -ExecutionPolicy Bypass -File scripts\Complete-Stage6.ps1 -Mode Plan -OutputDir "artifacts\stage6"
powershell -ExecutionPolicy Bypass -File scripts\Complete-Stage6.ps1 -Mode SyntheticTest -OutputDir "artifacts\stage6"
powershell -ExecutionPolicy Bypass -File scripts\Complete-Stage6.ps1 -Mode Readiness -OutputDir "artifacts\stage6"

# 4. Confirm formal execution is blocked (expected output: "blocked ... DRAFT ... approved is false")
analysis\.venv\Scripts\python.exe -m analysis.stage6 gate-check

# 5. Optional: validate researcher-supplied architectural labels against a class list
powershell -ExecutionPolicy Bypass -File scripts\Complete-Stage6.ps1 -Mode Validate `
  -ClassesPath "path\to\classes.txt" -LabelsPath "path\to\labels.csv" -OutputDir "artifacts\stage6"
```

Expected results:

- `dotnet test`: 63 passed, 0 failed (unchanged Stage 1–2 baseline).
- Python: `Ran 377 tests ... OK` (0 skipped when both SDK and pwsh are present;
  2 skipped otherwise — each skip names its missing tool).
- `verify_protocol`: `"valid": true`, fingerprint
  `72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8`.
- `preflight`: `Formal execution allowed: false` with both blocking reasons
  (DRAFT status; approval flag false).
- `Plan`: writes 140 blank Table C11 rows; `SyntheticTest`: banner-labelled
  report (G0/G1/G2 split 0.0, crossing 1/11, largest share 0.5 on the 4-class
  fixture when Leiden is available); `Readiness`: report with
  `formal_execution_authorized: false`.

If any command fails, record the exact output (do not edit evidence away) and
treat Stage 6 as not yet locally verified.
