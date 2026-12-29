"""Stage 7 commands. No user-supplied case or observation can enter scoring."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from .persistence_graph.rescoring import CONFIGS, Partition
from .persistence_graph.review_lock import seal, verify_lock
from .persistence_graph.stage6_cases import fingerprint_file, formal_execution_gate
from .persistence_graph.stage6_reporting import environment_details, hash_tree
from .persistence_graph.stage7_evaluation import evaluate
from .persistence_graph.stage7_inputs import (
    CASE,
    REVISION,
    SCHEMA,
    digest,
    encode,
    fixture,
    load_fixture,
)
from .persistence_graph.stage7_reporting import export

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = "72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8"
MODES = ("preflight", "plan", "synthetic-test", "validate", "replay", "readiness", "formal")
MANIFEST = "evaluation-manifest.json"


def readiness(protocol):
    gate = formal_execution_gate(protocol)
    gate["blocking_reasons"] += [
        "No trusted formal sampling and reference snapshots",
        "D7 and reviewer presentation seed unapproved",
        "Percentile interpolation pending",
        "No empirical scoring adapter enabled",
    ]
    return dict(gate, formal_execution_allowed=False, status="BLOCKED_BY_PROTOCOL")


def identity(gate):
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    runtime = environment_details()
    if (
        gate["protocol_fingerprint"] != PROTOCOL
        or not gate["protocol_status"]
        or not gate["protocol_status"].startswith("DRAFT")
        or runtime["igraph_version"] != "0.11.9"
    ):
        raise ValueError("unexpected protocol or runtime for fixture version")
    sources = [Path(__file__), *sorted((ROOT / "analysis" / "persistence_graph").glob("*.py"))]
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


def isolated(path):
    target = Path(path).absolute()
    reserved = {
        "artifacts",
        "protocol",
        "pilot",
        "manual-review",
        "review",
        "backups",
        "formal",
        "mymeetings",
        "jellyfin",
        "todo",
        ".git",
        ".venv",
        "research",
        "stage5",
        "stage6",
    }
    for p in (target, *target.parents):
        if p.is_symlink() or getattr(p, "is_junction", lambda: False)() or p.name.rstrip(" .").casefold() in reserved:
            raise ValueError("protected location or linked path")
    target = target.resolve()
    if target.is_relative_to(ROOT) or any(p.rstrip(" .").casefold() in reserved for p in target.parts):
        raise ValueError("use a new isolated path outside the repository and research trees")
    return target


def validate(root, meta):
    root = isolated(root)
    # Constrain traversal and reject link aliases before opening any payload.
    allowed = {
        MANIFEST,
        "stage7-summary.md",
        "stage7-summary.json",
        "evaluation-diagnostics.jsonl",
        "category-accuracy.csv",
        "weighted-estimates.csv",
        "file-level-accuracy.csv",
        "writer-recovery.csv",
        "writer-pair-recovery.csv",
        "writer-set-recovery.csv",
        "architectural-validity.csv",
        "fixed-partition-rescoring.csv",
        "randomized-comparison.csv",
        "writer-pair-frequency.csv",
        "rebuilt-comparison.csv",
        "robustness-summary.csv",
        "matched-seed-statistics.csv",
        "inputs",
    }
    for folder, expected in ((root, allowed), (root / "inputs", {"fixture.json", "lock.json"})):
        if {p.name for p in folder.iterdir()} != expected:
            raise ValueError("unexpected synthetic package contents")
        for p in folder.iterdir():
            if (
                p.is_symlink()
                or getattr(p, "is_junction", lambda: False)()
                or (p.name != "inputs" and (not p.is_file() or p.stat().st_nlink != 1))
            ):
                raise ValueError("unexpected evidence alias")
    manifest = json.loads((root / MANIFEST).read_bytes())
    if manifest["identity"] != meta:
        raise ValueError("incompatible version or provenance")
    expected_data = fixture(meta)
    if (root / "inputs" / "fixture.json").read_bytes() != encode(expected_data):
        raise ValueError("input differs from built-in synthetic fixture")
    verify_lock(root / "inputs", manifest["lock"], REVISION, "synthetic")
    load_fixture(expected_data, meta)
    hashes = hash_tree(root)
    manifest_hash = hashes.pop(MANIFEST)
    if hashes != manifest["hashes"] or manifest["inputs_hash"] != digest(expected_data):
        raise ValueError("evidence hash mismatch")
    result = json.loads((root / "stage7-summary.json").read_bytes())
    if (
        result["identity"] != meta
        or result["inputs_hash"] != digest(expected_data)
        or encode(result) != (root / "stage7-summary.json").read_bytes()
        or manifest["counts"] != {k: len(result[k]) for k in ("ledger", "rescoring", "randomized", "rebuilt")}
        or len(result["ledger"]) != 70
        or any(r["status"] != "success" for r in result["ledger"])
    ):
        raise ValueError("inconsistent or unsuccessful synthetic run")
    nodes = tuple(expected_data["frame"]["class_ids"])
    expected_keys = {(cfg, seed) for cfg in CONFIGS for seed in range(1, 11)}
    seen = {}
    for row in result["ledger"]:
        key = row["config"], row["seed"]
        partition = Partition(
            row["case"],
            row["revision"],
            row["config"],
            row["rule"],
            row["seed"],
            row["attempt"],
            nodes,
            tuple(row["membership"]),
        )
        if (
            row["case"] != CASE
            or row["revision"] != REVISION
            or row["attempt"] != 1
            or partition.fingerprint != row["membership_hash"]
        ):
            raise ValueError("membership or version mismatch")
        seen[key] = partition.fingerprint
    if set(seen) != expected_keys:
        raise ValueError("missing matched attempt")
    for row in result["rescoring"]:
        if (
            row["original_hash"] != row["verified_hash"]
            or row["original_hash"] != seen[row["config"], row["seed"]]
        ):
            raise ValueError("inconsistent fixed-partition evidence")
    return manifest_hash


def run(mode, output=None, source=None):
    gate = readiness(ROOT / "protocol")
    if mode == "formal":
        raise PermissionError("Formal scoring blocked. " + " / ".join(gate["blocking_reasons"]))
    if mode not in MODES or (mode in ("validate", "replay")) != bool(source):
        raise ValueError("input is required only for validate and replay")
    if mode == "validate" and output:
        raise ValueError("validation is read-only")
    meta = identity(gate)
    if mode == "validate":
        return {"status": "VALID", "manifest": validate(source, meta)}
    if not output and mode in ("synthetic-test", "replay"):
        raise ValueError("fresh output directory required")
    dest = isolated(output) if output else None
    if dest and dest.exists():
        raise FileExistsError("output already exists")
    if mode == "replay":
        original = isolated(source)
        if dest.is_relative_to(original):
            raise ValueError("replay must be separate")
        expected = validate(original, meta)
        subprocess.run(
            [sys.executable, "-m", "analysis.stage7", "synthetic-test", "--output", str(dest)],
            cwd=ROOT,
            check=True,
            env=dict(os.environ, PYTHONHASHSEED="random"),
        )
        observed = validate(dest, meta)
        if expected != observed or validate(original, meta) != expected:
            raise ValueError("fresh-process replay differs")
        return {"status": "IDENTICAL", "manifest": observed, "files": len(hash_tree(dest))}
    if mode == "synthetic-test":
        dest.mkdir(parents=True, exist_ok=False)
        lock = seal(dest / "inputs", REVISION, "synthetic", {"fixture.json": encode(fixture(meta))})
        verify_lock(dest / "inputs", lock, REVISION, "synthetic")
        data = json.loads((dest / "inputs" / "fixture.json").read_bytes())
        result = evaluate(data, meta)
        manifest = export(dest, result, lock)
        if validate(dest, meta) != manifest:
            raise ValueError("manifest changed")
        return {
            "status": "SYNTHETIC",
            "manifest": manifest,
            "attempts": len(result["ledger"]),
            "controlled_partitions": len(result["randomized"]) // 4,
            "files": len(hash_tree(dest)),
        }
    report = {"mode": mode, "identity": meta, "gate": gate, "measurements": 0}
    if mode == "plan":
        report["steps"] = [
            "verify isolated synthetic input",
            "score sites and reviewed writers",
            "freeze G0 groups",
            "seven configurations x ten seeds",
            "fixed and rebuilt comparisons",
            "30 primary controls x 1000",
            "paired summaries",
            "fresh-process replay",
        ]
    if dest:
        dest.mkdir(parents=True, exist_ok=False)
        with (dest / (mode + ".json")).open("xb") as handle:
            handle.write(encode(report))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("mode", choices=MODES)
    parser.add_argument("--input", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(run(args.mode, args.output, args.input), sort_keys=True, allow_nan=False))
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Stage 7 refused or failed: {exc}\n")


if __name__ == "__main__":
    main()
