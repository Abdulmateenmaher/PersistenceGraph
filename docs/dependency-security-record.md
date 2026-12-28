# Dependency and Security Record

Stage 5C record preserving the dependency-audit history of the MyMeetings pilot
build. This is a **record only**; nothing here authorizes executing or deploying
the historical third-party application.

## NU1902 finding (IdentityServer4 4.1.2)

- The historical MyMeetings pilot restore surfaced a **NU1902** vulnerability-audit
  finding for **IdentityServer4 4.1.2**.
- This finding is **preserved** and is **not** suppressed or hidden. It remains part of the
  pilot's dependency evidence.

## Temporary NuGet auditing exception

- The historical pilot **restore** used a **temporary, scoped** NuGet auditing exception
  (`-p:NuGetAudit=false`) **for static analysis only** — to allow the Roslyn-based extraction
  to be built against the pinned MyMeetings sources without the audit blocking the restore.
- The exception is **opt-in** and **scoped**:
  - It is **not** set globally.
  - It is **not** written into any project file, `Directory.Build.props`, or `NuGet.config`.
  - It is **not** used for runtime or deployment.
  - `scripts/build-pilot.ps1` only applies it when the explicit `-DisableNuGetAudit` switch is
    passed (forwarded by `scripts/run-pilot.ps1 -DisableNuGetAudit`), and it prints a warning
    that auditing is disabled for isolated static-analysis restore only.
- **Vulnerability auditing is enabled by default** for all normal builds and restores.
- **Dependency warnings are not suppressed globally.**

## Boundaries

- The historical third-party MyMeetings application is **not** executed or deployed by this
  framework; it is only statically analyzed by the Roslyn extractor.
- The **pinned MyMeetings revision**
  (`91c8ef24b4cb6ef558c95d8267fa07d68c7059f8`) is **not** modified.
- Previous build evidence and dependency information recorded in `PROGRESS.md` and the pilot
  build logs are preserved.

## Script reference

`scripts/build-pilot.ps1`:

```powershell
# Default (auditing enabled):
powershell -ExecutionPolicy Bypass -File scripts\build-pilot.ps1 -PilotRepoDir <dir> -OutputDir <dir>

# Scope-limited static-analysis restore only (opt-in, warns):
powershell -ExecutionPolicy Bypass -File scripts\build-pilot.ps1 -PilotRepoDir <dir> -OutputDir <dir> -DisableNuGetAudit

# Same exception forwarded through the full pilot pipeline:
powershell -ExecutionPolicy Bypass -File scripts\run-pilot.ps1 -WorkspaceRoot "D:\Research\Pilot" -DisableNuGetAudit
```

The `-DisableNuGetAudit` path records `nuget_audit_disabled = true` in
`build-summary.json` so the exception is always visible in the build evidence.
