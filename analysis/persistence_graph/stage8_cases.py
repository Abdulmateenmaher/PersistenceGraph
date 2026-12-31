"""Stage 8 formal-case configuration, provenance and authorization gate.

This module reuses the Stage 6 case infrastructure (Proposal Tables C2/C4)
without duplicating or altering pinned commits, eligibility or build rules.
It adds ONLY the Stage 8 authorization check: formal execution requires
(1) the Stage 6 protocol gate to be open (it is closed today), (2) an
explicit researcher Stage 8 authorization record bound to the frozen
protocol fingerprint, and (3) a separately reviewed trusted evidence
adapter. No record of (2) or (3) exists in this engineering release, and
there is deliberately no override parameter or environment switch.
"""

from __future__ import annotations

import json
from pathlib import Path

from .stage6_cases import (
    FormalExecutionBlocked,
    build_compilation_manifest,
    discover_projects,
    ensure_empty_output_dir,
    file_eligibility,
    fingerprint_file,
    formal_execution_gate,
    load_case_config,
    validate_case_config,
    verify_source_commit,
)

__all__ = [
    "AUTHORIZATION_SCHEMA",
    "FormalExecutionBlocked",
    "build_compilation_manifest",
    "discover_projects",
    "ensure_empty_output_dir",
    "file_eligibility",
    "fingerprint_file",
    "formal_execution_gate",
    "load_case_config",
    "load_stage8_authorization",
    "stage8_formal_gate",
    "assert_stage8_authorized",
    "validate_case_config",
    "verify_source_commit",
]

AUTHORIZATION_SCHEMA = "persistencegraph.stage8.authorization/1"
TRUSTED_ADAPTERS = ()  # empty until a separately reviewed formal adapter exists


def load_stage8_authorization(path: Path | None, protocol_fingerprint: str | None) -> tuple[dict | None, list[str]]:
    """Read a researcher authorization record without ever granting it implicitly.

    The record must be an explicit JSON file with ``authorized: true``,
    ``schema``, ``protocol_fingerprint`` matching the live frozen protocol,
    ``authorizer`` and ``scope: "stage8-formal"``. Even a valid record is NOT
    sufficient on its own: the reviewed-adapter requirement is checked by
    :func:`stage8_formal_gate`.
    """
    reasons: list[str] = []
    if path is None:
        return None, ["explicit Stage 8 formal authorization record not supplied"]
    record_path = Path(path)
    if not record_path.is_file():
        return None, [f"Stage 8 authorization record missing: {record_path}"]
    try:
        record = json.loads(record_path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        return None, [f"Stage 8 authorization record unreadable: {exc}"]
    if not isinstance(record, dict):
        return None, ["Stage 8 authorization record must be a JSON object"]
    if record.get("schema") != AUTHORIZATION_SCHEMA:
        reasons.append("unexpected Stage 8 authorization schema")
    if record.get("authorized") is not True:
        reasons.append("Stage 8 authorization record does not set authorized=true")
    if record.get("scope") != "stage8-formal":
        reasons.append("Stage 8 authorization scope is not 'stage8-formal'")
    if not isinstance(record.get("authorizer"), str) or not record["authorizer"].strip():
        reasons.append("Stage 8 authorization record lacks an authorizer")
    if not protocol_fingerprint or record.get("protocol_fingerprint") != protocol_fingerprint:
        reasons.append("Stage 8 authorization is not bound to the current protocol fingerprint")
    return record, reasons


def stage8_formal_gate(protocol_dir: Path, authorization_path: Path | None = None) -> dict:
    """Combined Stage 6 + Stage 8 gate. Never returns allowed=True today."""
    gate = formal_execution_gate(Path(protocol_dir))
    reasons = list(gate["blocking_reasons"])
    record, auth_reasons = load_stage8_authorization(authorization_path, gate["protocol_fingerprint"])
    reasons.extend(auth_reasons)
    if not TRUSTED_ADAPTERS:
        reasons.append("no separately reviewed trusted Stage 8 formal evidence/scoring adapter")
    reasons.append("Stage 8 formal input snapshots, locks and human annotations are not present")
    return {
        "formal_execution_allowed": False,
        "stage6_gate_allowed": gate["formal_execution_allowed"],
        "protocol_status": gate["protocol_status"],
        "researcher_approved": gate["researcher_approved"],
        "protocol_fingerprint": gate["protocol_fingerprint"],
        "authorization_schema": AUTHORIZATION_SCHEMA,
        "authorization_present": record is not None and not auth_reasons,
        "reviewed_adapters": list(TRUSTED_ADAPTERS),
        "blocking_reasons": reasons,
    }


def assert_stage8_authorized(protocol_dir: Path, authorization_path: Path | None = None) -> dict:
    """Raise FormalExecutionBlocked unconditionally for formal Stage 8 work."""
    gate = stage8_formal_gate(protocol_dir, authorization_path)
    if not gate["formal_execution_allowed"]:
        raise FormalExecutionBlocked(
            "Stage 8 formal execution is blocked: " + "; ".join(gate["blocking_reasons"]))
    return gate
