"""Descriptive diagnostics over matched repetitions of one application revision."""

import statistics
from itertools import combinations

from .accuracy import rate
from .graph_compare import build_comparison_report, layers_identical
from .membership import comembership_differences
from .paired_statistics import PRIMARY_CONTRASTS, paired_contrasts, per_config_summary
from .randomization import partition_controls

WEIGHTS = ("G3", "G2", "G4")
EFFECTS = (
    *PRIMARY_CONTRASTS,
    ("G3", "G0"),
    ("G4", "G0"),
    ("G3", "G1"),
    ("G4", "G1"),
    ("G4", "G2"),
    ("G3", "G2"),
    ("E-G2", "E-G1"),
    ("G1", "E-G1"),
    ("G2", "E-G2"),
)


def graph_checks(inputs, layers, configs):
    reports = [build_comparison_report(layers, configs, tolerance=t) for t in (1e-12, 1e-13, 1e-11)]
    for stats in reports[0]["identity"].values():
        dev = stats["identity_max_deviation"]
        if (dev is not None and dev > 1e-12) or stats["g1_g2_support_equal"] is False:
            raise ValueError("mixture identity failed")
    same_access = all(inputs.accesses_of("E", c) == inputs.accesses_of("T", c) for c in inputs.class_ids)
    if same_access and (layers.p_e != layers.p_t or configs.g1_e != configs.g1_t):
        raise ValueError("identical accesses must preserve P and G1")
    return {"same_access": same_access, "comparisons": reports}


def stability(partitions, graphs):
    """Audit weight changes separately from membership changes. No cross-case joins."""
    by_key = {}
    if len({(p.case, p.revision, p.classes) for p in partitions}) > 1:
        raise ValueError("incompatible partitions")
    for p in partitions:
        key = p.config, p.seed
        if key in by_key or graphs[p.config] is None:
            raise ValueError("duplicate run or unavailable graph")
        by_key[key] = p
    rows = []
    for a, b in combinations(graphs, 2):
        exact = graphs[a] is not None and graphs[a] == graphs[b]
        equal = layers_identical(graphs[a], graphs[b])
        for seed in range(1, 11):
            left, right = by_key.get((a, seed)), by_key.get((b, seed))
            if not left or not right:
                continue
            changed, total, _ = comembership_differences(left.membership, right.membership)
            if exact and changed:
                raise ValueError("identical graph changed deterministic co-membership")
            rows.append(
                {
                    "first": a,
                    "second": b,
                    "seed": seed,
                    "exact_weights": exact,
                    "within_tolerance": equal,
                    "equivalent": not changed,
                    "change": rate(changed, total),
                }
            )
    return rows


def frequencies(partitions, inventories):
    """Yield one row per entity-specific unordered pair and configuration."""
    by_config = {}
    for p in partitions:
        by_config.setdefault(p.config, []).append(p)
    for config, writers in inventories.items():
        runs = by_config.get(config, [])
        groups = [dict(zip(p.classes, p.membership)) for p in runs]
        for entity, owners in sorted(writers.items()):
            for a, b in combinations(sorted(set(owners)), 2):
                hits = sum(g[a] == g[b] for g in groups)
                yield {
                    "config": config,
                    "entity": entity,
                    "first": a,
                    "second": b,
                    "successful_seeds": sorted(p.seed for p in runs),
                    "together": rate(hits, len(runs), "no_successful_seeds"),
                }


def summarize(observations, names):
    stats = per_config_summary(observations, names)
    for key, bucket in stats["per_config"].items():
        rows = [r for r in observations if key == r["case"] + "|" + r["config"] and r["status"] == "success"]
        bucket["collapsed"] = sum(bool(r.get("diagnostics", {}).get("collapsed")) for r in rows)
        for metric, summary in bucket["metrics"].items():
            values = [r["metrics"][metric] for r in rows if r["metrics"].get(metric) is not None]
            summary["sample_sd"] = statistics.stdev(values) if len(values) > 1 else None
            summary["sd_reason"] = None if len(values) > 1 else "fewer_than_two_values"
            summary["reason"] = None if values else "no_successful_values"
    paired = paired_contrasts(observations, names, EFFECTS, rate_metrics=tuple(names))
    reversals = []
    for case, contrasts in paired["per_case"].items():
        for contrast in contrasts.values():
            for summary in contrast["metrics"].values():
                summary["absolute"] = [abs(d) for d in summary["differences"]]
        for baseline in ("G0", "G1"):
            for metric in names:
                vectors = {cfg: contrasts[cfg + "-" + baseline]["metrics"][metric] for cfg in WEIGHTS}
                changes = {cfg: dict(zip(v["seeds"], v["differences"])) for cfg, v in vectors.items()}
                for seed in range(1, 11):
                    deltas = {cfg: vec.get(seed) for cfg, vec in changes.items()}
                    valid = [v for v in deltas.values() if v is not None]
                    reversal = min(valid) < -1e-12 and max(valid) > 1e-12 if len(valid) == 3 else None
                    reversals.append(
                        {
                            "case": case,
                            "seed": seed,
                            "metric": metric,
                            "baseline": baseline,
                            "deltas": deltas,
                            "reversal": reversal,
                            "reason": None if reversal is not None else "missing_matched_weight",
                        }
                    )
    return {"descriptive": stats, "paired": paired, "reversals": reversals}


def controls(*args, interpolation, **kwargs):
    if interpolation not in (None, "synthetic-linear", "type-7"):
        raise ValueError("unknown interpolation")
    rows = partition_controls(*args, **kwargs)
    for item in rows.values():
        if interpolation is None:
            item["percentile_2_5"] = item["percentile_97_5"] = None
        item["interpolation"] = interpolation or "pending"
        item["reason"] = None if item["n_valid"] else "empty_denominator"
    return rows
