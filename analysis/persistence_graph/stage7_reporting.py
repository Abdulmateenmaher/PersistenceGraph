"""Human-readable views of the full versioned result. Strict deterministic serialization."""

import csv
import io
from pathlib import Path

from .stage6_cases import fingerprint_file
from .stage6_reporting import SYNTHETIC_BANNER, hash_tree
from .stage7_inputs import CASE, encode


def tables(result):
    views = {}

    def add(name, **values):
        views.setdefault(name, []).append(values)

    for rule, section in result["extraction"].items():
        sites = section["sites"]
        for category, row in sites["micro"].items():
            add("category-accuracy", rule=rule, category=category, **row)
            estimate = section["design"][category]
            add(
                "weighted-estimates",
                rule=rule,
                category=category,
                observed=estimate["observed"],
                status=estimate["status"],
                reason=estimate["reason"],
                strata=estimate["strata"],
                **(estimate["estimated"] or {}),
            )
        for path, detail in sites["files"].items():
            add(
                "file-level-accuracy",
                rule=rule,
                file=path,
                verdict=detail["status"],
                explicit_negative=detail.get("explicit_negative"),
                flags=detail.get("flags"),
                counts=detail["sites"]["Overall"] if detail["sites"] else None,
            )
        for row in section["recovery"]["entities"]:
            base = {"rule": rule, "entity": row["entity"], "status": row["status"]}
            add(
                "writer-recovery",
                **base,
                **row["writers"],
                supported_recall=row["supported_recall"],
                reference_sites=row["reference"],
                predicted_sites=row["prediction"],
            )
            add(
                "writer-pair-recovery",
                **base,
                **row["pairs"],
                reference_pairs=row["reference_pairs"],
                predicted_pairs=row["predicted_pairs"],
            )
            add(
                "writer-set-recovery",
                **base,
                **{
                    k: row[k]
                    for k in ("eligible", "exact", "exclusion", "confirmed_empty", "missing", "additional")
                },
            )
    for item in result["ledger"]:
        if item["status"] != "success":
            continue
        add(
            "architectural-validity",
            **{k: item[k] for k in ("config", "rule", "seed", "attempt", "membership_hash")},
            **item["architecture"],
        )
    for key, name in (
        ("rescoring", "fixed-partition-rescoring"),
        ("randomized", "randomized-comparison"),
        ("frequencies", "writer-pair-frequency"),
        ("rebuilt", "rebuilt-comparison"),
    ):
        for row in result[key]:
            if key == "randomized":
                row = dict(row)
                values = row.pop("control")
                values = dict(values)
                values["shuffle_seed"] = values.pop("seed")
                row.update(values)
            add(name, **row)
    for row in result["statistics"]["reversals"]:
        add("robustness-summary", **row)
    for section in ("paired", "explicit", "size_adjusted"):
        for contrast, summary in result["statistics"][section]["per_case"][CASE].items():
            for metric, stats in summary["metrics"].items():
                add("matched-seed-statistics", section=section, contrast=contrast, metric=metric, **stats)
    return views


def csv_bytes(rows, identity):
    context = {k: identity[k] for k in ("schema", "case", "source_revision", "framework_revision")}

    def flatten(row):
        for key, value in row.items():
            if (
                isinstance(value, dict)
                and {"value", "numerator", "denominator", "reason", "status"} <= value.keys()
            ):
                for subkey, item in value.items():
                    yield key + "_" + subkey, item
            else:
                yield key, value

    rows = [dict(flatten(row)) for row in rows]
    output = io.StringIO(newline="")
    fields = list(dict.fromkeys([*context, *(k for row in rows for k in row)]))
    writer = csv.DictWriter(output, fields, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow(
            {k: v if isinstance(v, str) else encode(v).decode().strip() for k, v in (context | row).items()}
        )
    return output.getvalue().encode()


def markdown(result):
    lines = [
        "# Stage 7 synthetic verification",
        "",
        SYNTHETIC_BANNER,
        "",
        f"Framework {result['identity']['framework_revision']}",
        f"Source {result['identity']['source_revision']} (fictional case)",
        "",
        "## Extraction in reviewed files",
        "",
        "|Rule|Site TP / FP / FN|Weighted site TP / FP / FN|Writers TP / FP / FN|Exact / eligible|",
        "|---|---|---|---|---|",
    ]

    def counts(row):
        return " / ".join(format(row[k], ".6g") for k in ("tp", "fp", "fn")) if row else "unavailable"

    for rule, section in result["extraction"].items():
        rec = section["recovery"]
        lines.append(
            f"|{rule}|{counts(section['sites']['micro']['Overall'])}|"
            f"{counts(section['design']['Overall']['estimated'])}|{counts(rec['writers'])}|"
            f"{rec['sets']['exact']} / {rec['sets']['eligible']}|"
        )
    labels = result["labels"]
    lines += [
        "",
        (
            "These are within-rule counts. Unsupported confirmed intent contributes to coverage. "
            "The independent file design applies only to site totals. No independent reviewer participated."
        ),
        "",
        "## Partition and validity checks",
        "",
        (
            f"{sum(x['status'] == 'success' for x in result['ledger'])} successful attempts of {len(result['ledger'])}. "
            f"{len(result['rescoring'])} fixed comparisons and {len(result['randomized']) // 4} primary controls."
        ),
        (
            f"Independent fixture labels cover {labels['labelled_count']} of {labels['class_count']} nodes. "
            f"{labels['ambiguous_count']} ambiguous and {labels['unassigned_count']} unassigned."
        ),
        "",
        "|Configuration|Success|Failed|Unavailable|Median split|Median crossing|Median separation|Median mixing|",
        "|---|---|---|---|---|---|---|---|",
    ]
    for row in result["statistics"]["descriptive"]["per_config"].values():
        medians = [
            row["metrics"][k]["median"]
            for k in ("split_rate", "crossing_rate", "separation_rate", "mixing_rate")
        ]
        lines.append(
            f"|{row['config']}|{row['success']}|{row['failure']}|{row['unavailable']}|"
            + "|".join("unavailable" if x is None else f"{x:.5g}" for x in medians)
            + "|"
        )
    lines += [
        "",
        (
            "Writer splits and structural crossings reuse construction evidence. "
            "Neither establishes architectural improvement. Module results use only unambiguous labels."
        ),
        (
            "Seeds and shuffles describe one fixture. Percentiles use an explicit synthetic convention. "
            "Formal scoring remains blocked. See stage7-summary.json for counts, reasons and matched comparisons."
        ),
    ]
    return ("\n".join(lines) + "\n").encode()


def export(root: Path, result, lock):
    def put(name, payload):
        with (root / name).open("xb") as out:
            out.write(payload)

    identity = result["identity"]
    put("stage7-summary.json", encode(result))
    put("stage7-summary.md", markdown(result))
    for name, rows in tables(result).items():
        put(name + ".csv", csv_bytes(rows, identity))
    events = [
        dict(type="site", rule=rule, **r)
        for rule, s in result["extraction"].items()
        for r in s["sites"]["audit"]
    ]
    events += [dict(type="attempt", **r) for r in result["ledger"] if r["status"] != "success"]
    put("evaluation-diagnostics.jsonl", b"".join(encode(dict(event, identity=identity)) for event in events))
    manifest = {
        "identity": identity,
        "lock": lock,
        "hashes": hash_tree(root),
        "inputs_hash": result["inputs_hash"],
        "counts": {k: len(result[k]) for k in ("ledger", "rescoring", "randomized", "rebuilt")},
    }
    put("evaluation-manifest.json", encode(manifest))
    return fingerprint_file(root / "evaluation-manifest.json")
