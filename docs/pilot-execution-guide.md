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
```powershell
powershell -ExecutionPolicy Bypass -File scripts\prepare-pilot-review.ps1 `
    -InventoryJson "artifacts\pilot\MyMeetings\<run-id>\inventory\pilot-inventory.json" `
    -OutputDir "artifacts\pilot\MyMeetings\<run-id>\manual-review"
```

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
