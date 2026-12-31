"""Stage 8 engineering CLI (synthetic rehearsal only; formal execution blocked).

Safe modes:
  preflight                              read-only protocol, gate and case check
  readiness --output DIR                 engineering/research readiness report
  plan --output DIR                      140-attempt dry-run formal plan + synthetic plan
  synthetic-test --output DIR [--max-attempts N]
                                         isolated fictional-fixture rehearsal
  resume --input DIR --output DIR [--max-attempts N]
                                         safe interruption/resumption rehearsal
  validate --input DIR                   read-only evidence/ledger/hash verification
  replay --input DIR --output DIR        fresh-process byte-identity check
  report --input DIR --output DIR        thesis-ready CSV/JSON/Markdown/SVG export
  formal                                 always exits 1 with all blocking reasons

No mode acquires, compiles or analyzes Todo or Jellyfin. There is no bypass,
force flag or formal enablement switch.
"""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

from .persistence_graph import protocol as protocol_module
from .persistence_graph.experiment_plan import generate_plan, validate_plan, write_plan_outputs
from .persistence_graph.stage6_cases import FormalExecutionBlocked, load_case_config
from .persistence_graph.stage8_archive import archive_package, validate_archive
from .persistence_graph.stage8_cases import stage8_formal_gate
from .persistence_graph.stage8_ledger import synthetic_plan
from .persistence_graph.stage8_orchestration import (
    MANIFEST,
    MODES,
    PROTOCOL,
    ROOT,
    formal,
    identity,
    isolated,
    replay_package,
    resume_package,
    run_synthetic_test,
    validate_package,
)
from .persistence_graph.stage8_readiness import build_readiness, markdown_readiness
from .persistence_graph.stage8_export import export_thesis_bundle, validate_export
from .persistence_graph.stage7_inputs import encode

PROTOCOL_DIR = ROOT / "protocol"


def _cmd_preflight(args) -> dict:
    validation = protocol_module.validate_protocol(PROTOCOL_DIR)
    gate = stage8_formal_gate(PROTOCOL_DIR)
    cases = load_case_config()
    ident = identity(gate)
    return {
        "mode": "preflight",
        "protocol_valid": validation["valid"],
        "protocol_fingerprint": validation.get("fingerprint"),
        "protocol_status": validation.get("status"),
        "formal_execution_allowed": False,
        "blocking_reasons": gate["blocking_reasons"],
        "synthetic_identity": ident,
        "cases": {k: {"name": c["name"], "expected_commit": c["expected_commit"]}
                  for k, c in sorted(cases.items())},
    }


def _cmd_readiness(args) -> dict:
    report = build_readiness(PROTOCOL_DIR)
    dest = isolated(args.output) if args.output else None
    if dest is not None:
        if dest.exists():
            raise FileExistsError("output already exists")
        dest.mkdir(parents=True, exist_ok=False)
        with (dest / "stage8-readiness.json").open("xb") as handle:
            handle.write(encode(report))
        with (dest / "stage8-readiness.md").open("xb") as handle:
            handle.write(markdown_readiness(report))
    return {
        "mode": "readiness",
        "engineering_ready": report["engineering_ready"],
        "formal_execution_authorized": False,
        "counts": report["counts"],
        "output": str(dest) if dest else None,
    }


def _cmd_plan(args) -> dict:
    gate = stage8_formal_gate(PROTOCOL_DIR)
    dest = isolated(args.output)
    if dest.exists() and any(dest.iterdir()):
        raise FileExistsError("output already exists")
    dest.mkdir(parents=True, exist_ok=True)
    formal_rows = generate_plan()
    validation = validate_plan(formal_rows)
    if not validation["valid"]:
        raise ValueError(f"invalid formal dry-run plan: {validation['issues']}")
    paths = write_plan_outputs(formal_rows, dest / "formal-dry-run")
    syn_rows = synthetic_plan()
    with (dest / "synthetic-rehearsal-plan.json").open("xb") as handle:
        handle.write(encode({"synthetic": True, "rows": syn_rows, "formal_execution_allowed": False}))
    return {
        "mode": "plan",
        "formal_dry_run_attempts": len(formal_rows),
        "synthetic_rehearsal_attempts": len(syn_rows),
        "formal_execution_allowed": False,
        "blocking_reasons": gate["blocking_reasons"],
        "outputs": [str(p) for p in paths] + [str(dest / "synthetic-rehearsal-plan.json")],
    }


def _cmd_synthetic_test(args) -> dict:
    ident = identity(stage8_formal_gate(PROTOCOL_DIR))
    return dict(mode="synthetic-test", **run_synthetic_test(
        args.output, ident, max_attempts=args.max_attempts))


def _cmd_resume(args) -> dict:
    ident = identity(stage8_formal_gate(PROTOCOL_DIR))
    return dict(mode="resume", **resume_package(
        args.input, args.output, ident, max_attempts=args.max_attempts))


def _cmd_validate(args) -> dict:
    ident = identity(stage8_formal_gate(PROTOCOL_DIR))
    digest, state = validate_package(args.input, ident)
    return {"mode": "validate", "status": "VALID", "manifest": digest,
            "resume_state": state["status"], "completed": state["completed_count"],
            "remaining": state["remaining_count"]}


def _cmd_replay(args) -> dict:
    ident = identity(stage8_formal_gate(PROTOCOL_DIR))
    return dict(mode="replay", **replay_package(args.input, args.output, ident))


def _cmd_report(args) -> dict:
    ident = identity(stage8_formal_gate(PROTOCOL_DIR))
    source = isolated(args.input)
    manifest_hash, state = validate_package(source, ident)
    if state["status"] != "COMPLETE":
        raise ValueError("thesis export requires a complete synthetic package")
    summary = json.loads((source / "stage8-summary.json").read_bytes())
    snapshot = json.loads((source / "inputs" / "snapshot.json").read_bytes())
    dest = isolated(args.output)
    if dest.exists() and any(dest.iterdir()):
        raise FileExistsError("output already exists")
    result = export_thesis_bundle(summary, ident, snapshot, dest, manifest_hash)
    result["mode"] = "report"
    result["input_manifest"] = manifest_hash
    validate_export(dest, ident)
    if args.archive:
        archive = isolated(args.archive)
        result["archive"] = archive_package(source, archive, ident)
        validate_archive(archive, ident)
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("mode", choices=MODES)
    parser.add_argument("--input", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--archive", type=Path,
                        help="optional fresh directory for read-only evidence archiving (report mode)")
    parser.add_argument("--max-attempts", type=int, default=None,
                        help="synthetic-test/resume interruption rehearsal only (0..140)")
    return parser


def run(mode: str, *, input_dir: Path | None = None, output_dir: Path | None = None,
        archive_dir: Path | None = None, max_attempts: int | None = None) -> dict:
    if mode == "formal":
        formal(PROTOCOL_DIR)
    parser = build_parser()
    argv = [mode]
    if input_dir is not None:
        argv += ["--input", str(input_dir)]
    if output_dir is not None:
        argv += ["--output", str(output_dir)]
    if archive_dir is not None:
        argv += ["--archive", str(archive_dir)]
    if max_attempts is not None:
        argv += ["--max-attempts", str(max_attempts)]
    args = parser.parse_args(argv)
    handlers = {
        "preflight": _cmd_preflight, "readiness": _cmd_readiness, "plan": _cmd_plan,
        "synthetic-test": _cmd_synthetic_test, "resume": _cmd_resume,
        "validate": _cmd_validate, "replay": _cmd_replay, "report": _cmd_report,
    }
    return handlers[mode](args)


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    try:
        if args.mode in ("validate", "replay", "report", "resume") and args.input is None:
            raise ValueError("--input is required for " + args.mode)
        if args.mode in ("readiness", "plan", "synthetic-test", "resume", "replay", "report") and args.output is None:
            raise ValueError("--output is required for " + args.mode)
        if args.mode == "validate" and args.output:
            raise ValueError("validate is read-only and takes no --output")
        if args.archive and args.mode != "report":
            raise ValueError("--archive is supported only in report mode")
        if args.max_attempts is not None and args.mode not in ("synthetic-test", "resume"):
            raise ValueError("--max-attempts is supported only in synthetic-test and resume modes")
        result = run(args.mode, input_dir=args.input, output_dir=args.output,
                     archive_dir=args.archive, max_attempts=args.max_attempts)
        print(json.dumps(result, sort_keys=True, allow_nan=False))
    except (OSError, ValueError, KeyError, TypeError, RuntimeError,
            FormalExecutionBlocked, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Stage 8 refused or failed: {exc}\n")


if __name__ == "__main__":
    main()
