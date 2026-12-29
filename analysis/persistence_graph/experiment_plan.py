"""Formal experiment orchestration: dry-run plan for the 140 planned attempts
(Stage 6, Proposal Table C1 / C11). Infrastructure only.

Matrix (exactly as approved): 2 cases (A=Todo, B=Jellyfin) x 7 configurations
x 10 Leiden seeds = 140 attempts. Per case: G0 shared (S) reused for both
rules, Rule T G1-G4, Rule E replay G1/G2 -> 70 attempts per case.

Run IDs follow Table C11: case letter + two-digit seed + '-' + rule/graph +
'-01' first attempt, e.g. ``A01-SG0-01``, ``B07-TG2-01``, ``A03-EG1-01``.
These are the FORMAL identifiers; synthetic development runs keep their
distinct ``dev-*`` identifiers (Stage 4 pipeline) and must never be entered
into this plan.

Dry-run only while the protocol is DRAFT: :func:`execute_formal_plan`
raises :class:`FormalExecutionBlocked` with the gate reasons and contains
no bypass. Safe resume is a pure function over an existing ledger: the
first successful attempt per (case, seed, rule, graph) is kept (Proposal:
"pair only successful attempts... use the first successful attempt"); a
failed/unavailable attempt stays open for a retry with a new attempt number.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from .protocol import compute_protocol_fingerprint
from .stage6_cases import (FormalExecutionBlocked, ensure_empty_output_dir, formal_execution_gate,
                           load_case_config, fingerprint_file)

# (rule, graph, formula) -- Proposal Table C1 / protocol/graph-configurations.json.
CONFIGURATION_MATRIX = (
    ("S", "G0", "G0 = S"),
    ("T", "G1", "G1 = 0.50S + 0.50P"),
    ("T", "G2", "G2 = 0.50S + 0.25P + 0.25Q"),
    ("T", "G3", "G3 = 0.75S + 0.125P + 0.125Q"),
    ("T", "G4", "G4 = 0.25S + 0.375P + 0.375Q"),
    ("E", "G1", "G1 = 0.50S + 0.50P (Rule E replay)"),
    ("E", "G2", "G2 = 0.50S + 0.25P + 0.25Q (Rule E replay)"),
)
CASE_CODES = ("A", "B")
SEEDS = tuple(range(1, 11))
PLAN_COLUMNS = ["run_id", "case_code", "seed", "rule", "graph", "attempt",
                "formula", "status", "split", "calls", "groups", "largest", "modules"]


def formal_run_id(case_code: str, seed: int, rule: str, graph: str, attempt: int = 1) -> str:
    if case_code not in CASE_CODES:
        raise ValueError(f"case_code must be one of {CASE_CODES}, got {case_code!r}")
    if type(seed) is not int or seed not in SEEDS:
        raise ValueError(f"seed must be in 1..10, got {seed!r}")
    if (rule, graph) not in {(r, g) for r, g, _f in CONFIGURATION_MATRIX}:
        raise ValueError(f"({rule!r}, {graph!r}) is not an approved (rule, graph) configuration")
    if isinstance(attempt, bool) or not isinstance(attempt, int) or attempt < 1:
        raise ValueError("attempt must be a positive integer")
    return f"{case_code}{seed:02d}-{rule}{graph}-{attempt:02d}"


def generate_plan(case_codes=CASE_CODES, seeds=SEEDS, attempt: int = 1) -> list[dict]:
    """The full dry-run plan (140 rows by default), in deterministic order:
    case, then seed, then the approved matrix order. Metric fields (split,
    calls, groups, largest, modules) are blank -- awaiting runs."""
    rows: list[dict] = []
    for case_code in case_codes:
        if case_code not in CASE_CODES:
            raise ValueError(f"unknown case code {case_code!r}")
        for seed in seeds:
            for rule, graph, formula in CONFIGURATION_MATRIX:
                rows.append({
                    "run_id": formal_run_id(case_code, seed, rule, graph, attempt),
                    "case_code": case_code, "seed": seed, "rule": rule, "graph": graph,
                    "attempt": attempt, "formula": formula, "status": "planned",
                    "split": "", "calls": "", "groups": "", "largest": "", "modules": "",
                })
    return rows


def validate_plan(rows: list[dict], *, expected_total: int = 140) -> dict:
    """Validates a plan: total, unique run IDs, complete case x seed x matrix
    coverage. Returns explicit issue lists (never silently passes)."""
    issues: list[str] = []
    if any(not isinstance(row, dict) or not isinstance(row.get("run_id"), str) for row in rows):
        return {"valid": False, "issues": ["invalid row or run ID"], "rows": len(rows)}
    expected_rows = generate_plan()
    if rows != expected_rows:
        issues.append("rows disagree with approved order, identities, formulas or blank fields")
    run_ids = [r.get("run_id", "") for r in rows]
    if len(rows) != expected_total:
        issues.append(f"plan has {len(rows)} rows, expected {expected_total}")
    duplicates = sorted({rid for rid in run_ids if run_ids.count(rid) > 1})
    if duplicates:
        issues.append(f"duplicate run IDs: {duplicates}")
    expected = {(c, s, r, g) for c in CASE_CODES for s in SEEDS
                for r, g, _f in CONFIGURATION_MATRIX}
    actual = {(r.get("case_code"), r.get("seed"), r.get("rule"), r.get("graph")) for r in rows
              if type(r.get("seed")) is int and all(isinstance(r.get(k), str) for k in ("case_code", "rule", "graph"))}
    missing = sorted(expected - actual)
    extra = sorted(actual - expected)
    if missing:
        issues.append(f"missing {len(missing)} planned attempts, e.g. {missing[:3]}")
    if extra:
        issues.append(f"unexpected attempts outside the approved matrix, e.g. {extra[:3]}")
    return {"valid": not issues, "issues": issues, "rows": len(rows)}


def resume_plan(plan_rows: list[dict], ledger_rows: list[dict]) -> dict:
    """Safe-resume calculation over an existing ledger (pure, read-only).

    Ledger rows carry at least run_id/status (status 'success' completes an
    attempt; the first success wins). Returns the still-open planned rows
    (never attempted, or failed/unavailable and awaiting a numbered retry),
    the completed first-success run IDs, and ledger IDs unknown to the plan.
    """
    if not validate_plan(plan_rows)["valid"]:
        raise ValueError("invalid base plan")
    index = {r["run_id"].rsplit("-", 1)[0]: r for r in plan_rows}
    attempts = {key: {} for key in index}
    unknown = []
    protocol, revisions = set(), {}
    for row in ledger_rows:
        rid = row["run_id"]
        key, _, suffix = rid.rpartition("-")
        if key not in index:
            unknown.append(rid)
            continue
        base = index[key]
        number = int(suffix)
        if (number < 1 or suffix != f"{number:02d}" or number in attempts[key]
                or row.get("attempt", number) != number
                or any(row.get(k, base[k]) != base[k] for k in ("case_code", "seed", "rule", "graph"))
                or row.get("status") not in {"success", "failure", "unavailable"}):
            raise ValueError(f"inconsistent or repeated attempt {rid}")
        protocol.add(row.get("protocol_fingerprint"))
        rev = row.get("revision")
        if revisions.setdefault(base["case_code"], rev) != rev or len(protocol) != 1:
            raise ValueError("mixed protocol or case revisions")
        attempts[key][number] = row
    completed, remaining, next_attempts = [], [], []
    for key, base in index.items():
        entries = attempts[key]
        if sorted(entries) != list(range(1, len(entries) + 1)):
            raise ValueError(f"missing earlier attempt for {key}")
        successes = [n for n, r in entries.items() if r["status"] == "success"]
        if successes:
            completed.append(entries[min(successes)]["run_id"])
            continue
        number = len(entries) + 1
        remaining.append(dict(base))
        next_attempts.append(dict(base, attempt=number, run_id=f"{key}-{number:02d}"))
    return {
        "planned": len(plan_rows), "completed_first_success": sorted(completed),
        "completed_count": len(completed), "remaining": remaining,
        "remaining_count": len(remaining), "next_attempts": next_attempts,
        "unknown_ledger_run_ids": sorted(set(unknown)),
        "ledger_consistent": not unknown, "ledger_rows": len(ledger_rows),
        "attempt_counts": {s: sum(row["status"] == s for entries in attempts.values() for row in entries.values())
                           for s in ("success", "failure", "unavailable")},
    }


def execution_gate_report(protocol_dir: Path) -> dict:
    """Gate report for the dry-run plan (formal execution remains blocked)."""
    gate = formal_execution_gate(protocol_dir)
    return {**gate, "planned_attempts": 140, "configurations_per_case": 7, "seeds": list(SEEDS)}


def execute_formal_plan(plan_rows: list[dict], protocol_dir: Path) -> dict:
    """Formal execution entry point: BLOCKED under a DRAFT/unapproved protocol.

    There is deliberately no override parameter. If a future frozen protocol
    passes the gate, this Stage 6 engineering entry point still refuses and
    directs to the Stage 4 partition pipeline under the frozen protocol --
    wiring formal execution is a separate, authorised step."""
    gate = formal_execution_gate(protocol_dir)
    if not gate["formal_execution_allowed"]:
        raise FormalExecutionBlocked(
            "Formal experiment execution is blocked: " + "; ".join(gate["blocking_reasons"]))
    raise RuntimeError(
        "Protocol gate passed, but the Stage 6 engineering entry point does not execute "
        "formal experiments. Run the authorised Stage 4 pipeline under the frozen protocol.")


def write_plan_outputs(rows: list[dict], output_dir: Path, *, overwrite: bool = False) -> list[Path]:
    """Writes experiment-plan.csv/.json into a fresh output directory."""
    output_dir = ensure_empty_output_dir(Path(output_dir), overwrite=overwrite)
    validation = validate_plan(rows)
    if not validation["valid"]:
        raise ValueError(f"refusing to write an invalid plan: {validation['issues']}")
    csv_path = output_dir / "experiment-plan.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=PLAN_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({col: row.get(col, "") for col in PLAN_COLUMNS})
    json_path = output_dir / "experiment-plan.json"
    metadata = {"rows": rows, "validation": validation, "dry_run": True,
                "case_revisions": {k: v["expected_commit"] for k, v in load_case_config().items()},
                "protocol_fingerprint": compute_protocol_fingerprint(Path(__file__).resolve().parents[2] / "protocol"),
                "csv_sha256": fingerprint_file(csv_path)}
    json_path.write_text(json.dumps(metadata, indent=2) + "\n",
                         encoding="utf-8")
    return [csv_path, json_path]
