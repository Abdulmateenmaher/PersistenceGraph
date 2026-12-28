# Pilot Execution Guide (Windows PowerShell)

Run all commands from the repository root (`PersistenceGraph`). Keep the downloaded pilot repository **outside** this repository.

## 1. Check Environment
```powershell
powershell -ExecutionPolicy Bypass -File scripts\check-environment.ps1
```

## 2. Compare Previous Synthetic Runs (79 vs 82 Investigation)
```powershell
powershell -ExecutionPolicy Bypass -File scripts\compare-synthetic-runs.ps1 `
    -FirstRunDir "artifacts\manual\20261228_082541" `
    -SecondRunDir "artifacts\manual\20261228_094613"
```

## 3. Acquire Pinned MyMeetings Repository
```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup-pilot.ps1 `
    -WorkspaceRoot "D:\Research\Pilot"
```

## 4. Build Pilot Only
```powershell
powershell -ExecutionPolicy Bypass -File scripts\build-pilot.ps1 `
    -PilotRepoDir "D:\Research\Pilot\modular-monolith-with-ddd" `
    -OutputDir "artifacts\pilot\MyMeetings\manual-build\build"
```

## 5. Run Full Pilot Pipeline
```powershell
powershell -ExecutionPolicy Bypass -File scripts\run-pilot.ps1 `
    -WorkspaceRoot "D:\Research\Pilot"
```

## 6. Verify Pilot Outputs
```powershell
powershell -ExecutionPolicy Bypass -File scripts\verify-pilot.ps1 `
    -RunDir "artifacts\pilot\MyMeetings\<run-id>"
```

## 7. Prepare Blank Table C9 Manual Review Forms

The review forms require the deterministic pilot inventory
(`inventory\pilot-inventory.json`). `run-pilot.ps1` now builds it as the last
pipeline step; to (re)build it independently of extraction, graphs and
partitioning:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build-pilot-inventory.ps1 `
    -SourceRoot "D:\Research\Pilot\modular-monolith-with-ddd" `
    -ExtractionDir "artifacts\pilot\MyMeetings\<run-id>\extraction" `
    -OutputDir "artifacts\pilot\MyMeetings\<run-id>\inventory"
```

The generator validates the pinned commit (`91c8ef24b4cb6ef558c95d8267fa07d68c7059f8`)
and a clean working tree, refuses non-empty output directories, and writes
`pilot-inventory.json` plus a provenance manifest
(`pilot-inventory-manifest.json`). Then prepare the blank review package:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\prepare-pilot-review.ps1 `
    -InventoryJson "artifacts\pilot\MyMeetings\<run-id>\inventory\pilot-inventory.json" `
    -OutputDir "artifacts\pilot\MyMeetings\<run-id>\manual-review"
```

Both commands fail safely on missing inputs or existing outputs — completed
human annotations are never overwritten. See `docs/pilot-inventory.md` for
eligibility and classification rules.

## 8. Calculate Workload After Manual Review
```powershell
powershell -ExecutionPolicy Bypass -File scripts\calculate-pilot-workload.ps1 `
    -TimingCsv "artifacts\pilot\MyMeetings\<run-id>\manual-review\pilot-timing-form.csv" `
    -BudgetMinutes 900 `
    -Cells <k>
```

## 9. Verify Draft Research Protocol
```powershell
powershell -ExecutionPolicy Bypass -File scripts\verify-protocol.ps1
```
