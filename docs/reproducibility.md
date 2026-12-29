# Reproducibility

How to prove that the same inputs produce the same partitions, on any machine,
and which files are allowed to differ between replays.

## What is pinned

- The mathematical model (Stage 3 formulas — see `docs/mathematical-model.md`).
- The Leiden settings (modularity, resolution 1.0, beta 0.01, iterations −1,
  singleton start, seeds 1–10 — see `docs/leiden-clustering.md`).
- Class order (ordinal by class identifier), edge endpoint order (canonical,
  sorted), vertex order in igraph, and unrounded double weights.
- Software: .NET 10 SDK + Roslyn 5.13.0 (extractor, see PROGRESS.md),
  CPython 3.12 + igraph 0.11.9 / C library 0.10.16 (partitioning). The exact
  versions actually used are recorded in every run's manifest
  (`manifest.json` from the extractor, `graph-manifest.json` from Stage 3,
  `partition-manifest.json` from Stage 4) — trust the manifest over this page
  when they differ.

## Deterministic vs execution-evidence files

| Stage | Byte-identical on identical inputs | May differ (durations) |
|---|---|---|
| Extraction | all 14 evidence files | — (no timestamps recorded) |
| Graphs | all CSVs, `graph-summary.json`, `graph-manifest.json` | — |
| Partitions | `memberships.csv`, `communities.csv`, `partition-summary.csv`, `reproducibility-checks.json`, `partition-manifest.json` | `run-ledger.csv`, `partition-diagnostics.jsonl` (DurationSeconds) |

Community *labels* from Leiden are arbitrary; canonical community ids (lowest
member class id) are not. Compare partitions by canonical id or by
co-membership, never by raw Leiden numbers across implementations.

## Checks built into every Stage 4 run

`reproducibility-checks.json` records, per run:

1. **In-process replay** — each successful partition is recomputed with the same
   graph, class order and seed and compared by co-membership (disagreeing pairs
   counted exactly). Any disagreement fails the run's exit code.
2. **Identical-graph checks** — configurations whose vertices, edges and
   unrounded weights are identical (e.g. T-G1 vs E-G1 when P_E = P_T; T-G2 vs
   E-G2 and T-G1 vs T-G2 whenever P = Q) must produce equivalent memberships
   under every matched seed. Changed weights *may* still produce identical
   memberships — that is reported, not treated as an error.
3. **Completeness** — every class assigned exactly once (community sizes sum to
   the vertex count) and every isolated vertex left in a singleton community.

## Fresh-process verification (the strong check)

Run the whole Stage 4 workload twice into separate output directories and
compare the deterministic files:

```bash
python -m analysis.partition_graphs --input <graphs> --output <out1> --case <case> --seeds 1-10
python -m analysis.partition_graphs --input <graphs> --output <out2> --case <case> --seeds 1-10
sha256sum <out1>/memberships.csv <out2>/memberships.csv   # and the other deterministic files
```

On Windows PowerShell use `Get-FileHash`; `scripts/run-synthetic.ps1` performs
this comparison automatically. The automated test
`test_fresh_processes_agree` does the same in two interpreter subprocesses.
Identical hashes across fresh processes (same pinned igraph) imply identical
canonical memberships — no cherry-picking: the ledger in each directory lists
every attempt, including failures and unavailable configurations.

Full-chain replay (extraction → graphs → partitions) additionally requires the
extractor's own determinism (Stage 1/2 tests) and identical source tree; compare
`graph-manifest.json` input hashes to confirm the same extraction evidence fed
both graph builds.

## Environment notes

- Stage 4 needs igraph; Stages 1–3 do not. Without igraph the Python suites
  skip the igraph-dependent tests and the partitioning CLI exits 2 with install
  instructions — nothing is silently approximated.
- The development sandbox for the Stage 4 session had CPython 3.11.2 (system)
  with the same pinned igraph 0.11.9 wheel (abi3). The protocol environment is
  CPython 3.12; because igraph's algorithm lives in its pinned C library
  (0.10.16 in both cases) and the Python version is recorded in every manifest,
  results are comparable, but the formal runs must still be executed and
  recorded under CPython 3.12 on the researcher machine (Stage 8).
- Never overwrite a previous output directory: every tool refuses non-empty
  outputs. Replays and retries use fresh timestamped directories, and the
  failed first attempt stays in the ledger of its own run.

## Recreating the Python environment (Windows)

Virtual environments are **not** part of the repository. `.venv/`, `venv/`,
`env/` and `analysis/.venv/` are ignored by `.gitignore`, and previously
tracked environment files were removed from Git tracking in the hygiene
cleanup (files remain on the local machine — `git rm --cached` only untracks).

If you pull the cleanup (or clone the repo) and the Python environment is
missing, recreate it from the pinned dependency specification:

**1. Create the venv** (from the repository root, in PowerShell):

```powershell
python -m venv .venv
```

**2. Install the pinned analysis dependencies:**

```powershell
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r analysis\requirements.lock.txt
```

**3. Verify the install:**

```powershell
.\.venv\Scripts\python.exe -c "import igraph, texttable; print(igraph.__version__)"
# expected: 0.11.9
```

**4. Use the venv's interpreter for all analysis commands** (it is the one the
documentation and `scripts/Complete-Stage5.ps1` preflight expect):

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s analysis\tests
.\.venv\Scripts\python.exe -m analysis.verify_protocol
```

Notes:

- `analysis\requirements.lock.txt` is the authoritative pin:
  `igraph==0.11.9`, `texttable==1.7.6`. A fresh install from this file
  reproduces exactly the pinned versions (verified during the cleanup).
- `analysis\requirements.txt` contains the runtime-only pin (`igraph==0.11.9`)
  for environments that do not need the reporting tables; the lock file is
  recommended for full reproduction.
- Any standard venv location works; the tools only require a Python 3.12
  interpreter with the pinned packages importable. Point `Complete-Stage5.ps1`
  at your interpreter with `-PythonExecutable` if you keep the venv elsewhere.
- The .NET side (Stages 1–2 extractor, C# tests) is unaffected by this cleanup
  and is restored from the .NET SDK / NuGet restore, not from the venv.

## Stage 6 synthetic replay and locks

Use [Windows verification](stage6-local-verification.md) for the exact commands. Select fresh output roots. Cross-check the protocol hash, compiled document hashes and revision before comparing derived records. The selection stream uses one dedicated Python Random instance with seed 13013. The presentation shuffle uses a separate, explicitly supplied seed. Never transfer the private mapping with the review tree.

A snapshot returns the SHA-256 of `lock.json`. Retain this digest outside the snapshot. `verify_lock` checks the digest, revision, record type and all payload hashes. Preserve every version and use a new path for any revision. File hashes detect edits provided the independent digest is trusted. Reviewer instructions and original decisions remain separate from resolutions.

The synthetic run manifest records runtime, software versions, repository revision, protocol fingerprint, fixture hash and report hashes. Compare report, observation CSV and summary bytes across runs. Runtime and machine-specific manifest fields can differ. For the EF fixture compare all five deterministic Stage 4 files. Never equate repeatability with empirical validation.
