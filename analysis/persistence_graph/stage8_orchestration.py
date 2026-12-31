"""Stage 8 synthetic orchestration, evidence packages, validation and replay.

Executes the complete rehearsal pipeline (sealed input -> extraction ->
graph construction -> Leiden partitioning -> diagnostics -> size controls ->
descriptive aggregation -> hashed evidence package) on the frozen fictional
fixture only. Formal execution has no entry point here: :func:`formal` refuses
with the full Stage 8 gate reasons.

Package layout (all files create-only, canonical UTF-8 JSON, SHA-256 manifest):
    inputs/snapshot.json, inputs/plan.json, inputs/lock.json
    runs/<dev-S8-...>/attempt.json
    ledger.csv, ledger.json
    stage8-summary.json, stage8-summary.md
    evaluation-manifest.json
"""

from __future__ import annotations

import csv
import io
import json
import os
import subprocess
import sys
from pathlib import Path

from .robustness import controls
from .review_lock import seal, verify_lock
from .rescoring import Partition, omissions
from .stage6_cases import fingerprint_file
from .stage6_reporting import SYNTHETIC_BANNER, environment_details, hash_tree
from .stage7_inputs import CASE, REVISION, SCHEMA as FIXTURE_SCHEMA, digest, encode, fixture
from .stage8_cases import FormalExecutionBlocked, stage8_formal_gate
from .stage8_ledger import (
    LEDGER_COLUMNS,
    resume_state,
    synthetic_plan,
    validate_synthetic_plan,
    write_ledger_csv,
)
from .stage8_pipeline import (
    Stage8Snapshot,
    synthetic_extraction,
    synthetic_graphs,
    synthetic_partition,
)
from .stage8_statistics import aggregate

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL = "72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8"
SCHEMA = "persistencegraph.stage8.synthetic/1"
MANIFEST = "evaluation-manifest.json"
MODES = ("preflight", "readiness", "plan", "synthetic-test", "resume",
         "validate", "replay", "report", "formal")
PACKAGE_FILES = frozenset({
    "inputs", "runs", "ledger.csv", "ledger.json",
    "stage8-summary.json", "stage8-summary.md", MANIFEST,
})
INPUT_FILES = frozenset({"snapshot.json", "lock.json", "plan.json"})
PRIMARY = ("G0", "G1", "G2")
CONTROL_METRICS = ("split_rate", "crossing_rate", "separation_rate", "mixing_rate")


def identity(gate: dict) -> dict:
    """Version-bound identity for the synthetic fixture; no empirical approval."""
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    runtime = environment_details()
    if (
        gate["protocol_fingerprint"] != PROTOCOL
        or not gate["protocol_status"]
        or not gate["protocol_status"].startswith("DRAFT")
        or runtime["igraph_version"] != "0.11.9"
    ):
        raise ValueError("unexpected protocol or runtime for the Stage 8 synthetic fixture")
    sources = sorted({
        *(ROOT / "analysis" / "persistence_graph").glob("*.py"),
        ROOT / "analysis" / "stage8.py",
    })
    return {
        "schema": SCHEMA,
        "case": CASE,
        "source_revision": REVISION,
        "framework_revision": revision,
        "code_sha256": digest({p.name: fingerprint_file(p) for p in sources}),
        "protocol": PROTOCOL,
        "protocol_status": gate["protocol_status"],
        "synthetic": True,
        "approval": "none",
        "runtime": {k: v for k, v in runtime.items() if k not in ("platform", "python_executable")},
    }


def isolated(path) -> Path:
    """Refuse repository, protected research trees and linked destinations."""
    target = Path(path).absolute()
    reserved = {
        "artifacts", "protocol", "pilot", "manual-review", "review", "backups",
        "formal", "mymeetings", "jellyfin", "todo", ".git", ".venv", "research",
        "stage5", "stage6", "stage7", "stage8",
    }
    for p in (target, *target.parents):
        if (
            p.is_symlink()
            or getattr(p, "is_junction", lambda: False)()
            or p.name.rstrip(" .").casefold() in reserved
        ):
            raise ValueError("protected location or linked path")
    target = target.resolve()
    if target.is_relative_to(ROOT) or any(p.rstrip(" .").casefold() in reserved for p in target.parts):
        raise ValueError("use a new isolated path outside the repository and research trees")
    return target


def _assert_safe_tree(root: Path, manifest: dict) -> None:
    for path in root.rglob("*"):
        if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
            raise ValueError("unexpected evidence alias")
        if path.is_file() and path.stat().st_nlink != 1:
            raise ValueError("hard-linked evidence file")
    expected = set(manifest["hashes"]) | {MANIFEST}
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    if actual != expected:
        raise ValueError("unexpected evidence file set")


def execute_attempt(snapshot: Stage8Snapshot, extraction: dict, graphs: dict,
                    plan_row: dict, ident: dict) -> dict:
    """Deterministic single attempt; depends only on the sealed snapshot and plan row."""
    row = synthetic_partition(
        snapshot, extraction, graphs, plan_row["graph"], plan_row["seed"],
        plan_row["attempt"], plan_row["case_code"],
    )
    row.update({
        "formula": plan_row["formula"],
        "synthetic_case_name": plan_row["synthetic_case_name"],
        "schema": SCHEMA,
        "identity_sha256": digest(ident),
        "omissions": [],
        "randomized": [],
    })
    if row["status"] != "success":
        return row
    nodes = list(extraction["inputs"].class_ids)
    rule = row["scoring_rule"]
    writers = {c: sorted(v) for c, v in extraction["inputs"].writers[rule].items()}
    writers_by_entity: dict[str, list[str]] = {}
    for class_id, entities in sorted(writers.items()):
        for entity in entities:
            writers_by_entity.setdefault(entity, []).append(class_id)
    partition = Partition(
        row["case"], row["revision"], row["config"], row["rule"],
        row["seed"], row["attempt"], tuple(nodes), tuple(row["membership"]),
    )
    row["omissions"] = omissions(partition, writers_by_entity)
    if row["graph"] in PRIMARY:
        controls_summary = controls(
            nodes, list(row["membership"]),
            case_code=row["case_code"], graph_index=int(row["graph"][1]),
            leiden_seed=row["seed"], labelled=extraction["labels"].labelled,
            structural_counts=graphs["structural_counts"], writers_by_entity=writers_by_entity,
            interpolation=snapshot.data["interpolation"],
        )
        for metric, summary in controls_summary.items():
            if summary["observed"] != row["metrics"][metric]:
                raise ValueError("size control observed metric differs from original")
            row["randomized"].append({"metric": metric, "control": summary})
    return row


def _ledger_csv_bytes(rows: list[dict]) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=LEDGER_COLUMNS, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({col: row.get(col, "") for col in LEDGER_COLUMNS})
    return output.getvalue().encode("utf-8")


def markdown(summary: dict, ident: dict) -> bytes:
    lines = [
        "# Stage 8 synthetic engineering verification",
        "",
        f"> **{SYNTHETIC_BANNER}**",
        "",
        f"Framework commit: {ident['framework_revision']}",
        f"Fictional fixture: {ident['case']} (revision {ident['source_revision']})",
        f"Code SHA-256: {ident['code_sha256']}",
        f"Protocol: {ident['protocol_status']} ({ident['protocol'][:12]}...)",
        "",
        "This package rehearses orchestration, evidence hashing, safe resumption and "
        "descriptive aggregation on a fictional ledger fixture. **No Todo, Jellyfin, "
        "pilot or human evidence is used, and no empirical findings are claimed.**",
        "",
        "## Attempts",
        "",
        f"Total planned: {summary['resume_state']['planned']}; "
        f"completed first successes: {summary['resume_state']['completed_count']}; "
        f"remaining: {summary['resume_state']['remaining_count']}.",
        "",
        "| Status | Count |",
        "|---|---|",
    ]
    for status, count in sorted(summary["status_counts"].items()):
        lines.append(f"| {status} | {count} |")
    lines += [
        "",
        f"Maximum `G2 - G1 = 0.25*(Q - P)` deviation: {summary['identity_max_deviation']:.3g} (tolerance 1e-12).",
        f"Percentile interpolation: {summary['interpolation']} (declared synthetic choice; approval pending).",
        f"Site matching policy: {summary['matching_policy']} (synthetic; D7 pending).",
        "",
        "## Median rates by configuration (fictional fixture)",
        "",
        "| Configuration | Crossing | Writer split | Largest share | Separation | Mixing |",
        "|---|---|---|---|---|---|",
    ]
    per_config = summary["descriptive"]["per_config"]
    for key in sorted(per_config):
        if not key.startswith("A|"):
            continue
        metrics = per_config[key]["metrics"]
        values = [metrics[m]["median"] for m in
                  ("crossing_rate", "split_rate", "largest_share", "separation_rate", "mixing_rate")]
        lines.append("| " + " | ".join(
            [key.split("|", 1)[1]] + ["unavailable" if v is None else f"{v:.5g}" for v in values]
        ) + " |")
    lines += [
        "",
        "Writer separation is an optimization-related measure and does not by itself "
        "demonstrate architectural improvement. Formal execution remains blocked by "
        "protocol status, pending researcher decisions and absent authorization.",
        "",
    ]
    return ("\n".join(lines)).encode("utf-8")


def _write_package(dest: Path, ident: dict, snapshot: Stage8Snapshot, lock: str,
                   plan: list[dict], rows: list[dict], prior_runs: dict[str, bytes] | None = None) -> str:
    """Write a complete or interrupted package; prior attempt bytes are preserved verbatim."""
    extraction = synthetic_extraction(snapshot)
    graphs = synthetic_graphs(snapshot, extraction)
    state = resume_state(plan, rows)
    summary = aggregate(snapshot, extraction, graphs, rows)
    summary["resume_state"] = state
    summary["fixture_schema"] = FIXTURE_SCHEMA

    def put(relative: str, payload: bytes) -> None:
        target = dest / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as handle:
            handle.write(payload)

    for row in rows:
        rid = row["run_id"]
        if prior_runs and rid in prior_runs:
            put(f"runs/{rid}/attempt.json", prior_runs[rid])
        else:
            put(f"runs/{rid}/attempt.json", encode(row))
    put("ledger.csv", _ledger_csv_bytes(rows))
    put("ledger.json", encode(rows))
    put("stage8-summary.json", encode(summary))
    put("stage8-summary.md", markdown(summary, ident))
    manifest = {
        "identity": ident,
        "schema": SCHEMA,
        "banner": SYNTHETIC_BANNER,
        "lock": lock,
        "inputs_hash": snapshot.digest,
        "hashes": hash_tree(dest),
        "counts": state["attempt_counts"],
        "resume_state": state["status"],
    }
    put(MANIFEST, encode(manifest))
    return fingerprint_file(dest / MANIFEST)


def _prepare_snapshot(ident: dict, dest: Path, plan: list[dict]) -> tuple[Stage8Snapshot, str]:
    snapshot = Stage8Snapshot(ident, PROTOCOL)
    if (dest / "inputs").exists():
        raise FileExistsError("input directory already exists")
    lock = seal(dest / "inputs", ident["framework_revision"], "stage8-synthetic", {
        "snapshot.json": snapshot.bytes,
        "plan.json": encode(plan),
    })
    verify_lock(dest / "inputs", lock, ident["framework_revision"], "stage8-synthetic")
    return snapshot, lock


def run_synthetic_test(output, ident: dict, *, max_attempts: int | None = None) -> dict:
    """Execute a full or deliberately interrupted synthetic rehearsal."""
    dest = isolated(output)
    if dest.exists():
        raise FileExistsError("output already exists")
    plan = synthetic_plan()
    if not validate_synthetic_plan(plan)["valid"]:
        raise ValueError("invalid synthetic plan")
    if max_attempts is not None and (
        isinstance(max_attempts, bool) or type(max_attempts) is not int
        or not 0 <= max_attempts <= len(plan)
    ):
        raise ValueError("max_attempts must be an integer in 0..140")
    snapshot = Stage8Snapshot(ident, PROTOCOL)
    extraction = synthetic_extraction(snapshot)
    graphs = synthetic_graphs(snapshot, extraction)
    dest.mkdir(parents=True, exist_ok=False)
    _, lock = _prepare_snapshot(ident, dest, plan)
    selected = plan if max_attempts is None else plan[:max_attempts]
    rows = [execute_attempt(snapshot, extraction, graphs, row, ident) for row in selected]
    manifest_hash = _write_package(dest, ident, snapshot, lock, plan, rows)
    state = resume_state(plan, rows)
    return {
        "status": state["status"] if max_attempts is not None else "SYNTHETIC",
        "manifest": manifest_hash,
        "attempts": len(rows),
        "completed": state["completed_count"],
        "remaining": state["remaining_count"],
        "files": len(hash_tree(dest)),
    }


def validate_package(root, ident: dict) -> tuple[str, dict]:
    """Read-only verification of a synthetic Stage 8 package."""
    root = isolated(root)
    if set(p.name for p in root.iterdir()) != PACKAGE_FILES:
        raise ValueError("unexpected Stage 8 package contents")
    for folder, expected in ((root / "inputs", INPUT_FILES),):
        if {p.name for p in folder.iterdir()} != expected:
            raise ValueError("unexpected Stage 8 input contents")
    manifest = json.loads((root / MANIFEST).read_bytes())
    if manifest["identity"] != ident or manifest["schema"] != SCHEMA:
        raise ValueError("incompatible Stage 8 version or provenance")
    expected_snapshot = encode(fixture(ident))
    if (root / "inputs" / "snapshot.json").read_bytes() != expected_snapshot:
        raise ValueError("snapshot differs from the built-in fictional fixture")
    plan = synthetic_plan()
    if (root / "inputs" / "plan.json").read_bytes() != encode(plan):
        raise ValueError("sealed plan differs from the approved synthetic plan")
    verify_lock(root / "inputs", manifest["lock"], ident["framework_revision"], "stage8-synthetic")
    hashes = hash_tree(root)
    manifest_hash = hashes.pop(MANIFEST)
    if hashes != manifest["hashes"] or manifest["inputs_hash"] != digest(fixture(ident)):
        raise ValueError("evidence hash mismatch")
    _assert_safe_tree(root, manifest)
    rows = json.loads((root / "ledger.json").read_bytes())
    if (root / "ledger.json").read_bytes() != encode(rows):
        raise ValueError("non-canonical ledger encoding")
    if (root / "ledger.csv").read_bytes() != _ledger_csv_bytes(rows):
        raise ValueError("ledger CSV disagrees with ledger JSON")
    state = resume_state(plan, rows)
    if (
        state["status"] != manifest["resume_state"]
        or manifest["counts"] != state["attempt_counts"]
        or len(rows) > len(plan)
    ):
        raise ValueError("manifest disagrees with ledger state")
    run_dirs = {p.name for p in (root / "runs").iterdir()}
    expected_dirs = {row["run_id"] for row in rows}
    if run_dirs != expected_dirs or len(run_dirs) != len(rows):
        raise ValueError("attempt directories disagree with ledger")
    for row in rows:
        attempt_path = root / "runs" / row["run_id"] / "attempt.json"
        if {p.name for p in attempt_path.parent.iterdir()} != {"attempt.json"}:
            raise ValueError("unexpected attempt artifact")
        if attempt_path.read_bytes() != encode(row):
            raise ValueError("attempt artifact differs from ledger")
        if row["status"] == "success":
            partition = Partition(
                row["case"], row["revision"], row["graph"], row["rule"],
                row["seed"], row["attempt"], tuple(fixture(ident)["frame"]["class_ids"]),
                tuple(row["membership"]),
            )
            if partition.fingerprint != row["membership_hash"]:
                raise ValueError("membership hash mismatch")
    summary = json.loads((root / "stage8-summary.json").read_bytes())
    if (
        (root / "stage8-summary.json").read_bytes() != encode(summary)
        or summary["banner"] != SYNTHETIC_BANNER
        or summary["ledger_sha256"] != digest(rows)
        or summary["resume_state"] != state
        or summary["attempts"] != len(rows)
    ):
        raise ValueError("inconsistent or non-canonical summary")
    return manifest_hash, state


def resume_package(original, output, ident: dict, *, max_attempts: int | None = None) -> dict:
    """Continue an interrupted package into a brand-new directory."""
    source = isolated(original)
    dest = isolated(output)
    original_hash, state = validate_package(source, ident)
    if dest.exists():
        raise FileExistsError("output already exists")
    if max_attempts is not None and (
        isinstance(max_attempts, bool) or type(max_attempts) is not int or max_attempts < 0
    ):
        raise ValueError("max_attempts must be a non-negative integer")
    plan = synthetic_plan()
    prior_rows = json.loads((source / "ledger.json").read_bytes())
    remaining = state["remaining"] if max_attempts is None else state["remaining"][:max_attempts]
    prior_runs = {
        row["run_id"]: (source / "runs" / row["run_id"] / "attempt.json").read_bytes()
        for row in prior_rows
    }
    snapshot = Stage8Snapshot(ident, PROTOCOL)
    extraction = synthetic_extraction(snapshot)
    graphs = synthetic_graphs(snapshot, extraction)
    new_rows = [execute_attempt(snapshot, extraction, graphs, row, ident) for row in remaining]
    rows = prior_rows + new_rows
    dest.mkdir(parents=True, exist_ok=False)
    lock = fingerprint_file(source / "inputs" / "lock.json")
    # Verify the sealed inputs copied verbatim rather than regenerating them.
    for name in ("snapshot.json", "plan.json", "lock.json"):
        dest_input = dest / "inputs" / name
        dest_input.parent.mkdir(parents=True, exist_ok=True)
        with dest_input.open("xb") as handle:
            handle.write((source / "inputs" / name).read_bytes())
    verify_lock(dest / "inputs", lock, ident["framework_revision"], "stage8-synthetic")
    manifest_hash = _write_package(dest, ident, snapshot, lock, plan, rows, prior_runs=prior_runs)
    observed, observed_state = validate_package(dest, ident)
    if observed != manifest_hash:
        raise ValueError("manifest changed during resumption")
    return {
        "status": observed_state["status"],
        "manifest": observed,
        "resumed_from": original_hash,
        "executed": len(new_rows),
        "completed": observed_state["completed_count"],
        "remaining": observed_state["remaining_count"],
        "files": len(hash_tree(dest)),
    }


def replay_package(original, output, ident: dict) -> dict:
    """Fresh-process byte-identity check with randomized hash seed."""
    expected, state = validate_package(original, ident)
    if state["status"] != "COMPLETE":
        raise ValueError("replay requires a complete synthetic package")
    dest = isolated(output)
    if dest.exists():
        raise FileExistsError("output already exists")
    subprocess.run(
        [sys.executable, "-m", "analysis.stage8", "synthetic-test", "--output", str(dest)],
        cwd=ROOT, check=True, capture_output=True, text=True,
        env=dict(os.environ, PYTHONHASHSEED="random"),
    )
    observed, _ = validate_package(dest, ident)
    if expected != observed or validate_package(original, ident)[0] != expected:
        raise ValueError("fresh-process replay differs")
    return {"status": "IDENTICAL", "manifest": observed, "files": len(hash_tree(dest))}


def formal(protocol_dir: Path = ROOT / "protocol") -> dict:
    """Formal entry point: unconditional refusal with all blocking reasons."""
    gate = stage8_formal_gate(protocol_dir)
    raise FormalExecutionBlocked("Stage 8 formal execution blocked. " + " / ".join(gate["blocking_reasons"]))
