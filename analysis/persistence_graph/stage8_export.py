"""Thesis-ready results export for Stage 8 synthetic verification.

Produces CSV, JSON, Markdown and publication-quality vector SVG charts for
every results family listed in the research plan. Every artefact carries the
synthetic banner: these are *engineering demonstrations on a fictional
fixture*, never empirical Todo/Jellyfin/pilot findings.

No significance tests, p-values or confidence intervals are produced.
Undefined rates remain ``null`` with machine-readable reasons.
"""

from __future__ import annotations

import csv
import html
import io
import json
from pathlib import Path

from .stage6_cases import fingerprint_file
from .stage6_reporting import SYNTHETIC_BANNER, hash_tree
from .stage7_inputs import encode
from .stage8_orchestration import MANIFEST

EXPORT_MANIFEST = "thesis-export-manifest.json"

THESIS_TABLES = (
    "dataset-characteristics",
    "structural-dependencies",
    "persistence-operations",
    "writer-relationships",
    "graph-configurations",
    "community-statistics",
    "crossing-call-rates",
    "writer-separation",
    "independent-architectural-evaluation",
    "randomized-comparisons",
    "accuracy-measurements",
    "robustness-analysis",
    "statistical-summaries",
    "reproducibility-evidence",
)

TABLE_NOTES = {
    "dataset-characteristics": "Fictional Stage 8 ledger fixture; not a dataset characteristic of Todo, Jellyfin or MyMeetings.",
    "structural-dependencies": "Raw structural call-site counts and normalized S layer weights over unordered class pairs.",
    "persistence-operations": "Predicted and human-reference operation sites on the sealed synthetic fixture; D7 policy is synthetic.",
    "writer-relationships": "Writer identity is class + (context, mapped entity); exact set claims require complete review scope.",
    "graph-configurations": "Approved formulas G0..G4, Rule T and Rule E replays, with the G2-G1=0.25(Q-P) identity verified to 1e-12.",
    "community-statistics": "Per-case/configuration descriptive community shape across matched Leiden seeds.",
    "crossing-call-rates": "Structural crossing call sites over all resolved call sites; unaffected by Q weighting.",
    "writer-separation": "Optimization-related only: the Q layer optimizes shared-writer co-location, so separation cannot establish architectural improvement.",
    "independent-architectural-evaluation": "Independent labelled pairs only; ambiguous/unassigned classes are excluded and counted.",
    "randomized-comparisons": "1,000 size-preserving shuffles per primary partition; percentiles use the declared synthetic-linear convention (approval pending).",
    "accuracy-measurements": "One-to-one full-span matching under the declared synthetic policy; numerator, denominator, status and reason retained.",
    "robustness-analysis": "Weight-perturbation reversals, omissions, stability and pair frequencies; descriptive only.",
    "statistical-summaries": "Paired descriptive contrasts per case; seeds are matched repetitions, never independent systems; no inferential tests.",
    "reproducibility-evidence": "Framework and fixture identities, sealed input hash, canonical manifest digest and runtime versions.",
}

CHARTS = ("config-median-rates.svg", "paired-contrast-medians.svg", "size-control-differences.svg")


def _flatten(row: dict):
    for key, value in row.items():
        if (
            isinstance(value, dict)
            and {"value", "numerator", "denominator", "reason", "status"} <= value.keys()
        ):
            for subkey, item in value.items():
                yield key + "_" + subkey, item
        else:
            yield key, value


def csv_bytes(rows: list[dict], ident: dict) -> bytes:
    context = {k: ident[k] for k in ("schema", "case", "source_revision", "framework_revision")}
    rows = [dict(_flatten(row)) for row in rows]
    output = io.StringIO(newline="")
    fields = list(dict.fromkeys([*context, *(k for row in rows for k in row)]))
    writer = csv.DictWriter(output, fields, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({
            k: v if isinstance(v, str) else encode(v).decode().strip()
            for k, v in (context | row).items()
        })
    return output.getvalue().encode("utf-8")


def _table(rows: list[dict], name: str) -> list[dict]:
    banner = {"synthetic": True, "banner": SYNTHETIC_BANNER, "table": name}
    return [dict(banner, **row) for row in rows]


def build_tables(summary: dict, ident: dict, snapshot: dict) -> dict[str, list[dict]]:
    """Build the 14 thesis-result families from a validated Stage 8 summary."""
    tables: dict[str, list[dict]] = {}
    frame = snapshot["frame"]
    acc = summary["accuracy"]

    # 1. Dataset characteristics (fictional fixture only).
    tables["dataset-characteristics"] = _table([
        {"metric": key, "value": value, "scope": "fictional Stage 8 ledger fixture"}
        for key, value in sorted(summary["dataset"].items())
    ], "dataset-characteristics")
    labels_covered = summary["descriptive"]["per_config"]["A|G0"]["metrics"]["separation_rate"]["n"]
    tables["dataset-characteristics"].append(dict(
        synthetic=True, banner=SYNTHETIC_BANNER, table="dataset-characteristics",
        metric="eligible_labelled_same_module_pairs_per_attempt", value=labels_covered,
        scope="fictional Stage 8 ledger fixture",
    ))

    # 2. Structural dependencies (raw counts + normalized S weights).
    s_by_pair = {(row["class_a"], row["class_b"]): row["weight"]
                 for row in summary["normalized_s_layer"]}
    tables["structural-dependencies"] = _table([
        {"class_a": row["class_a"], "class_b": row["class_b"],
         "call_site_count": row["count"],
         "normalized_s_weight": s_by_pair.get((row["class_a"], row["class_b"]))}
        for row in summary["structural_raw"]
    ], "structural-dependencies")

    # 3. Persistence operations.
    ops = []
    for oid, op in sorted(frame["operations"].items()):
        ops.append({
            "operation_id": oid, "file": op["File"], "class_id": op["ClassId"],
            "context_id": op["ContextId"], "entity_id": op["EntityId"],
            "span": op["Span"], "family": op["Category"], "support_status": op["SupportStatus"],
        })
    tables["persistence-operations"] = _table(ops, "persistence-operations")

    # 4. Writer relationships (per-entity, both rules).
    writers = []
    for rule in ("T", "E"):
        for row in acc[rule]["recovery"]["entities"]:
            writers.append({
                "rule": rule, "entity": row["entity"], "status": row["status"],
                "eligible": row["eligible"], "exact": row["exact"],
                "writer_tp": row["writers"]["tp"], "writer_fp": row["writers"]["fp"],
                "writer_fn": row["writers"]["fn"],
                "writer_precision": row["writers"]["precision"],
                "writer_recall": row["writers"]["recall"],
                "writer_f1": row["writers"]["f1"],
                "reference_sites": row["reference"], "predicted_sites": row["prediction"],
            })
    tables["writer-relationships"] = _table(writers, "writer-relationships")

    # 5. Graph configurations.
    configs = []
    for cfg, rule, formula in (
        ("G0", "S", "G0 = S"),
        ("G1", "T", "G1 = 0.50S + 0.50P"),
        ("G2", "T", "G2 = 0.50S + 0.25P + 0.25Q"),
        ("G3", "T", "G3 = 0.75S + 0.125P + 0.125Q"),
        ("G4", "T", "G4 = 0.25S + 0.375P + 0.375Q"),
        ("E-G1", "E", "G1 = 0.50S + 0.50P (Rule E replay)"),
        ("E-G2", "E", "G2 = 0.50S + 0.25P + 0.25Q (Rule E replay)"),
    ):
        configs.append({
            "config": cfg, "rule": rule, "formula": formula,
            "identity_max_deviation": summary["identity_max_deviation"],
            "identity_tolerance": 1e-12,
            "layers_available": summary["layer_availability"],
        })
    tables["graph-configurations"] = _table(configs, "graph-configurations")

    # 6-9. Community statistics, crossing rates, writer separation, architectural evaluation.
    def metric_columns(prefix: str, stats: dict) -> dict:
        return {f"{prefix}_{k}": v for k, v in sorted(stats.items()) if k != "differences"}

    community, crossing, separation, architecture = [], [], [], []
    for key, bucket in sorted(summary["descriptive"]["per_config"].items()):
        case, config = key.split("|", 1)
        metrics = bucket["metrics"]
        base = {"synthetic_case": case, "config": config, "success": bucket["success"],
                "failure": bucket["failure"], "unavailable": bucket["unavailable"]}
        community.append(dict(
            base, collapsed=bucket.get("collapsed"),
            **metric_columns("split_rate", metrics["split_rate"]),
            **metric_columns("largest_share", metrics["largest_share"]),
            **metric_columns("singleton_share_of_communities",
                             metrics["singleton_share_of_communities"]),
        ))
        crossing.append(dict(base, **metric_columns("crossing_rate", metrics["crossing_rate"])))
        separation.append(dict(
            base,
            **metric_columns("writer_split_rate", metrics["split_rate"]),
            **metric_columns("reader_separation_rate", metrics["reader_separation_rate"]),
            interpretation="optimization-related; not evidence of architectural improvement",
        ))
        architecture.append(dict(
            base,
            **metric_columns("separation_rate", metrics["separation_rate"]),
            **metric_columns("mixing_rate", metrics["mixing_rate"]),
            scope="unambiguous independently labelled pairs only",
        ))
    tables["community-statistics"] = _table(community, "community-statistics")
    tables["crossing-call-rates"] = _table(crossing, "crossing-call-rates")
    tables["writer-separation"] = _table(separation, "writer-separation")
    tables["independent-architectural-evaluation"] = _table(architecture, "independent-architectural-evaluation")

    # 10. Randomized comparisons.
    tables["randomized-comparisons"] = _table([
        {
            "synthetic_case": row["case_code"], "config": row["config"], "seed": row["seed"],
            "metric": row["metric"], **(row["control"] | {"control_seed": row["control"]["seed"]}),
            "interpolation": summary["interpolation"],
            "interpolation_status": "declared synthetic choice; approval pending",
        }
        for row in sorted(summary["randomized"],
                          key=lambda r: (r["case_code"], r["config"], r["seed"], r["metric"]))
    ], "randomized-comparisons")

    # 11. Accuracy measurements.
    accuracy_rows = []
    for rule in ("T", "E"):
        for category, row in acc[rule]["sites"]["micro"].items():
            estimate = acc[rule]["design"][category]
            accuracy_rows.append({
                "rule": rule, "category": category, "scope": "reviewed files",
                "tp": row["tp"], "fp": row["fp"], "fn": row["fn"],
                "precision": row["precision"], "recall": row["recall"], "f1": row["f1"],
                "design_status": estimate["status"],
                "design_reason": estimate["reason"],
                "weighted_estimate": estimate["estimated"],
            })
        accuracy_rows.append({
            "rule": rule, "category": "FileLevel", "scope": "reviewed files",
            **acc[rule]["sites"]["file_accuracy"],
            "file_agreement": acc[rule]["sites"]["file_agreement"],
        })
    tables["accuracy-measurements"] = _table(accuracy_rows, "accuracy-measurements")

    # 12. Robustness analysis.
    robustness_rows = [
        {"kind": "reversal", "case": r["case"], "seed": r["seed"], "metric": r["metric"],
         "baseline": r["baseline"], "deltas": r["deltas"], "reversal": r["reversal"],
         "reason": r["reason"]}
        for r in summary["reversals"]
    ]
    robustness_rows.append({
        "kind": "identity", "identity_max_deviation": summary["identity_max_deviation"],
        "tolerance": 1e-12, "graph_identity": summary["graph_identity"],
    })
    tables["robustness-analysis"] = _table(robustness_rows, "robustness-analysis")

    # 13. Statistical summaries (descriptive only; no significance tests).
    stat_rows = []
    for key, bucket in sorted(summary["descriptive"]["per_config"].items()):
        for metric, stats in sorted(bucket["metrics"].items()):
            stat_rows.append({"kind": "per_config", "case": bucket["case"],
                              "config": bucket["config"], "metric": metric,
                              **{k: v for k, v in stats.items() if k not in ("differences", "seeds")}})
    for case, contrasts in sorted(summary["paired"]["per_case"].items()):
        for label, contrast in sorted(contrasts.items()):
            for metric, stats in sorted(contrast["metrics"].items()):
                stat_rows.append({"kind": "paired_contrast", "case": case,
                                  "contrast": label, "metric": metric,
                                  "matched_seed_attempts": contrast["matched_seed_attempts"],
                                  "n": stats["n"], "median": stats["median"], "mean": stats["mean"],
                                  "min": stats["min"], "max": stats["max"], "range": stats["range"],
                                  "increases": stats["increases"], "ties": stats["ties"],
                                  "decreases": stats["decreases"],
                                  "percentage_point_median": stats.get("percentage_point_median")})
    tables["statistical-summaries"] = _table(
        stat_rows,
        "statistical-summaries",
    )

    # 14. Reproducibility evidence.
    tables["reproducibility-evidence"] = _table([{
        "evidence": "stage8-identity",
        "schema": ident["schema"],
        "framework_revision": ident["framework_revision"],
        "code_sha256": ident["code_sha256"],
        "source_revision": ident["source_revision"],
        "protocol_fingerprint": ident["protocol"],
        "protocol_status": ident["protocol_status"],
        "snapshot_sha256": summary["snapshot_sha256"],
        "ledger_sha256": summary["ledger_sha256"],
        "extraction_sha256": summary["extraction_sha256"],
        "graph_sha256": summary["graph_sha256"],
        "python_version": ident["runtime"]["python_version"],
        "igraph_version": ident["runtime"]["igraph_version"],
        "status_counts": summary["status_counts"],
        "formal_execution_allowed": False,
    }], "reproducibility-evidence")

    if set(tables) != set(THESIS_TABLES):
        raise ValueError("thesis export table set is incomplete")
    return tables


def _esc(text) -> str:
    return html.escape(str(text), quote=True)


def _fmt(value) -> str:
    if value is None:
        return "unavailable"
    if isinstance(value, float):
        return f"{value:.5g}"
    if isinstance(value, (dict, list)):
        return _esc(encode(value).decode().strip())
    return _esc(value)


def _svg_header(title: str, subtitle: str, width: int, height: int) -> list[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{_esc(title)}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        f'<text x="36" y="34" font-family="DejaVu Sans, Arial, sans-serif" font-size="17" '
        f'font-weight="bold" fill="#1a202c">{_esc(title)}</text>',
        f'<text x="36" y="55" font-family="DejaVu Sans, Arial, sans-serif" font-size="10" '
        f'fill="#c05621" font-weight="bold">{_esc(SYNTHETIC_BANNER)}</text>',
        f'<text x="36" y="72" font-family="DejaVu Sans, Arial, sans-serif" font-size="11" '
        f'fill="#4a5568">{_esc(subtitle)}</text>',
    ]


def grouped_bar_svg(title: str, subtitle: str, categories: list[str],
                    series: list[tuple[str, str, list[float | None]]],
                    y_label: str, *, width: int = 960, height: int = 460) -> bytes:
    """Publication-quality deterministic vector grouped bar chart (signed values).

    Positive and negative values share a true zero baseline; a negative value
    is drawn downward from zero and labelled below its bar, never silently
    clipped to a zero-height bar.
    """
    left, right, top, bottom = 90, 36, 105, 95
    plot_w, plot_h = width - left - right, height - top - bottom
    all_values = [v for _name, _color, values in series for v in values if v is not None]
    raw_min, raw_max = min(all_values, default=0.0), max(all_values, default=1.0)
    ymin = raw_min * 1.18 if raw_min < 0 else 0.0
    ymax = raw_max * 1.18 if raw_max > 0 else (0.0 if ymin < 0 else 1.0)
    span = ymax - ymin if ymax > ymin else 1.0

    def y_of(value: float) -> float:
        return top + plot_h - (value - ymin) / span * plot_h

    zero_y = y_of(0.0)
    lines = _svg_header(title, subtitle, width, height)
    for tick in range(5):
        value = ymin + span * tick / 4
        y = y_of(value)
        lines.append(f'<line x1="{left}" y1="{y:.1f}" x2="{width-right}" y2="{y:.1f}" '
                     'stroke="#e2e8f0" stroke-width="1"/>')
        lines.append(f'<text x="{left-10}" y="{y+4:.1f}" text-anchor="end" '
                     f'font-family="DejaVu Sans, Arial, sans-serif" font-size="10" fill="#4a5568">{value:.3g}</text>')
    lines.append(f'<line x1="{left}" y1="{zero_y:.1f}" x2="{width-right}" y2="{zero_y:.1f}" '
                 'stroke="#2d3748" stroke-width="1.2"/>')
    lines.append(f'<text x="16" y="{top+plot_h/2:.1f}" transform="rotate(-90 16 {top+plot_h/2:.1f})" '
                 f'text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-size="11" '
                 f'fill="#2d3748">{_esc(y_label)}</text>')
    slot = plot_w / max(len(categories), 1)
    bar_w = slot * 0.72 / max(len(series), 1)
    for i, category in enumerate(categories):
        cx = left + slot * (i + 0.5)
        lines.append(f'<text x="{cx:.1f}" y="{top+plot_h+20}" text-anchor="middle" '
                     f'font-family="DejaVu Sans, Arial, sans-serif" font-size="11" '
                     f'fill="#2d3748">{_esc(category)}</text>')
        for j, (_name, color, values) in enumerate(series):
            value = values[i] if i < len(values) else None
            if value is None:
                continue
            bx = left + slot * i + slot * 0.14 + j * bar_w
            by = y_of(value)
            bh = abs(zero_y - by)
            top_y = min(zero_y, by)
            lines.append(f'<rect x="{bx:.1f}" y="{top_y:.1f}" width="{bar_w*0.92:.1f}" '
                         f'height="{bh:.1f}" fill="{color}"/>')
            label_y = (top_y - 4) if value >= 0 else (top_y + bh + 10)
            lines.append(f'<text x="{bx+bar_w*0.46:.1f}" y="{label_y:.1f}" text-anchor="middle" '
                         f'font-family="DejaVu Sans, Arial, sans-serif" font-size="8" '
                         f'fill="#2d3748">{value:.3g}</text>')
    legend_y = height - 40
    for idx, (name, color, _values) in enumerate(series):
        x = left + idx * 220
        lines.append(f'<rect x="{x}" y="{legend_y-10}" width="12" height="12" fill="{color}"/>')
        lines.append(f'<text x="{x+18}" y="{legend_y}" font-family="DejaVu Sans, Arial, sans-serif" '
                     f'font-size="10" fill="#2d3748">{_esc(name)}</text>')
    lines.append('</svg>')
    return ("\n".join(lines) + "\n").encode("utf-8")


def paired_difference_svg(summary: dict, ident: dict) -> bytes:
    """Median paired differences with observed min-max ranges (no CI/p-value)."""
    contrasts = ("G1-G0", "G2-G1", "G2-G0")
    metrics = ("crossing_rate", "split_rate", "separation_rate", "mixing_rate")
    case = "A"
    rows = []
    for label in contrasts:
        for metric in metrics:
            stats = summary["paired"]["per_case"][case][label]["metrics"][metric]
            rows.append((label, metric, stats["median"], stats["min"], stats["max"], stats["n"]))
    finite = [v for r in rows for v in r[2:5] if v is not None]
    lo = min(finite, default=-1.0) * 1.2
    hi = max(finite, default=1.0) * 1.2
    span = hi - lo if hi > lo else 1.0
    width, height, left, right, top, bottom = 1020, 520, 150, 40, 105, 60
    plot_w, plot_h = width - left - right, height - top - bottom
    zero_x = left + (0 - lo) / span * plot_w
    lines = _svg_header(
        "Paired median differences (synthetic case A, matched seeds)",
        "Difference in rate (higher - lower); whiskers show observed min-max, not confidence intervals",
        width, height,
    )
    for tick in range(5):
        value = lo + span * tick / 4
        x = left + plot_w * tick / 4
        lines.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{top+plot_h}" '
                     'stroke="#e2e8f0" stroke-width="1"/>')
        lines.append(f'<text x="{x:.1f}" y="{top+plot_h+18}" text-anchor="middle" '
                     f'font-family="DejaVu Sans, Arial, sans-serif" font-size="10" '
                     f'fill="#4a5568">{value:.3g}</text>')
    lines.append(f'<line x1="{zero_x:.1f}" y1="{top}" x2="{zero_x:.1f}" y2="{top+plot_h}" '
                 'stroke="#2d3748" stroke-width="1.5"/>')
    row_h = plot_h / max(len(rows), 1)
    for i, (label, metric, median, low, high, n) in enumerate(rows):
        cy = top + row_h * (i + 0.5)
        lines.append(f'<text x="{left-10}" y="{cy+4:.1f}" text-anchor="end" '
                     f'font-family="DejaVu Sans, Arial, sans-serif" font-size="10" '
                     f'fill="#2d3748">{_esc(label)} / {_esc(metric)} (n={n})</text>')
        if median is None or low is None or high is None:
            continue
        x1 = left + (low - lo) / span * plot_w
        x2 = left + (high - lo) / span * plot_w
        xm = left + (median - lo) / span * plot_w
        lines.append(f'<line x1="{x1:.1f}" y1="{cy:.1f}" x2="{x2:.1f}" y2="{cy:.1f}" '
                     'stroke="#718096" stroke-width="2"/>')
        lines.append(f'<circle cx="{xm:.1f}" cy="{cy:.1f}" r="5" fill="#2b6cb0"/>')
    lines.append('</svg>')
    return ("\n".join(lines) + "\n").encode("utf-8")


def build_charts(summary: dict, ident: dict) -> dict[str, bytes]:
    per_config = summary["descriptive"]["per_config"]
    configs = [cfg for key in sorted(per_config) if key.startswith("A|") for cfg in [key.split("|")[1]]]
    series = []
    for metric, label, color in (
        ("crossing_rate", "Crossing call-site rate", "#2b6cb0"),
        ("split_rate", "Writer split rate (optimization-related)", "#c05621"),
        ("largest_share", "Largest community share", "#2f855a"),
    ):
        series.append((label, color, [
            per_config[f"A|{cfg}"]["metrics"][metric]["median"] for cfg in configs
        ]))
    charts = {
        "config-median-rates.svg": grouped_bar_svg(
            "Median rates by graph configuration (synthetic fixture)",
            "Medians over 10 matched Leiden seeds; synthetic case A; 1,000-shuffle percentiles approval pending",
            configs, series, "Rate",
        ),
        "paired-contrast-medians.svg": paired_difference_svg(summary, ident),
    }
    controls = [r for r in summary["randomized"] if r["case_code"] == "A" and r["metric"] == "split_rate"]
    controls.sort(key=lambda r: (r["config"], r["seed"]))
    charts["size-control-differences.svg"] = grouped_bar_svg(
        "Size-preserving randomization: observed minus shuffle mean (writer split rate)",
        "Synthetic case A, primary configurations only; 1,000 size-preserving shuffles per partition",
        [f"{r['config']}-s{r['seed']}" for r in controls],
        [("Observed - shuffle mean", "#6b46c1", [r["control"]["difference"] for r in controls])],
        "Difference in writer split rate",
        width=1020, height=430,
    )
    return charts


def markdown_export(tables: dict[str, list[dict]], ident: dict, package_manifest: str) -> bytes:
    lines = [
        "# Thesis results export (synthetic verification)",
        "",
        f"> **{SYNTHETIC_BANNER}**",
        "",
        "This export demonstrates the thesis-ready CSV/JSON/Markdown/chart layout on the "
        "frozen fictional Stage 8 fixture. **No empirical Todo, Jellyfin or pilot results "
        "are present.** Formal execution remains blocked.",
        "",
        f"Framework commit: `{ident['framework_revision']}`  ",
        f"Fixture: `{ident['case']}` (`{ident['source_revision']}`)  ",
        f"Protocol fingerprint: `{ident['protocol']}`  ",
        f"Verified Stage 8 package manifest: `{package_manifest}`",
        "",
        "## Table index",
        "",
        "| Table | Rows | Notes |",
        "|---|---:|---|",
    ]
    for name in THESIS_TABLES:
        lines.append(f"| `{name}.csv` | {len(tables[name])} | {TABLE_NOTES[name]} |")
    lines.append("")
    for name in THESIS_TABLES:
        rows = tables[name]
        lines += [f"## {name}", "", TABLE_NOTES[name], ""]
        if not rows:
            lines += ["_No rows._", ""]
            continue
        columns = list(dict.fromkeys(k for row in rows for k in row))
        preview = columns[:10]
        lines.append("| " + " | ".join(preview) + " |")
        lines.append("|" + "|".join("---" for _ in preview) + "|")
        for row in rows[:12]:
            lines.append("| " + " | ".join(_fmt(row.get(c)) for c in preview) + " |")
        if len(rows) > 12:
            lines.append("")
            lines.append(f"_Showing 12 of {len(rows)} rows; see `{name}.csv` for the complete table._")
        lines.append("")
    lines += [
        "## Charts",
        "",
        *[f"- `charts/{name}`" for name in CHARTS],
        "",
        "Charts are deterministic vector SVG figures. No significance tests, p-values or "
        "confidence intervals are computed; percentile interpolation remains a declared "
        "synthetic choice pending researcher approval.",
        "",
    ]
    return ("\n".join(lines)).encode("utf-8")


def export_thesis_bundle(summary: dict, ident: dict, snapshot: dict,
                         output_dir: Path, package_manifest: str) -> dict:
    """Write all CSV/JSON/Markdown/SVG thesis-ready views into a fresh directory."""
    output_dir = Path(output_dir)
    if output_dir.exists() and any(output_dir.iterdir()):
        raise FileExistsError("thesis export output must be a fresh directory")
    output_dir.mkdir(parents=True, exist_ok=True)
    tables = build_tables(summary, ident, snapshot)
    for name in THESIS_TABLES:
        with (output_dir / f"{name}.csv").open("xb") as handle:
            handle.write(csv_bytes(tables[name], ident))
    payload = {
        "banner": SYNTHETIC_BANNER,
        "synthetic": True,
        "identity": ident,
        "package_manifest_sha256": package_manifest,
        "table_notes": TABLE_NOTES,
        "tables": {name: tables[name] for name in THESIS_TABLES},
    }
    with (output_dir / "thesis-results.json").open("xb") as handle:
        handle.write(encode(payload))
    with (output_dir / "thesis-results.md").open("xb") as handle:
        handle.write(markdown_export(tables, ident, package_manifest))
    charts = build_charts(summary, ident)
    (output_dir / "charts").mkdir(exist_ok=False)
    for name, content in charts.items():
        with (output_dir / "charts" / name).open("xb") as handle:
            handle.write(content)
    manifest = {
        "banner": SYNTHETIC_BANNER,
        "synthetic": True,
        "identity": ident,
        "package_manifest_sha256": package_manifest,
        "tables": list(THESIS_TABLES),
        "charts": list(CHARTS),
        "hashes": hash_tree(output_dir),
    }
    with (output_dir / EXPORT_MANIFEST).open("xb") as handle:
        handle.write(encode(manifest))
    return {
        "status": "SYNTHETIC_EXPORT",
        "manifest": fingerprint_file(output_dir / EXPORT_MANIFEST),
        "tables": len(THESIS_TABLES),
        "charts": len(CHARTS),
        "files": len(hash_tree(output_dir)),
    }


def validate_export(output_dir: Path, ident: dict) -> str:
    """Read-only hash verification of a thesis export bundle."""
    root = Path(output_dir)
    manifest = json.loads((root / EXPORT_MANIFEST).read_bytes())
    if manifest["identity"] != ident or manifest["synthetic"] is not True:
        raise ValueError("incompatible or non-synthetic thesis export")
    hashes = hash_tree(root)
    digest = hashes.pop(EXPORT_MANIFEST)
    if hashes != manifest["hashes"]:
        raise ValueError("thesis export hash mismatch")
    return digest
