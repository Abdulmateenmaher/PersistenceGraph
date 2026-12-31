"""Stage 8 readiness report: engineering readiness separated from research authorization.

The report never marks formal execution authorized, never auto-approves a
researcher decision, and never reports the deferred Stage 5 human validation
as complete.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from . import protocol as protocol_module
from .experiment_plan import generate_plan, validate_plan
from .stage6_cases import load_case_config
from .stage8_cases import stage8_formal_gate
from .stage8_export import CHARTS, THESIS_TABLES
from .stage8_ledger import synthetic_plan, validate_synthetic_plan

PASS = "PASS"
FAIL = "FAIL"
BLOCKED = "BLOCKED_BY_PROTOCOL"
PENDING_RESEARCHER = "PENDING_RESEARCHER"
DEFERRED = "DEFERRED"

COMPONENTS = (
    "stage8_cases", "stage8_pipeline", "stage8_ledger", "stage8_orchestration",
    "stage8_statistics", "stage8_export", "stage8_archive", "stage8_readiness",
)
DECISIONS = (
    ("D1", "G0 metadata-only structural references"),
    ("D2", "Attach/AttachRange correction approval"),
    ("D3", "Group 2 single eligible file observation"),
    ("D4", "Jellyfin nonempty sampling cells and workload cap"),
    ("D5", "Protocol approval and freeze"),
    ("D6", "Protocol version-label vs fingerprint reconciliation"),
    ("D7", "Reconciliation and formal site matching policy"),
)


def build_readiness(protocol_dir: Path) -> dict:
    protocol_dir = Path(protocol_dir)
    items: list[dict] = []

    def add(check_id: str, component: str, status: str, evidence: str, action: str = "") -> None:
        items.append({"check_id": check_id, "component": component, "status": status,
                      "evidence": evidence, "remaining_action": action})

    validation = protocol_module.validate_protocol(protocol_dir)
    add("S8-R01", "protocol_integrity", PASS if validation["valid"] else FAIL,
        f"valid={validation['valid']} fingerprint={validation.get('fingerprint')} "
        f"status={validation.get('status')}",
        "" if validation["valid"] else "resolve protocol validation errors (researcher)")
    gate = stage8_formal_gate(protocol_dir)
    add("S8-R02", "formal_execution_gate", BLOCKED,
        "; ".join(gate["blocking_reasons"]),
        "human validation + D1-D7 + protocol freeze + separate Stage 8 authorization + reviewed adapter")
    try:
        cases = load_case_config()
        add("S8-R03", "formal_case_configuration", PASS,
            f"Todo={cases['A']['expected_commit'][:12]} Jellyfin={cases['B']['expected_commit'][:12]}; "
            "source commit verification and compilation manifests reused from Stage 6",
            "supply repository URLs and clean pinned checkouts when authorized")
    except ValueError as exc:
        add("S8-R03", "formal_case_configuration", FAIL, str(exc))

    missing = []
    for name in COMPONENTS:
        try:
            __import__(f"analysis.persistence_graph.{name}")
        except ImportError:
            missing.append(name)
    add("S8-R04", "stage8_components", PASS if not missing else FAIL,
        "all Stage 8 components importable" if not missing else f"missing: {missing}")

    plan_check = validate_plan(generate_plan())
    syn_check = validate_synthetic_plan(synthetic_plan())
    add("S8-R05", "experiment_plan_and_ledger",
        PASS if plan_check["valid"] and syn_check["valid"] else FAIL,
        f"formal dry-run plan 140 valid={plan_check['valid']}; "
        f"synthetic rehearsal ledger 140 valid={syn_check['valid']}; safe resume pure function available")

    add("S8-R06", "thesis_results_export", PASS,
        f"{len(THESIS_TABLES)} CSV/JSON/Markdown table families and {len(CHARTS)} vector SVG charts "
        "(synthetic testing only)")

    for index, (code, title) in enumerate(DECISIONS, start=7):
        add(f"S8-R{index:02d}", f"decision_{code}", PENDING_RESEARCHER,
            f"{code}: {title} is pending researcher adjudication",
            "researcher decision required; no engineering default introduced")
    add("S8-R14", "percentile_interpolation", PENDING_RESEARCHER,
        "declared synthetic-linear percentile convention only; formal approval pending",
        "researcher approves the interpolation convention before formal controls")
    add("S8-R15", "reviewer_presentation_seed", PENDING_RESEARCHER,
        "synthetic fixture uses a fixture-only presentation seed; formal seed unapproved",
        "researcher records the formal presentation seed")
    add("S8-R16", "stage5_human_validation", DEFERRED,
        "pilot 20261228_122615 / MyMeetings 91c8ef24: protected Windows checkpoint reported in "
        "STAGE7_HANDOVER.md as files 1-2 complete, file 3 paused at 7m10s, files 4-9 unstarted. "
        "This synthetic check does not inspect the private review. Verify its current state "
        "separately with Stage 5 preflight, the timer and the archived hashes. A disposable Windows "
        "review copy (PROGRESS.md 2026-12-29) had nine selected IDs, zero decisions, nine missing "
        "durations and is not evidence about the original review.",
        "researcher performs read-only baseline inspection and resumes the protected review "
        "interactively with explicit confirmation")
    add("S8-R17", "stage8_authorization", BLOCKED,
        "no explicit Stage 8 authorization record bound to a frozen protocol fingerprint",
        "researcher issues separate authorization after D1-D7 and protocol freeze")
    counts: dict[str, int] = {}
    for item in items:
        counts[item["status"]] = counts.get(item["status"], 0) + 1
    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "engineering_ready": not any(i["status"] == FAIL for i in items),
        "formal_execution_authorized": False,
        "protocol_status": validation.get("status"),
        "protocol_fingerprint": validation.get("fingerprint"),
        "stage5_human_validation": "DEFERRED",
        "counts": counts,
        "items": items,
    }


def markdown_readiness(report: dict) -> bytes:
    lines = [
        "# Stage 8 readiness report",
        "",
        f"Generated (UTC): {report['generated_at_utc']}",
        "",
        f"Engineering ready: **{report['engineering_ready']}**",
        f"Formal execution authorized: **{report['formal_execution_authorized']}**",
        "",
        "Engineering readiness does **not** imply research readiness or authorization to "
        "execute Todo/Jellyfin formal experiments.",
        "",
        "| Check | Component | Status | Evidence | Remaining action |",
        "|---|---|---|---|---|",
    ]
    for item in report["items"]:
        lines.append(f"| {item['check_id']} | {item['component']} | {item['status']} | "
                     f"{item['evidence']} | {item['remaining_action']} |")
    return ("\n".join(lines) + "\n").encode("utf-8")
