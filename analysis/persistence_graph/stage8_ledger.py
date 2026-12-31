"""Stage 8 synthetic experiment plan, ledger and safe-resume computation.

The formal Table C11 plan (140 attempts, ``A01-SG0-01`` ... ``B10-EG2-01``)
lives in :mod:`experiment_plan` and remains a dry-run plan only. This module
defines the SEPARATE synthetic rehearsal ledger used to exercise orchestration,
interruption and resumption on a fictional fixture. Synthetic run IDs always
carry the ``dev-S8-`` prefix so they can never be mistaken for formal IDs.

Resume is a pure, read-only function over a ledger. It enforces:
- contiguous attempt numbering per planned slot;
- first successful attempt wins (Proposal Section 4.9);
- failures and unavailable attempts stay open for a numbered retry;
- unknown or inconsistent ledger rows are rejected, never silently ignored.
"""

from __future__ import annotations

import csv
import io
from pathlib import Path

from .experiment_plan import CONFIGURATION_MATRIX
from .rescoring import CONFIGS

LEDGER_COLUMNS = [
    "run_id", "case_code", "synthetic_case_name", "seed", "rule", "graph",
    "attempt", "formula", "status", "reason", "extraction_sha256",
    "graph_sha256", "membership_hash", "modularity", "communities",
    "split_rate", "crossing_rate", "writer_separation_rate", "largest_share",
    "separation_rate", "mixing_rate",
]
VALID_TERMINAL_STATUSES = frozenset({"success", "failure", "unavailable"})
SYNTHETIC_CASES = {"A": "FictionalTodoLedger", "B": "FictionalMediaLedger"}
FORMULAS = {(r, g if r == "T" else f"E-{g}"): formula for r, g, formula in CONFIGURATION_MATRIX}
FORMULAS[("S", "G0")] = "G0 = S"
CONFIG_ORDER = tuple(CONFIGS)


def synthetic_run_id(case_code: str, config: str, seed: int, attempt: int = 1) -> str:
    if case_code not in SYNTHETIC_CASES:
        raise ValueError(f"unknown synthetic case code {case_code!r}")
    if config not in CONFIGS:
        raise ValueError(f"unknown configuration {config!r}")
    if type(seed) is not int or not 1 <= seed <= 10:
        raise ValueError(f"seed must be an integer in 1..10, got {seed!r}")
    if isinstance(attempt, bool) or type(attempt) is not int or attempt < 1:
        raise ValueError(f"attempt must be a positive integer, got {attempt!r}")
    return f"dev-S8-{case_code}{seed:02d}-{config}-{attempt:02d}"


def synthetic_plan() -> list[dict]:
    """Deterministic 140-row synthetic rehearsal plan (2 fictional cases x 70)."""
    rows: list[dict] = []
    for case_code, case_name in SYNTHETIC_CASES.items():
        for seed in range(1, 11):
            for config in CONFIG_ORDER:
                rule = CONFIGS[config]
                rows.append({
                    "run_id": synthetic_run_id(case_code, config, seed, 1),
                    "case_code": case_code,
                    "synthetic_case_name": case_name,
                    "seed": seed,
                    "rule": rule,
                    "graph": config,
                    "attempt": 1,
                    "formula": FORMULAS[(rule, config)],
                    "status": "planned",
                    "reason": "",
                })
    return rows


def validate_synthetic_plan(rows: list[dict]) -> dict:
    issues: list[str] = []
    expected = synthetic_plan()
    if rows != expected:
        issues.append("synthetic plan disagrees with the approved 140-attempt rehearsal matrix")
    return {"valid": not issues, "issues": issues, "rows": len(rows)}


def _slot(run_id: str) -> tuple[str, str]:
    if not run_id.startswith("dev-S8-"):
        raise ValueError(f"not a synthetic Stage 8 run ID: {run_id!r}")
    parts = run_id[len("dev-S8-"):].rsplit("-", 1)
    if len(parts) != 2 or not parts[1].isdigit():
        raise ValueError(f"invalid synthetic Stage 8 run ID: {run_id!r}")
    return parts[0], parts[1]


def resume_state(plan_rows: list[dict], ledger_rows: list[dict]) -> dict:
    """Pure safe-resume calculation over a synthetic Stage 8 ledger.

    Raises ValueError on invalid ledger rows, duplicate attempts, mismatched
    identities or non-contiguous attempt numbering. The first success per
    (synthetic case, seed, rule, graph) is the completed attempt.
    """
    if not validate_synthetic_plan(plan_rows)["valid"]:
        raise ValueError("invalid base synthetic plan")
    index = {_slot(row["run_id"])[0]: row for row in plan_rows}
    if len(index) != len(plan_rows):
        raise ValueError("duplicate synthetic plan slot")
    attempts: dict[str, dict[int, dict]] = {key: {} for key in index}
    for row in ledger_rows:
        if not isinstance(row, dict) or not isinstance(row.get("run_id"), str):
            raise ValueError("invalid ledger row")
        slot, suffix = _slot(row["run_id"])
        if slot not in index:
            raise ValueError(f"unknown ledger run ID outside the synthetic plan: {row['run_id']}")
        base = index[slot]
        if not suffix.isdigit() or suffix != f"{int(suffix):02d}":
            raise ValueError(f"invalid attempt suffix in {row['run_id']}")
        number = int(suffix)
        if number < 1 or number in attempts[slot]:
            raise ValueError(f"duplicate or invalid attempt in {row['run_id']}")
        if row.get("attempt", number) != number:
            raise ValueError(f"attempt number disagrees with run ID: {row['run_id']}")
        for key in ("case_code", "synthetic_case_name", "seed", "rule", "graph", "formula"):
            if row.get(key, base[key]) != base[key]:
                raise ValueError(f"ledger identity mismatch for {row['run_id']} ({key})")
        status = row.get("status")
        if status not in VALID_TERMINAL_STATUSES:
            raise ValueError(f"invalid ledger status for {row['run_id']}: {status!r}")
        if status != "success" and not row.get("reason"):
            raise ValueError(f"non-success attempt lacks a reason: {row['run_id']}")
        attempts[slot][number] = row
    completed, remaining, next_attempts = [], [], []
    for slot, base in index.items():
        entries = attempts[slot]
        if sorted(entries) != list(range(1, len(entries) + 1)):
            raise ValueError(f"missing earlier attempt number for {slot}")
        successes = sorted(n for n, row in entries.items() if row["status"] == "success")
        if successes:
            completed.append(entries[successes[0]]["run_id"])
            continue
        number = len(entries) + 1
        next_row = dict(base, attempt=number,
                        run_id=f"dev-S8-{slot}-{number:02d}", status="planned", reason="")
        remaining.append(dict(base, attempt=number,
                              run_id=f"dev-S8-{slot}-{number:02d}", status="planned", reason=""))
        next_attempts.append(next_row)
    return {
        "planned": len(plan_rows),
        "completed_first_success": sorted(completed),
        "completed_count": len(completed),
        "remaining": remaining,
        "remaining_count": len(remaining),
        "next_attempts": next_attempts,
        "status": "COMPLETE" if not remaining else "INTERRUPTED",
        "attempt_counts": {
            s: sum(row["status"] == s for entries in attempts.values() for row in entries.values())
            for s in VALID_TERMINAL_STATUSES
        },
        "ledger_rows": len(ledger_rows),
    }


def ledger_csv_bytes(rows: list[dict]) -> bytes:
    """Project nested attempt records to the fixed CSV schema, retaining zero rates."""
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=LEDGER_COLUMNS, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        metrics = row.get("metrics") or {}
        fields = {col: row.get(col, "") for col in LEDGER_COLUMNS}
        fields["graph_sha256"] = row.get("graph_hash", fields["graph_sha256"])
        for name in ("split_rate", "crossing_rate", "largest_share", "separation_rate", "mixing_rate"):
            fields[name] = metrics.get(name, fields[name])
        # Section 4.9 defines writer separation as the eligible-entity split rate.
        fields["writer_separation_rate"] = metrics.get("split_rate", fields["writer_separation_rate"])
        writer.writerow(fields)
    return output.getvalue().encode("utf-8")


def write_ledger_csv(path: Path, rows: list[dict]) -> Path:
    path = Path(path)
    with path.open("xb") as handle:
        handle.write(ledger_csv_bytes(rows))
    return path
