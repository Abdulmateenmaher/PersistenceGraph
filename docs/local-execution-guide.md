# Complete local execution guide

This guide covers every safe local command on Windows (the researcher machine)
and the Linux/CI-equivalent Python path. **Engineering verification only** —
no command here executes a formal Todo or Jellyfin experiment.

## 0. Prerequisites

- .NET 10 SDK (`dotnet --list-sdks`), git, Windows PowerShell 5.1 and/or PowerShell 7.
- Python 3.12 venv with locked dependencies:

```powershell
cd <your-local-PersistenceGraph-checkout>
python -m venv analysis\.venv
.\analysis\.venv\Scripts\python.exe -m pip install -r analysis\requirements.lock.txt
.\analysis\.venv\Scripts\python.exe -m analysis.check_environment
```

On Linux use `python3 -m venv analysis/.venv` and `analysis/.venv/bin/python`
(Python 3.11 or 3.12 with `igraph==0.11.9`).

## 1. Full framework verification

```powershell
dotnet restore PersistenceGraph.sln
dotnet build PersistenceGraph.sln -c Release
dotnet test PersistenceGraph.sln -c Release
.\analysis\.venv\Scripts\python.exe -m unittest discover -s analysis/tests -v
.\analysis\.venv\Scripts\python.exe -m analysis.verify_protocol
```

Expected protocol fingerprint (unchanged):
`72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8`.

## 2. Stages 1–4 synthetic pipeline

```powershell
dotnet run --project src/PersistenceGraph.Cli -- extract `
    --project tests/Fixtures/EfCore/EfCore.App/EfCore.App.csproj `
    --case efcore --out artifacts/dev/efcore
.\analysis\.venv\Scripts\python.exe -m analysis.build_graphs `
    --input artifacts/dev/efcore --output artifacts/dev/graphs --case efcore
.\analysis\.venv\Scripts\python.exe -m analysis.partition_graphs `
    --input artifacts/dev/graphs --output artifacts/dev/partitions --case efcore --seeds 1-10
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run-synthetic.ps1
```

## 3. Stage 5 protected checkpoint (read-only first)

See [human-validation-resume-procedure.md](human-validation-resume-procedure.md).
Run `Complete-Stage5.ps1 -Mode Preflight`, inspect the timer status and hash
the review directory before any interactive resumption. **Do not resume the
timer without explicit researcher confirmation.**

## 4. Stage 6 and Stage 7 safe workflows

```powershell
$dest = Join-Path $env:TEMP ("pg-verification-" + [guid]::NewGuid().ToString("N"))
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\Complete-Stage6.ps1 -Mode Preflight
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\Complete-Stage6.ps1 -Mode SyntheticTest -OutputDir "$dest\stage6"
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\Complete-Stage7.ps1 -Mode Preflight
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\Complete-Stage7.ps1 -Mode SyntheticTest -OutputDir "$dest\stage7"
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\Complete-Stage7.ps1 -Mode Validate -InputDir "$dest\stage7"
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\Complete-Stage7.ps1 -Mode Replay -InputDir "$dest\stage7" -OutputDir "$dest\stage7-replay"
```

## 5. Stage 8 one-command workflow (all seven safe modes + Resume)

```powershell
$dest = Join-Path $env:TEMP ("pg8-" + [guid]::NewGuid().ToString("N"))
$entry = "scripts\Complete-Stage8.ps1"
$py = (Resolve-Path "analysis\.venv\Scripts\python.exe").Path

powershell -NoProfile -ExecutionPolicy Bypass -File $entry -Mode Preflight -PythonExecutable $py
powershell -NoProfile -ExecutionPolicy Bypass -File $entry -Mode Readiness -OutputDir "$dest\readiness" -PythonExecutable $py
powershell -NoProfile -ExecutionPolicy Bypass -File $entry -Mode Plan -OutputDir "$dest\plan" -PythonExecutable $py
powershell -NoProfile -ExecutionPolicy Bypass -File $entry -Mode SyntheticTest -OutputDir "$dest\first" -PythonExecutable $py
powershell -NoProfile -ExecutionPolicy Bypass -File $entry -Mode Validate -InputDir "$dest\first" -PythonExecutable $py
powershell -NoProfile -ExecutionPolicy Bypass -File $entry -Mode Replay -InputDir "$dest\first" -OutputDir "$dest\replay" -PythonExecutable $py
powershell -NoProfile -ExecutionPolicy Bypass -File $entry -Mode Report -InputDir "$dest\first" -OutputDir "$dest\thesis" -ArchiveDir "$dest\archive" -PythonExecutable $py
```

Safe interruption and resumption rehearsal (optional, writes only fresh directories):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File $entry -Mode SyntheticTest -OutputDir "$dest\partial" -MaxAttempts 40 -PythonExecutable $py
powershell -NoProfile -ExecutionPolicy Bypass -File $entry -Mode Validate -InputDir "$dest\partial" -PythonExecutable $py
powershell -NoProfile -ExecutionPolicy Bypass -File $entry -Mode Resume -InputDir "$dest\partial" -OutputDir "$dest\resumed" -PythonExecutable $py
```

The resumed package is byte-identical to a single uninterrupted run.

### Linux / Python CLI equivalent

```bash
python -m analysis.stage8 preflight
python -m analysis.stage8 readiness --output /tmp/pg8-readiness
python -m analysis.stage8 plan --output /tmp/pg8-plan
python -m analysis.stage8 synthetic-test --output /tmp/pg8-first
python -m analysis.stage8 validate --input /tmp/pg8-first
python -m analysis.stage8 replay --input /tmp/pg8-first --output /tmp/pg8-second
python -m analysis.stage8 report --input /tmp/pg8-first --output /tmp/pg8-thesis --archive /tmp/pg8-archive
python -m analysis.stage8 synthetic-test --output /tmp/pg8-partial --max-attempts 40
python -m analysis.stage8 resume --input /tmp/pg8-partial --output /tmp/pg8-resumed
python -m analysis.stage8 formal   # exits 1 with all blocking reasons
```

## 6. Output handling and exit codes

- Every synthetic output must be a **new isolated directory outside the
  repository** and outside protected research trees; existing directories are
  never overwritten.
- CLI JSON goes to stdout; refusals and errors go to stderr with exit code 1.
  PowerShell modes check `$LASTEXITCODE` and verify expected output files
  before printing success.
- `analysis.stage8 validate` is read-only and rejects `--output`.
- `--max-attempts` is accepted only for `synthetic-test` and `resume`.
- `--archive` is accepted only for `report`.
- No mode accepts `-Force`, `--approve`, `--authorize` or `formal`.

## 7. What is still required before formal execution

See [experiment execution checklist](experiment-execution-checklist.md) and
[final researcher decision checklist](final-researcher-decision-checklist.md).
