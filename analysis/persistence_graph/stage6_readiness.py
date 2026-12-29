"""Stage 6 engineering readiness checker.

Reports engineering readiness SEPARATELY from research readiness: components
can be implemented and tested while formal execution remains blocked by the
DRAFT protocol and pending researcher decisions D1-D7. No check ever reports
formal execution authorised while the gate blocks it, and the deferred
Stage 5 human review is reported as deferred, never resumed or completed.
"""

from __future__ import annotations

import importlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .experiment_plan import execution_gate_report
from .stage6_cases import ensure_empty_output_dir, load_case_config

PASS = "PASS"
FAIL = "FAIL"
PENDING_RESEARCHER = "PENDING_RESEARCHER"
pending_local = "PENDING_LOCAL_EXECUTION"
BLOCKED = "BLOCKED_BY_PROTOCOL"
DEFERRED = "DEFERRED"

COMPONENT_MODULES = (
    "stage6_cases", "formal_sampling", "reviewer_package", "reference_labels",
    "graph_compare", "connectivity_report", "community_diagnostics",
    "randomization", "paired_statistics", "experiment_plan",
    "stage6_reporting",
)

RESEARCHER_DECISIONS = ("D1", "D2", "D3", "D4", "D5", "D6", "D7")


@dataclass
class ReadinessItem:
    check_id: str
    component: str
    status: str
    evidence: str
    remaining_action: str = ""

    def to_dict(self) -> dict:
        return {"check_id": self.check_id, "component": self.component,
                "status": self.status, "evidence": self.evidence,
                "remaining_action": self.remaining_action}


@dataclass
class Stage6ReadinessReport:
    items: list[ReadinessItem] = field(default_factory=list)

    def add(self, check_id, component, status, evidence, remaining_action=""):
        self.items.append(ReadinessItem(check_id, component, status, evidence, remaining_action))

    @property
    def counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for item in self.items:
            counts[item.status] = counts.get(item.status, 0) + 1
        return counts

    def to_dict(self) -> dict:
        return {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "formal_execution_authorized": False,
            "stage5_human_validation": "DEFERRED (preserved; not resumed by Stage 6 engineering)",
            "protocol_status": "DRAFT -- RESEARCHER REVIEW REQUIRED",
            "counts": self.counts,
            "items": [i.to_dict() for i in self.items],
        }


def build_stage6_readiness(protocol_dir: Path) -> Stage6ReadinessReport:
    protocol_dir = Path(protocol_dir)
    report = Stage6ReadinessReport()

    # Protocol integrity (read-only; never modified here).
    try:
        from . import protocol as protocol_module
        validation = protocol_module.validate_protocol(protocol_dir)
        report.add("S6-R01", "protocol", PASS if validation["valid"] else FAIL,
                   f"valid={validation['valid']} fingerprint={validation.get('fingerprint')}",
                   "" if validation["valid"] else "resolve protocol validation errors (researcher)")
    except (OSError, ValueError) as exc:
        report.add("S6-R01", "protocol", FAIL, f"protocol validation unavailable: {exc}")

    # Formal execution gate.
    gate = execution_gate_report(protocol_dir)
    if gate["formal_execution_allowed"]:
        report.add("S6-R02", "formal_execution_gate", PASS, "formal execution gate open")
    else:
        report.add("S6-R02", "formal_execution_gate", BLOCKED,
                   "formal execution blocked: " + "; ".join(gate["blocking_reasons"]),
                   "researcher must resolve D1-D7 and freeze the protocol (D5) before formal runs")

    # Case configurations.
    try:
        cases = load_case_config()
        report.add("S6-R03", "case_infrastructure", PASS,
                   "Todo (A) commit " + cases["A"]["expected_commit"][:7]
                   + ", Jellyfin (B) commit " + cases["B"]["expected_commit"][:7],
                   "supply repository URLs at acquisition (config field 'repository')")
    except ValueError as exc:
        report.add("S6-R03", "case_infrastructure", FAIL, str(exc))

    # Component availability (import check only; behaviour is covered by tests).
    missing = []
    for name in COMPONENT_MODULES:
        try:
            importlib.import_module(f"analysis.persistence_graph.{name}")
        except ImportError:
            try:
                importlib.import_module(f".{name}", __package__)
            except ImportError:
                missing.append(name)
    report.add("S6-R04", "components", PASS if not missing else FAIL,
               ("all Stage 6 components importable" if not missing
                else f"missing components: {missing}"))

    # Experiment plan shape.
    from .experiment_plan import generate_plan, validate_plan
    plan_validation = validate_plan(generate_plan())
    report.add("S6-R05", "experiment_plan", PASS if plan_validation["valid"] else FAIL,
               f"140-attempt dry-run plan valid={plan_validation['valid']}")

    # Researcher decisions D1-D7 (never auto-approved).
    for idx, decision in enumerate(RESEARCHER_DECISIONS, start=6):
        report.add(f"S6-R{idx:02d}", f"researcher_decision_{decision}", PENDING_RESEARCHER,
                   f"{decision} remains pending researcher adjudication",
                   "researcher decision required; no engineering default is applied")

    # Deferred Stage 5 human validation.
    report.add("S6-R13", "stage5_human_validation", DEFERRED,
               "Stage 5 human review remains deferred and preserved (File 3 paused); "
               "Stage 6 engineering does not resume, reset or regenerate it",
               "researcher resumes human review only under the Stage 5 workflow")

    # Local Windows verification.
    report.add("S6-R14", "windows_verification", pending_local,
               "dotnet/PowerShell verification is researcher-machine work; see "
               "docs/stage6-local-verification.md",
               "run docs/stage6-local-verification.md commands on Windows")

    # Todo/Jellyfin cell count is data-dependent.
    report.add("S6-R15", "jellyfin_k", PENDING_RESEARCHER,
               "nonempty Jellyfin cell count k is computed from the formal frame at "
               "sampling time; no value is assumed in advance (D4)",
               "determine k from the acquired Jellyfin frame under the frozen protocol")
    return report


def _report_markdown(report: Stage6ReadinessReport) -> str:
    data = report.to_dict()
    lines = [
        "# Stage 6 Readiness Report", "",
        f"Generated: {data['generated_at_utc']}", "",
        f"Formal execution authorized: **{data['formal_execution_authorized']}**", "",
        f"Protocol status: {data['protocol_status']}", "",
        f"Stage 5 human validation: {data['stage5_human_validation']}", "",
        "| Check | Component | Status | Evidence | Remaining action |",
        "|---|---|---|---|---|",
    ]
    for item in data["items"]:
        lines.append(f"| {item['check_id']} | {item['component']} | {item['status']} | "
                     f"{item['evidence']} | {item['remaining_action']} |")
    lines.append("")
    lines.append("Engineering component availability does not imply research completion "
                 "or authorisation to execute formal experiments.")
    lines.append("")
    return "\n".join(lines)


def write_stage6_readiness(report: Stage6ReadinessReport, output_dir: Path,
                           *, overwrite: bool = False) -> list[Path]:
    output_dir = ensure_empty_output_dir(Path(output_dir), overwrite=overwrite)
    json_path = output_dir / "stage6-readiness.json"
    md_path = output_dir / "stage6-readiness.md"
    json_path.write_text(json.dumps(report.to_dict(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    md_path.write_text(_report_markdown(report), encoding="utf-8")
    return [json_path, md_path]
