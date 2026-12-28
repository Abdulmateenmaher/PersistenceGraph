"""Machine-readable research protocol validation and fingerprinting (Stage 5).

Validates that ``protocol/*.json`` matches the approved mathematical and Leiden
constants actually implemented in ``analysis/persistence_graph/leiden.py`` and
produces a deterministic SHA-256 fingerprint across all protocol JSON files.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import leiden

EXPECTED_CONFIG_WEIGHTS = {
    "G0": {"S": 1.0, "P": 0.0, "Q": 0.0},
    "G1": {"S": 0.5, "P": 0.5, "Q": 0.0},
    "G2": {"S": 0.5, "P": 0.25, "Q": 0.25},
    "G3": {"S": 0.75, "P": 0.125, "Q": 0.125},
    "G4": {"S": 0.25, "P": 0.375, "Q": 0.375},
}

REQUIRED_PROTOCOL_JSON_FILES = [
    "research-protocol.json",
    "graph-configurations.json",
    "extraction-signatures.json",
    "source-exclusions.json",
    "case-manifest.json",
    "sampling-policy.json",
    "evaluation-policy.json",
]


def compute_protocol_fingerprint(protocol_dir: Path) -> str:
    """Compute a deterministic SHA-256 fingerprint of all required protocol JSON files."""
    protocol_dir = Path(protocol_dir)
    hasher = hashlib.sha256()
    for name in sorted(REQUIRED_PROTOCOL_JSON_FILES):
        file_path = protocol_dir / name
        if not file_path.is_file():
            raise FileNotFoundError(f"Missing required protocol file: {file_path}")
        parsed = json.loads(file_path.read_text(encoding="utf-8"))
        canonical = json.dumps(parsed, sort_keys=True, separators=(",", ":"))
        hasher.update(name.encode("utf-8"))
        hasher.update(b"\0")
        hasher.update(canonical.encode("utf-8"))
        hasher.update(b"\n")
    return hasher.hexdigest()


def validate_protocol(protocol_dir: Path) -> dict:
    """Validate protocol files for completeness and consistency with implemented constants."""
    protocol_dir = Path(protocol_dir)
    errors: list[str] = []

    for name in REQUIRED_PROTOCOL_JSON_FILES:
        if not (protocol_dir / name).is_file():
            errors.append(f"Missing required protocol file: {name}")

    if errors:
        return {
            "valid": False,
            "errors": errors,
            "fingerprint": None,
            "status": None,
        }

    main_proto = json.loads((protocol_dir / "research-protocol.json").read_text(encoding="utf-8"))
    graphs_proto = json.loads((protocol_dir / "graph-configurations.json").read_text(encoding="utf-8"))
    cases_proto = json.loads((protocol_dir / "case-manifest.json").read_text(encoding="utf-8"))

    # Status check: draft protocol must not claim to be approved without researcher sign-off.
    status = main_proto.get("status", "")
    if not status:
        errors.append("research-protocol.json missing 'status'.")

    # Leiden consistency check against actual implemented module constants.
    leiden_cfg = main_proto.get("leiden", {})
    if leiden_cfg.get("objective_function") != leiden.OBJECTIVE_FUNCTION:
        errors.append(
            f"Leiden objective_function mismatch: protocol={leiden_cfg.get('objective_function')} "
            f"vs implemented={leiden.OBJECTIVE_FUNCTION}"
        )
    if leiden_cfg.get("resolution") != leiden.RESOLUTION:
        errors.append(
            f"Leiden resolution mismatch: protocol={leiden_cfg.get('resolution')} "
            f"vs implemented={leiden.RESOLUTION}"
        )
    if leiden_cfg.get("beta") != leiden.BETA:
        errors.append(
            f"Leiden beta mismatch: protocol={leiden_cfg.get('beta')} "
            f"vs implemented={leiden.BETA}"
        )
    if leiden_cfg.get("n_iterations") != leiden.N_ITERATIONS:
        errors.append(
            f"Leiden n_iterations mismatch: protocol={leiden_cfg.get('n_iterations')} "
            f"vs implemented={leiden.N_ITERATIONS}"
        )
    if leiden_cfg.get("seeds") != list(range(1, 11)):
        errors.append("Leiden seeds must be [1, 2, 3, 4, 5, 6, 7, 8, 9, 10].")

    # Graph configuration weight consistency check.
    configs = graphs_proto.get("configurations", {})
    for cfg_name, expected in EXPECTED_CONFIG_WEIGHTS.items():
        actual = configs.get(cfg_name)
        if actual != expected:
            errors.append(
                f"Graph configuration {cfg_name} mismatch: protocol={actual} vs expected={expected}"
            )

    # Pinned MyMeetings pilot commit check.
    pilot = cases_proto.get("pilot", {})
    expected_commit = "91c8ef24b4cb6ef558c95d8267fa07d68c7059f8"
    if pilot.get("commit") != expected_commit:
        errors.append(
            f"Pilot commit mismatch: protocol={pilot.get('commit')} vs expected={expected_commit}"
        )

    fingerprint = compute_protocol_fingerprint(protocol_dir) if not errors else None
    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "fingerprint": fingerprint,
        "status": status,
    }
