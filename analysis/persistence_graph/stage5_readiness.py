"""Stage 5 completion / readiness checker (Phases J and K).

Produces a machine-readable JSON and human-readable Markdown readiness report
covering the 22 Stage 5 completion checks. Every check is categorized as one of:

    PASS                  - verified present and correct in this environment.
    FAIL                  - present but inconsistent / defective.
    PENDING_RESEARCHER    - requires an explicit researcher decision or approval.
    PENDING_LOCAL_EXECUTION - requires artifacts produced by local Windows execution.
    DEFERRED              - intentionally postponed and still blocking.
    NOT_APPLICABLE        - not applicable to this stage.

Missing local artifacts (the web environment has no Windows pilot artifacts) are
reported as ``PENDING_LOCAL_EXECUTION``, never as success. Stage 5 is never
reported as fully complete while required research evidence or approvals are
missing.
"""

from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .errors import GraphInputError
from .pilot_review_validation import (
    MODE_COMPLETED,
    MODE_STRUCTURE_ONLY,
    validate_manual_review_package,
)
from .protocol import compute_protocol_fingerprint, validate_protocol
from .workload import calculate_workload, load_timing_csv

STATUS_PASS = "PASS"
STATUS_FAIL = "FAIL"
STATUS_PENDING_RESEARCHER = "PENDING_RESEARCHER"
STATUS_PENDING_LOCAL = "PENDING_LOCAL_EXECUTION"
STATUS_NA = "NOT_APPLICABLE"
STATUS_DEFERRED = "DEFERRED"


@dataclass
class ReadinessItem:
    check_id: str
    component: str
    status: str
    evidence: str
    remaining_action: str = ""

    def to_dict(self) -> dict:
        return {
            "check_id": self.check_id,
            "component": self.component,
            "status": self.status,
            "evidence": self.evidence,
            "remaining_action": self.remaining_action,
        }


@dataclass
class ReadinessReport:
    run_id: str
    items: list[ReadinessItem] = field(default_factory=list)

    def add(self, check_id: str, component: str, status: str, evidence: str, remaining_action: str = "") -> None:
        self.items.append(ReadinessItem(check_id, component, status, evidence, remaining_action))

    @property
    def counts(self) -> dict[str, int]:
        counts = {s: 0 for s in (STATUS_PASS, STATUS_FAIL, STATUS_PENDING_RESEARCHER, STATUS_PENDING_LOCAL, STATUS_DEFERRED, STATUS_NA)}
        for item in self.items:
            counts[item.status] = counts.get(item.status, 0) + 1
        return counts

    def blocking_items(self) -> list[ReadinessItem]:
        return [
            i
            for i in self.items
            if i.status in (STATUS_FAIL, STATUS_PENDING_RESEARCHER, STATUS_PENDING_LOCAL, STATUS_DEFERRED)
        ]

    def to_dict(self) -> dict:
        return {
            "run_id": self.run_id,
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "counts": self.counts,
            "items": [i.to_dict() for i in self.items],
        }


def _sha256(path: Path) -> str | None:
    if not path.is_file():
        return None
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def _read_json(path: Path) -> dict | None:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return None


def build_readiness(
    run_id: str,
    *,
    run_dir: Path | None = None,
    manual_review_dir: Path | None = None,
    protocol_dir: Path,
    disclosure_path: Path | None = None,
    reconciliation_dir: Path | None = None,
) -> ReadinessReport:
    """Build the Stage 5 readiness report for a pilot run."""
    protocol_dir = Path(protocol_dir)
    report = ReadinessReport(run_id=run_id)
    run_dir = Path(run_dir) if run_dir else None
    manual_review_dir = Path(manual_review_dir) if manual_review_dir else None

    # --- 1. Source acquisition provenance -------------------------------------
    acquisition = _read_json(run_dir / "acquisition" / "acquisition-metadata.json") if run_dir else None
    if acquisition and acquisition.get("status") == "VERIFIED":
        report.add("1", "Source acquisition provenance", STATUS_PASS,
                   f"acquisition-metadata.json status={acquisition.get('status')}; commit={acquisition.get('verified_commit')}")
    elif run_dir is None:
        report.add("1", "Source acquisition provenance", STATUS_PENDING_LOCAL,
                   "run directory not available in this environment",
                   "Run scripts/setup-pilot.ps1 on the researcher machine and record acquisition-metadata.json")
    else:
        report.add("1", "Source acquisition provenance", STATUS_PENDING_LOCAL,
                   "acquisition-metadata.json not found or not VERIFIED",
                   "Run scripts/setup-pilot.ps1 and verify the pinned commit")

    # --- 2. Official pilot run identity ----------------------------------------
    if run_dir and run_dir.is_dir():
        report.add("2", "Official pilot run identity", STATUS_PASS, f"run directory present: {run_dir}")
    else:
        report.add("2", "Official pilot run identity", STATUS_PENDING_LOCAL,
                   "run directory not available in this environment",
                   f"Confirm run directory artifacts/pilot/MyMeetings/{run_id} on the researcher machine")

    # --- 3. Pinned commit ------------------------------------------------------
    case_manifest = _read_json(protocol_dir / "case-manifest.json")
    expected_commit = (case_manifest or {}).get("pilot", {}).get("commit")
    if acquisition and acquisition.get("verified_commit") == expected_commit:
        report.add("3", "Pinned commit", STATUS_PASS, f"verified commit {expected_commit}")
    elif run_dir is None:
        report.add("3", "Pinned commit", STATUS_PENDING_LOCAL,
                   f"protocol pins commit {expected_commit}; local verification not available",
                   "Verify the checkout commit equals the pinned commit on the researcher machine")
    else:
        report.add("3", "Pinned commit", STATUS_PENDING_LOCAL,
                   "acquisition commit could not be verified", "Verify the pinned commit locally")

    # --- 4. Extraction integrity ----------------------------------------------
    extraction_manifest = _read_json(run_dir / "extraction" / "manifest.json") if run_dir else None
    if extraction_manifest is not None:
        counts = extraction_manifest.get("Counts", extraction_manifest)
        compile_errors = counts.get("compileErrors")
        notes = str(extraction_manifest.get("Notes", ""))
        if compile_errors == 0 and "incompleteBuild" not in notes:
            report.add("4", "Extraction integrity", STATUS_PASS,
                       f"compileErrors=0, Notes='{notes}', productionClasses={counts.get('productionClasses')}")
        else:
            report.add("4", "Extraction integrity", STATUS_FAIL,
                       f"compileErrors={compile_errors}, Notes='{notes}'", "Re-run extraction on a clean build")
    elif run_dir is None:
        report.add("4", "Extraction integrity", STATUS_PENDING_LOCAL,
                   "extraction manifest not available", "Run scripts/run-pilot.ps1 and verify extraction/manifest.json")
    else:
        report.add("4", "Extraction integrity", STATUS_PENDING_LOCAL,
                   "extraction manifest missing", "Re-run extraction")

    # --- 5. Graph invariants --------------------------------------------------
    graph_summary = _read_json(run_dir / "graphs" / "graph-summary.json") if run_dir else None
    if graph_summary is not None:
        invariants = graph_summary.get("invariants", {})
        passed = invariants.get("passed") if isinstance(invariants, dict) else None
        if isinstance(invariants, list):
            passed = len(invariants) == 10 and all(isinstance(i, dict) and i.get("passed") is True for i in invariants)
        if passed is True:
            report.add("5", "Graph invariants", STATUS_PASS, "10/10 checks passed (including conditional skips)" if isinstance(invariants, list) else "invariants passed")
        else:
            report.add("5", "Graph invariants", STATUS_FAIL, f"graph-summary invariants={invariants}", "Investigate invariant failure")
    elif run_dir is None:
        report.add("5", "Graph invariants", STATUS_PENDING_LOCAL, "graph summary not available", "Run Stage 3 graph construction")
    else:
        report.add("5", "Graph invariants", STATUS_PENDING_LOCAL, "graph summary missing", "Run Stage 3 graph construction")

    # --- 6. Partition status --------------------------------------------------
    partition_manifest = _read_json(run_dir / "partitions" / "partition-manifest.json") if run_dir else None
    if partition_manifest is not None:
        ledger = run_dir / "partitions" / "run-ledger.csv"
        if ledger.is_file():
            with ledger.open(encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.DictReader(handle))
            expected = {(cfg, str(seed)) for cfg in partition_manifest.get("selectedConfigurations", [])
                        for seed in partition_manifest.get("seeds", [])}
            actual = {(r.get("ConfigId"), r.get("Seed")) for r in rows}
            successes = sum(r.get("Status") == "success" for r in rows)
            unavailable = sum(r.get("Status") == "unavailable" for r in rows)
            ok = (successes > 0 and successes + unavailable == len(rows) == len(expected) and actual == expected)
            report.add("6", "Partition status", STATUS_PASS if ok else STATUS_FAIL,
                       f"{successes} successful, {unavailable} unavailable, {len(rows)} attempts",
                       "" if ok else "Investigate missing, duplicate or failed partition runs")
        elif partition_manifest.get("run_count", 0) > 0:
            report.add("6", "Partition status", STATUS_PASS, f"legacy manifest runs={partition_manifest['run_count']}")
        else:
            report.add("6", "Partition status", STATUS_PENDING_LOCAL, "run ledger missing", "Verify partition outputs")
    elif run_dir is None:
        report.add("6", "Partition status", STATUS_PENDING_LOCAL, "partition manifest not available", "Run Stage 4 Leiden partitioning")
    else:
        report.add("6", "Partition status", STATUS_PENDING_LOCAL, "partition manifest missing", "Run Stage 4 Leiden partitioning")

    # --- 7. Reproducibility evidence -------------------------------------------
    if run_dir is not None:
        primary = _sha256(run_dir / "partitions" / "memberships.csv")
        replay = _sha256(run_dir / "reproducibility" / "memberships.csv")
        if primary and replay and primary == replay:
            report.add("7", "Reproducibility evidence", STATUS_PASS,
                       f"fresh-process memberships.csv SHA-256 identical ({primary[:16]}...)")
        elif primary and replay:
            report.add("7", "Reproducibility evidence", STATUS_FAIL,
                       "fresh-process memberships.csv differs from primary", "Investigate reproducibility mismatch")
        else:
            report.add("7", "Reproducibility evidence", STATUS_PENDING_LOCAL,
                       "reproducibility replay artifacts missing", "Run the fresh-process replay")
    else:
        report.add("7", "Reproducibility evidence", STATUS_PENDING_LOCAL,
                   "reproducibility artifacts not available", "Run the fresh-process replay on the researcher machine")

    # --- 8. Pilot diagnostics -------------------------------------------------
    diagnostics = run_dir / "diagnostics-stage5b" if run_dir else None
    manifest = _read_json(diagnostics / "diagnostic-manifest.json") if diagnostics else None
    if manifest and manifest.get("run_id") == run_id and manifest.get("source_artifacts"):
        valid = all(_sha256(run_dir / "extraction" / name) == digest
                    for name, digest in manifest["source_artifacts"].items())
        report.add("8", "Pilot diagnostics", STATUS_PASS if valid else STATUS_FAIL,
                   f"diagnostic-manifest source hashes match={valid}", "" if valid else "Check diagnostic provenance")
    elif diagnostics and (diagnostics / "pilot-diagnostics-summary.json").is_file():
        report.add("8", "Pilot diagnostics", STATUS_PASS, "diagnostics-stage5b reports present")
    else:
        report.add("8", "Pilot diagnostics", STATUS_PENDING_LOCAL,
                   "diagnostics-stage5b reports not available",
                   "Run scripts/analyze-pilot-results.ps1 -RunId <run-id>")

    # --- 9. Inventory generation ----------------------------------------------
    inventory = _read_json(run_dir / "inventory" / "pilot-inventory.json") if run_dir else None
    if inventory is not None:
        # pilot-inventory.json is a JSON *list* of eligible-file records (the
        # eligible count lives in the companion pilot-inventory-manifest.json).
        # Handle both the real list form and a legacy dict form defensively.
        if isinstance(inventory, list):
            eligible = len(inventory)
        elif isinstance(inventory, dict):
            eligible = inventory.get("total_eligible_source_files", "n/a")
        else:
            eligible = "n/a"
        report.add("9", "Inventory generation", STATUS_PASS,
                   f"pilot-inventory.json present ({eligible} eligible files)")
    elif run_dir is None:
        report.add("9", "Inventory generation", STATUS_PENDING_LOCAL, "inventory not available",
                   "Run scripts/build-pilot-inventory.ps1")
    else:
        report.add("9", "Inventory generation", STATUS_PENDING_LOCAL, "inventory missing", "Run scripts/build-pilot-inventory.ps1")

    # --- 10. Sampling integrity ----------------------------------------------
    sampling_manifest = _read_json(manual_review_dir / "pilot-sampling-manifest.json") if manual_review_dir else None
    if sampling_manifest is not None:
        groups = sampling_manifest.get("selected_group_counts")
        available = sampling_manifest.get("available_group_counts")
        valid_sample = (isinstance(available, dict) and set(available) == {"1", "2", "3"}
                        and all(isinstance(n, int) and n >= 0 for n in available.values())
                        and sampling_manifest.get("per_group_limit") == 4
                        and sampling_manifest.get("source_commit") == expected_commit
                        and groups == {key: min(4, count) for key, count in available.items()}
                        and sum(groups.values()) == sampling_manifest.get("total_selected_files")
                        and sum(available.values()) == sampling_manifest.get("total_eligible_files"))
        report.add("10", "Sampling integrity", STATUS_PASS if valid_sample else STATUS_FAIL,
                   f"selected={sampling_manifest.get('total_selected_files')}, groups={groups}",
                   "" if valid_sample else "Check the sample manifest and pinned source")
    elif manual_review_dir is None:
        report.add("10", "Sampling integrity", STATUS_PENDING_LOCAL, "sampling manifest not available",
                   "Run scripts/prepare-pilot-review.ps1")
    else:
        report.add("10", "Sampling integrity", STATUS_PENDING_LOCAL, "sampling manifest missing",
                   "Run scripts/prepare-pilot-review.ps1")

    # --- 11. Manual review coverage -------------------------------------------
    if manual_review_dir is not None:
        try:
            structure = validate_manual_review_package(manual_review_dir, mode=MODE_STRUCTURE_ONLY)
            if not structure.errors and structure.reviewed_files < structure.selected_file_count:
                report.add("11", "Manual review coverage", STATUS_PENDING_RESEARCHER,
                           f"{structure.reviewed_files}/{structure.selected_file_count} files have annotations, including partial reviews",
                           "Complete the timed manual review")
            elif not structure.errors:
                report.add("11", "Manual review coverage", STATUS_PASS,
                           f"StructureOnly valid; {structure.reviewed_files}/{structure.selected_file_count} files reviewed")
            else:
                report.add("11", "Manual review coverage", STATUS_FAIL,
                           f"StructureOnly errors: {structure.errors[0].message}", "Fix review package structure")
        except (GraphInputError, ValueError, OSError) as exc:
            report.add("11", "Manual review coverage", STATUS_PENDING_LOCAL, str(exc), "Generate the review package")
    else:
        report.add("11", "Manual review coverage", STATUS_PENDING_LOCAL, "manual review package not available",
                   "Run scripts/prepare-pilot-review.ps1 and complete the review")

    completed_valid = False
    # --- 12. Actual timing completeness ---------------------------------------
    if manual_review_dir is not None:
        try:
            completed = validate_manual_review_package(manual_review_dir, mode=MODE_COMPLETED)
            completed_valid = completed.status == "VALID"
            if completed_valid:
                report.add("12", "Actual timing completeness", STATUS_PASS,
                           f"Completed valid; {completed.timed_files}/{completed.selected_file_count} files timed")
            else:
                report.add("12", "Actual timing completeness", STATUS_PENDING_RESEARCHER,
                           f"Completed status={completed.status}; {completed.timed_files}/{completed.selected_file_count} timed",
                           "Complete the timed manual review of all selected files")
        except (GraphInputError, ValueError, OSError) as exc:
            report.add("12", "Actual timing completeness", STATUS_PENDING_LOCAL, str(exc), "Generate the review package")
    else:
        report.add("12", "Actual timing completeness", STATUS_PENDING_RESEARCHER,
                   "no timed review available", "Complete the timed manual review")

    # --- 13. Review disclosure -------------------------------------------------
    disclosure = (Path(disclosure_path).read_text(encoding="utf-8-sig").strip()
                  if disclosure_path and Path(disclosure_path).is_file() else "")
    if disclosure and "## Pending confirmation" not in disclosure and "(Template)" not in disclosure and completed_valid:
        report.add("13", "Review disclosure", STATUS_PASS, f"disclosure present: {disclosure_path.name}")
    else:
        report.add("13", "Review disclosure", STATUS_PENDING_RESEARCHER,
                   "repeat-review disclosure awaits completed review or confirmation",
                   "Complete the disclosure template and record it with the review")

    # --- 14. Workload calculation status ---------------------------------------
    if manual_review_dir is not None:
        timing_csv = manual_review_dir / "pilot-timing-form.csv"
        if timing_csv.is_file():
            try:
                durations = load_timing_csv(timing_csv)
                wl = calculate_workload(durations, nonempty_cells=None)
                if wl.median_minutes is not None and not wl.missing_durations and completed_valid:
                    report.add("14", "Workload calculation status", STATUS_PASS,
                               f"k-independent statistics computed (median={wl.median_minutes} min, "
                               f"{wl.completed_nonzero_durations} nonzero, pending k)")
                else:
                    report.add("14", "Workload calculation status", STATUS_PENDING_RESEARCHER,
                               "a validated review and nonzero timings are required", "Complete the timed review")
            except (GraphInputError, ValueError) as exc:
                report.add("14", "Workload calculation status", STATUS_PENDING_RESEARCHER, str(exc), "Fix timing data")
        else:
            report.add("14", "Workload calculation status", STATUS_PENDING_LOCAL, "timing form missing", "Generate the review package")
    else:
        report.add("14", "Workload calculation status", STATUS_PENDING_RESEARCHER,
                   "no timing data", "Complete the timed review")

    # Decision records describe a specific run and draft. They cannot authorize a freeze.
    decisions = _read_json(run_dir / "stage5-output" / "researcher-decisions.json") if run_dir else None
    try:
        if not (isinstance(decisions, dict) and decisions.get("run_id") == run_id
                and decisions.get("authority") and decisions.get("recorded_at")
                and decisions.get("protocol_fingerprint") == compute_protocol_fingerprint(protocol_dir)
                and isinstance(decisions.get("approved_decisions"), list)):
            decisions = {}
    except (OSError, ValueError):
        decisions = {}

    def approved(key: str) -> bool:
        return (key in decisions.get("approved_decisions", []) and isinstance(decisions.get(key), str)
                and bool(decisions[key].strip()))

    # --- 15. Reconciliation status --------------------------------------------
    recon = _read_json(Path(reconciliation_dir) / "reconciliation-report.json") if reconciliation_dir else None
    exact_only = approved("D7") and decisions.get("line_tolerance") == 0
    if (completed_valid and recon and recon.get("matching_rules_approved") is True
            and (not exact_only or recon.get("matching_rules", {}).get("line_tolerance") == 0)
            and all(recon.get("archive", {}).get("fingerprints", {}).get(name) == _sha256(manual_review_dir / name)
                    for name in ("pilot-review-form.csv", "pilot-timing-form.csv"))):
        report.add("15", "Reconciliation status", STATUS_PASS, "reconciliation report present")
    else:
        report.add("15", "Reconciliation status", STATUS_PENDING_RESEARCHER,
                   "no approved reconciliation verified against completed forms",
                   "Archive validated forms and apply D7 with zero line tolerance" if exact_only else
                   "Approve D7 and archive validated forms before comparing")

    # --- 16. G0 decision status ------------------------------------------------
    report.add("16", "G0 decision status", STATUS_PENDING_RESEARCHER,
               "metadata-only EF Core configuration expressions in G0: current definition includes them; "
               "excluding them is a methodological change",
               "Researcher decides whether to keep or exclude metadata-only expressions (see docs/synthetic-extraction-audit.md)")

    # --- 17. Attach correction approval ---------------------------------------
    change_log = (protocol_dir / "protocol-change-log.md")
    if change_log.is_file() and "attach" in change_log.read_text(encoding="utf-8").lower():
        report.add("17", "Attach correction approval", STATUS_PENDING_RESEARCHER,
                   "0.5.1-draft Attach/AttachRange correction documented in protocol-change-log.md",
                   "Researcher reviews and approves the Attach correction")
    else:
        report.add("17", "Attach correction approval", STATUS_PENDING_RESEARCHER,
                   "Attach correction documentation not found", "Document and approve the Attach correction")

    # --- 18. Group 2 observation decision -------------------------------------
    readiness_doc = Path("docs/protocol-readiness.md")
    if readiness_doc.is_file() and "Group 2" in readiness_doc.read_text(encoding="utf-8"):
        report.add("18", "Group 2 observation decision", STATUS_PENDING_RESEARCHER,
                   "single Group 2 eligible file documented in docs/protocol-readiness.md",
                   "Researcher reviews the Group 2 shortfall as a dataset characteristic")
    else:
        report.add("18", "Group 2 observation decision", STATUS_PENDING_RESEARCHER,
                   "Group 2 observation not documented", "Document and review the Group 2 observation")

    # --- 19. Jellyfin k determination ----------------------------------------
    report.add("19", "Jellyfin k determination", STATUS_PENDING_RESEARCHER,
               "nonempty independent Jellyfin sampling cell count k is a data-dependent quantity determined "
               "from Jellyfin extraction (Stage 6); not inspected in Stage 5",
               "Approve the calculation rule now. Record observed k only in authorized Stage 6 work")

    for item in report.items:
        key = {"16": "D1", "17": "D2", "18": "D3", "19": "D4"}.get(item.check_id)
        if key and approved(key):
            item.status = STATUS_PASS
            item.evidence = f"researcher-decisions.json {key}: {decisions[key]}"
            item.remaining_action = ""
            if key == "D4":
                item.component = "Jellyfin sampling rule decision (observed k deferred)"

    # Deferral is a scheduling decision. Never mask failed checks or missing artifacts.
    if decisions.get("human_validation") == STATUS_DEFERRED:
        for item in report.items:
            if item.check_id in {"11", "12", "13", "14", "15"} and item.status == STATUS_PENDING_RESEARCHER:
                item.status = STATUS_DEFERRED
                item.remaining_action = "After researcher resumes: " + item.remaining_action

    # --- 20. Protocol validation ----------------------------------------------
    try:
        protocol_report = validate_protocol(protocol_dir)
        if protocol_report["valid"]:
            report.add("20", "Protocol validation", STATUS_PASS,
                       f"valid=true, fingerprint={protocol_report['fingerprint']}")
        else:
            report.add("20", "Protocol validation", STATUS_FAIL,
                       f"invalid: {protocol_report['errors']}", "Fix protocol JSON inconsistencies")
    except (OSError, ValueError) as exc:
        report.add("20", "Protocol validation", STATUS_FAIL, str(exc), "Fix protocol files")

    # --- 21. Researcher approval ----------------------------------------------
    main_proto = _read_json(protocol_dir / "research-protocol.json") or {}
    approval = main_proto.get("researcher_approval", {})
    if approval.get("approved") is True:
        report.add("21", "Researcher approval", STATUS_PASS, "researcher_approval.approved=true")
    else:
        report.add("21", "Researcher approval", STATUS_PENDING_RESEARCHER,
                   "researcher_approval.approved is not true",
                   "Researcher must explicitly approve the protocol (no automatic approval)")

    # --- 22. Protocol freeze status -------------------------------------------
    status = str(main_proto.get("status", ""))
    if status.upper().startswith("FROZEN"):
        report.add("22", "Protocol freeze status", STATUS_PASS, f"protocol status={status}")
    else:
        report.add("22", "Protocol freeze status", STATUS_PENDING_RESEARCHER,
                   f"protocol status={status or 'unknown'} (not frozen)",
                   "Researcher must freeze the protocol explicitly after approval")

    return report


def summarize(report: ReadinessReport) -> dict:
    """Derive the four readiness dimensions and an overall Stage 5 status."""
    counts = report.counts
    blocking = report.blocking_items()

    technical = [i for i in report.items if int(i.check_id) <= 10 or i.check_id == "20"]
    engineering_readiness = "COMPLETE" if all(i.status == STATUS_PASS for i in technical) else "INCOMPLETE"

    human_validation_readiness = (
        "COMPLETE"
        if all(i.status in (STATUS_PASS, STATUS_NA) for i in report.items if i.check_id in ("11", "12", "13", "14"))
        else "PENDING"
    )

    if any(i.status == STATUS_DEFERRED for i in report.items):
        human_validation_readiness = STATUS_DEFERRED

    protocol_readiness = (
        "COMPLETE"
        if all(i.status in (STATUS_PASS, STATUS_NA) for i in report.items if i.check_id in ("20", "21", "22"))
        else "PENDING"
    )

    overall = "COMPLETE" if not blocking else "PENDING_WITH_BLOCKERS"
    return {
        "engineering_readiness": engineering_readiness,
        "human_validation_readiness": human_validation_readiness,
        "protocol_readiness": protocol_readiness,
        "overall_stage5_status": overall,
        "blocking_checks": [
            {"check_id": i.check_id, "component": i.component, "status": i.status, "remaining_action": i.remaining_action}
            for i in blocking
        ],
        "recommended_next_action": _next_action(blocking),
        "counts": counts,
    }


def _next_action(blocking: list[ReadinessItem]) -> str:
    if not blocking:
        return "No blocking items; Stage 5 is complete."
    if any(i.status == STATUS_DEFERRED for i in blocking):
        return "Human validation deferred. Preserve the checkpoint until the researcher requests resumption."
    priorities = {
        "21": "Researcher: explicitly approve the protocol.",
        "22": "Researcher: freeze the protocol after approval.",
        "12": "Researcher: complete the timed manual review of all selected files.",
        "13": "Researcher: record the AI-assistance / repeat-review disclosure.",
        "16": "Researcher: decide the G0 metadata-only expression question.",
        "17": "Researcher: review and approve the Attach correction.",
        "18": "Researcher: review the Group 2 observation.",
        "19": "Researcher: confirm the rule and defer observed k to Stage 6.",
        "15": "Researcher: run reconciliation after the review is validated and preserved.",
    }
    for item in blocking:
        if item.check_id in priorities:
            return priorities[item.check_id]
    return "Address the blocking items listed above; local execution may be required."


def write_readiness_reports(
    report: ReadinessReport,
    output_json: Path,
    output_md: Path,
) -> dict:
    """Write stage5-readiness.json and stage5-readiness.md."""
    summary = summarize(report)
    payload = {**report.to_dict(), "summary": summary}
    output_json = Path(output_json)
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    counts = summary["counts"]
    lines = [
        "# Stage 5 Readiness Report",
        "",
        f"- Run ID: **{report.run_id}**",
        f"- Generated at (UTC): **{payload['generated_at_utc']}**",
        f"- Overall Stage 5 status: **{summary['overall_stage5_status']}**",
        "",
        "## Summary",
        "",
        f"- Engineering readiness: **{summary['engineering_readiness']}**",
        f"- Human validation readiness: **{summary['human_validation_readiness']}**",
        f"- Protocol readiness: **{summary['protocol_readiness']}**",
        f"- Counts: PASS={counts.get(STATUS_PASS, 0)}, FAIL={counts.get(STATUS_FAIL, 0)}, "
        f"PENDING_RESEARCHER={counts.get(STATUS_PENDING_RESEARCHER, 0)}, "
        f"PENDING_LOCAL_EXECUTION={counts.get(STATUS_PENDING_LOCAL, 0)}, "
        f"DEFERRED={counts.get(STATUS_DEFERRED, 0)}, NOT_APPLICABLE={counts.get(STATUS_NA, 0)}",
        "",
        f"**Recommended next action:** {summary['recommended_next_action']}",
        "",
        "## Checks",
        "",
        "| # | Component | Status | Evidence | Remaining action |",
        "|---|---|---|---|---|",
    ]
    for item in report.items:
        lines.append(
            f"| {item.check_id} | {item.component} | {item.status} | {item.evidence} | {item.remaining_action} |"
        )
    lines += [
        "",
        "Stage 5 is **not** reported as fully complete while required research evidence or approvals are missing.",
        "",
    ]
    output_md = Path(output_md)
    output_md.parent.mkdir(parents=True, exist_ok=True)
    output_md.write_text("\n".join(lines), encoding="utf-8")
    return {"json": str(output_json), "markdown": str(output_md), "summary": summary}
