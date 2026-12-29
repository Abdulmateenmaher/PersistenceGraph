"""Stage 6 reporting and reproducibility infrastructure.

Reusable builders for machine-readable (JSON/CSV) and human-readable
(Markdown) summaries, execution manifests (environment, versions, source
commits, protocol fingerprint, configurations, seeds, file hashes, runtimes,
availability reasons) and blank thesis-results templates (Tables C11a-g
shape). Real experimental fields stay empty/None until authorised formal
execution; synthetic outputs are always banner-labelled as such and never
presented as case-study findings.
"""

from __future__ import annotations

import csv
import hashlib
import json
import platform
import sys
from pathlib import Path

from . import __version__
from .stage6_cases import ensure_empty_output_dir, fingerprint_file

SYNTHETIC_BANNER = "SYNTHETIC DEMONSTRATION OUTPUT -- not formal research results"


def environment_details(protocol_dir: Path | None = None) -> dict:
    """Environment record for a run manifest. igraph absence is explicit."""
    details: dict = {
        "python_version": sys.version.split()[0],
        "python_executable": sys.executable,
        "platform": platform.platform(),
        "persistencegraph_tool_version": __version__,
        "igraph_version": None,
        "igraph_c_library_version": None,
    }
    try:
        import igraph as ig  # type: ignore
        details["igraph_version"] = str(ig.__version__)
        details["igraph_c_library_version"] = str(getattr(ig, "__igraph_version__", "unknown"))
    except ImportError:
        details["igraph_note"] = "python-igraph not installed in this environment"
    if protocol_dir is not None:
        from . import protocol as protocol_module
        try:
            details["protocol_fingerprint"] = protocol_module.compute_protocol_fingerprint(Path(protocol_dir))
            details["protocol_status"] = protocol_module.validate_protocol(Path(protocol_dir)).get("status")
        except (OSError, ValueError) as exc:
            details["protocol_fingerprint"] = None
            details["protocol_error"] = str(exc)
    return details


def hash_tree(root: Path) -> dict[str, str]:
    """SHA-256 of every file under root (POSIX relative paths, sorted)."""
    root = Path(root)
    return {
        path.relative_to(root).as_posix(): fingerprint_file(path)
        for path in sorted(root.rglob("*")) if path.is_file()
    }


def build_run_manifest(*, case: dict | None, source_commit: str | None,
                       configurations: list[str], seeds: list[int],
                       artifact_hashes: dict[str, str],
                       availability_reasons: dict[str, str] | None = None,
                       runtimes_seconds: dict[str, float] | None = None,
                       protocol_dir: Path | None = None,
                       synthetic: bool = False) -> dict:
    """Execution manifest linking source, protocol, configs, seeds and hashes."""
    manifest: dict = {
        "synthetic": bool(synthetic),
        "banner": SYNTHETIC_BANNER if synthetic else None,
        "case": case,
        "source_commit": source_commit,
        "configurations": list(configurations),
        "seeds": list(seeds),
        "artifact_hashes": dict(sorted((artifact_hashes or {}).items())),
        "availability_reasons": dict(sorted((availability_reasons or {}).items())),
        "runtimes_seconds": dict(sorted((runtimes_seconds or {}).items())),
        "environment": environment_details(protocol_dir),
    }
    return manifest


def c11_template_rows(plan_rows: list[dict]) -> list[dict]:
    """Blank Table C11-style records: identity fields filled, results empty."""
    return [{
        "run_id": r["run_id"], "case_code": r["case_code"], "seed": r["seed"],
        "rule": r["rule"], "graph": r["graph"], "attempt": r["attempt"],
        "status": "", "split": "", "calls": "", "groups": "", "largest": "", "modules": "",
        "note": "awaiting authorised formal run (blank is not zero)",
    } for r in plan_rows]


def markdown_summary(report: dict, *, synthetic: bool = False, title: str = "Stage 6 Summary") -> str:
    """Markdown rendering of a paired-statistics-shaped report.

    Real result fields that are unavailable render as ``unavailable`` --
    never as 0 -- and synthetic reports carry the banner on the first line."""
    lines: list[str] = []
    if synthetic:
        lines.append(f"> **{SYNTHETIC_BANNER}**")
        lines.append("")
    lines.append(f"# {title}")
    lines.append("")
    if report.get("unit_of_analysis"):
        lines.append(f"Unit of analysis: {report['unit_of_analysis']}.")
        lines.append("")
    per_case = report.get("per_case") or {}
    if not per_case:
        lines.append("No per-case results recorded (no formal runs executed).")
        lines.append("")
    for case in sorted(per_case):
        lines.append(f"## Case {case}")
        lines.append("")
        for contrast_label in sorted(per_case[case]):
            contrast = per_case[case][contrast_label]
            lines.append(f"### {contrast_label} (matched attempts: {contrast.get('matched_seed_attempts')})")
            lines.append("")
            lines.append("| Metric | n | Median | Mean | Min | Max | Increases | Ties | Decreases |")
            lines.append("|---|---|---|---|---|---|---|---|---|")
            for metric, summary in sorted((contrast.get("metrics") or {}).items()):
                def fmt(value):
                    return "unavailable" if value is None else f"{value:.6g}"
                lines.append(
                    f"| {metric} | {summary.get('n')} | {fmt(summary.get('median'))} | "
                    f"{fmt(summary.get('mean'))} | {fmt(summary.get('min'))} | "
                    f"{fmt(summary.get('max'))} | {summary.get('increases')} | "
                    f"{summary.get('ties')} | {summary.get('decreases')} |")
            lines.append("")
    if not synthetic:
        lines.append("Formal results remain empty until authorised execution under a frozen protocol.")
        lines.append("")
    return "\n".join(lines)


def write_report_bundle(report: dict, manifest: dict, output_dir: Path, *,
                        synthetic: bool = False, overwrite: bool = False) -> list[Path]:
    """Writes report.json, manifest.json and summary.md (fresh directory)."""
    output_dir = ensure_empty_output_dir(Path(output_dir))
    (output_dir / "report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (output_dir / "summary.md").write_text(
        markdown_summary(report.get("statistics", report), synthetic=synthetic), encoding="utf-8")
    if "observations" in report:
        rows = [dict(case=r["case"], config=r["config"], seed=r["seed"], status=r["status"], **r["metrics"])
                for r in report["observations"]]
        if rows:
            write_csv_rows(output_dir / "observations.csv", list(rows[0]), rows)
    manifest = dict(manifest, output_sha256=hash_tree(output_dir))
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return sorted(output_dir.iterdir())


def write_csv_rows(path: Path, fieldnames: list[str], rows: list[dict]) -> Path:
    path = Path(path)
    with path.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({col: row.get(col, "") for col in fieldnames})
    return path
