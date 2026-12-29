"""Paired statistical aggregation (Stage 6, Proposal Section 4.9).

Rules enforced here:
- the application revision (case) is the unit of analysis; Leiden seeds are
  matched repetitions within a case, NEVER independent software systems
  (no pseudoreplication, no cross-case pooling into a single sample);
- only successful attempts for the same case and seed are paired;
- each contrast reports matched counts, individual differences, median,
  mean, min/max (range) and numbers of increases / ties / decreases;
  rate differences are also expressed in percentage points;
- membership change = fraction of unordered class pairs whose
  co-membership changes between the paired partitions;
- missing/unavailable observations stay missing (None), never zero-filled;
- NO significance tests are computed: the approved methodology is
  descriptive for two purposively selected cases.
"""

from __future__ import annotations

import statistics
import math

from .membership import comembership_differences

UNIT_OF_ANALYSIS = "case (one application revision); seeds are matched repetitions, not independent systems"

# Primary paired contrasts (Proposal Table 2 / Section 4.9).
PRIMARY_CONTRASTS = (("G1", "G0"), ("G2", "G1"), ("G2", "G0"))


def _summarize_differences(differences: list[float], *, tie_tolerance: float = 1e-12) -> dict:
    if not differences:
        return {"n": 0, "range": None, "unavailable_reason": "no matched values", "median": None, "mean": None, "min": None, "max": None,
                "increases": 0, "ties": 0, "decreases": 0, "differences": []}
    increases = sum(1 for d in differences if d > tie_tolerance)
    decreases = sum(1 for d in differences if d < -tie_tolerance)
    return {
        "n": len(differences), "range": max(differences)-min(differences),
        "median": statistics.median(differences),
        "mean": statistics.fmean(differences),
        "min": min(differences), "max": max(differences),
        "increases": increases, "ties": len(differences) - increases - decreases,
        "decreases": decreases,
        "differences": list(differences),
    }


def _validate_observations(observations, metric_names):
    unique = set()
    revisions = {}
    for obs in observations:
        key = obs["case"], obs["config"], obs["seed"]
        if key in unique or type(obs["seed"]) is not int:
            raise ValueError("duplicate observation or invalid seed")
        unique.add(key)
        if revisions.setdefault(obs["case"], obs.get("revision")) != obs.get("revision"):
            raise ValueError("cannot pool different revisions")
        for m in metric_names:
            v = (obs.get("metrics") or {}).get(m)
            if v is not None and (type(v) not in (int, float) or not math.isfinite(v)):
                raise ValueError("metrics must be finite numbers or unavailable")


def per_config_summary(observations: list[dict], metric_names: list[str]) -> dict:
    """Per (case, config) descriptive summary across seeds.

    Each observation: {case, config, seed, status, metrics: {name: float|None},
    membership?}. Failed/unavailable attempts are counted, not dropped."""
    _validate_observations(observations, metric_names)
    grouped: dict[tuple[str, str], dict] = {}
    for obs in observations:
        key = (obs.get("case", ""), obs.get("config", ""))
        bucket = grouped.setdefault(key, {"success": 0, "failure": 0, "unavailable": 0,
                                          "other": 0, "values": {m: [] for m in metric_names}})
        status = obs.get("status", "")
        if status == "success":
            bucket["success"] += 1
            for metric in metric_names:
                value = (obs.get("metrics") or {}).get(metric)
                if value is not None:
                    bucket["values"][metric].append(value)
        elif status == "failure":
            bucket["failure"] += 1
        elif status == "unavailable":
            bucket["unavailable"] += 1
        else:
            bucket["other"] += 1

    out: dict[str, dict] = {}
    for (case, config) in sorted(grouped):
        bucket = grouped[(case, config)]
        metrics: dict[str, dict] = {}
        for metric in metric_names:
            values = sorted(bucket["values"][metric])
            metrics[metric] = {
                "n": len(values), "missing_success_values": bucket["success"] - len(values),
                "range": max(values)-min(values) if values else None,
                "mean": statistics.fmean(values) if values else None,
                "median": statistics.median(values) if values else None,
                "min": min(values) if values else None,
                "max": max(values) if values else None,
            }
        out[f"{case}|{config}"] = {
            "case": case, "config": config,
            "success": bucket["success"], "failure": bucket["failure"],
            "unavailable": bucket["unavailable"], "other": bucket["other"],
            "metrics": metrics,
        }
    return {"unit_of_analysis": UNIT_OF_ANALYSIS, "per_config": out}


def paired_contrasts(observations: list[dict], metric_names: list[str],
                     contrasts=PRIMARY_CONTRASTS, *,
                     rate_metrics: tuple[str, ...] = (),
                     tie_tolerance: float = 1e-12) -> dict:
    """Matched-seed paired contrasts per case.

    For each case and contrast (higher - lower) and metric: differences over
    seeds where BOTH attempts succeeded with a non-None metric. Membership
    change is computed where both memberships are present. Cases are never
    pooled."""
    _validate_observations(observations, metric_names)
    by_key: dict[tuple[str, str, int], dict] = {}
    for obs in observations:
        key = (obs.get("case", ""), obs.get("config", ""), obs.get("seed"))
        if key in by_key:
            raise ValueError(f"duplicate observation for case/config/seed {key}")
        by_key[key] = obs

    cases = sorted({obs.get("case", "") for obs in observations})
    result: dict[str, dict] = {}
    for case in cases:
        seeds = sorted({s for (c, _cfg, s) in by_key if c == case and s is not None})
        case_out: dict[str, dict] = {}
        for higher, lower in contrasts:
            label = f"{higher}-{lower}"
            matched_seeds = []
            for seed in seeds:
                hi = by_key.get((case, higher, seed))
                lo = by_key.get((case, lower, seed))
                if hi and lo and hi.get("status") == "success" and lo.get("status") == "success":
                    matched_seeds.append(seed)
            metric_out: dict[str, dict] = {}
            for metric in metric_names:
                diffs: list[float] = []
                used_seeds: list[int] = []
                for seed in matched_seeds:
                    hi_val = (by_key[(case, higher, seed)].get("metrics") or {}).get(metric)
                    lo_val = (by_key[(case, lower, seed)].get("metrics") or {}).get(metric)
                    if hi_val is None or lo_val is None:
                        continue
                    diffs.append(hi_val - lo_val)
                    used_seeds.append(seed)
                summary = _summarize_differences(diffs, tie_tolerance=tie_tolerance)
                summary["seeds"] = used_seeds
                summary["missing_seeds"] = sorted(set(seeds) - set(used_seeds))
                if metric in rate_metrics and diffs:
                    summary["percentage_points"] = [d * 100 for d in diffs]
                    summary["percentage_point_median"] = summary["median"] * 100.0
                    summary["percentage_point_mean"] = summary["mean"] * 100.0
                metric_out[metric] = summary

            pair_counts = []
            membership_changes: list[float] = []
            for seed in matched_seeds:
                hi_m = by_key[(case, higher, seed)].get("membership")
                lo_m = by_key[(case, lower, seed)].get("membership")
                if hi_m is None or lo_m is None:
                    continue
                _disagree, _total, fraction = comembership_differences(lo_m, hi_m)
                pair_counts.append(dict(seed=seed, changed=_disagree, pairs=_total, fraction=fraction))
                if fraction is not None:
                    membership_changes.append(fraction)
            case_out[label] = {
                "matched_seed_attempts": len(matched_seeds), "pair_counts": pair_counts,
                "unmatched_seeds": sorted(set(seeds) - set(matched_seeds)),
                "metrics": metric_out,
                "membership_change": _summarize_differences(membership_changes,
                                                            tie_tolerance=tie_tolerance),
            }
        result[case] = case_out
    return {"unit_of_analysis": UNIT_OF_ANALYSIS, "contrasts": PRIMARY_CONTRASTS_LABEL(contrasts),
            "per_case": result}


def PRIMARY_CONTRASTS_LABEL(contrasts) -> dict:
    return {f"{h}-{l}": {"higher": h, "lower": l} for h, l in contrasts}
