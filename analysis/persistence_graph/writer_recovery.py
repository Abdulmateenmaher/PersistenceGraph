"""Reviewed-scope recovery. No file weights apply after deduplication."""

from collections import Counter, defaultdict
from math import comb

from .accuracy import micro, rate, scores


def recovery(result, universe):
    """universe maps each entity to all possible writer files or None (unknown)."""
    universe = {e: None if paths is None else tuple(paths) for e, paths in universe.items()}
    possible = {e: None if paths is None else set(paths) for e, paths in universe.items()}
    support = defaultdict(lambda: defaultdict(list))
    uncertain = set()
    reviewed = {p for p, row in result["files"].items() if row["sites"] is not None}
    for row in result["audit"]:
        entity, owner = row["entity"], row["owner"]
        if row["reason"] in ("ambiguous", "indeterminate"):
            if entity in universe:
                uncertain.add(entity)
            else:
                uncertain.update(e for e, paths in universe.items() if paths is None or row["file"] in paths)
        if not row["write"] or row["result"] == "excluded":
            continue
        if entity not in universe or (universe[entity] is not None and row["file"] not in possible[entity]):
            raise ValueError("missing entity or conflicting writer-file scope")
        if row["result"] in ("tp", "fp"):
            support[entity, "prediction"][owner].append(row["id"])
        if row["result"] in ("tp", "fn"):
            site = row["candidates"][0] if row["result"] == "tp" else row["id"]
            support[entity, "reference"][owner].append(site)
            if row["family"] != "Unsupported":
                support[entity, "supported"][owner].append(site)

    entities, counts = [], Counter()
    for e, paths in sorted(universe.items()):
        if paths is not None and (not paths or len(set(paths)) != len(paths)):
            raise ValueError("expected distinct possible writer files")
        ref, pred, supported = (set(support[e, k]) for k in ("reference", "prediction", "supported"))
        missing, extra = sorted(ref - pred), sorted(pred - ref)
        common = len(ref & pred)
        status = (
            "unresolved"
            if e in uncertain
            else "unreviewed"
            if (not reviewed or (paths is not None and not reviewed.intersection(paths)))
            else "partial"
            if paths is None or not reviewed.issuperset(paths)
            else "complete"
        )
        eligible = status == "complete" and bool(ref | pred)
        if eligible:
            counts.update(
                {
                    "eligible": 1,
                    "exact": int(ref == pred),
                    "missing": int(bool(missing)),
                    "additional": int(bool(extra)),
                    "both": int(bool(extra and missing)),
                }
            )
        matched = comb(common, 2)
        entities.append(
            {
                "entity": e,
                "status": status,
                "eligible": eligible,
                "exact": (ref == pred) if eligible else None,
                "exclusion": None if eligible else "both_empty" if status == "complete" else status,
                "confirmed_empty": status == "complete" and not ref,
                "missing": missing,
                "additional": extra,
                "reference": dict(support[e, "reference"]),
                "prediction": dict(support[e, "prediction"]),
                "supported": dict(support[e, "supported"]),
                "writers": scores(common, len(extra), len(missing)),
                "supported_recall": rate(len(pred & supported), len(supported)),
                "reference_pairs": comb(len(ref), 2),
                "predicted_pairs": comb(len(pred), 2),
                "pairs": scores(matched, comb(len(pred), 2) - matched, comb(len(ref), 2) - matched),
            }
        )
    return {
        "rule": result["rule"],
        "scope": "scored sites within reviewed files",
        "entities": entities,
        "sets": {k: counts[k] for k in ("eligible", "exact", "missing", "additional", "both")},
        "exact": rate(counts["exact"], counts["eligible"], "no_complete_nonempty_sets"),
        "writers": micro(r["writers"] for r in entities),
        "pairs": micro(r["pairs"] for r in entities),
        "supported_recall": rate(
            *(sum(r["supported_recall"][k] for r in entities) for k in ("numerator", "denominator"))
        ),
    }


def rule_difference(e, t):
    if (e["rule"], t["rule"]) != ("E", "T"):
        raise ValueError("expected E then T")

    def index(report):
        return {row["entity"]: row for row in report["entities"]}

    left, right = index(e), index(t)
    if left.keys() != right.keys():
        raise ValueError("different entity universes")
    out = {}
    for unit in ("writers", "pairs"):
        for metric in ("precision", "recall", "f1"):
            a, b = (report[unit][metric]["value"] for report in (e, t))
            out[unit + "_" + metric] = None if None in (a, b) else b - a
    common = sorted(k for k in left if left[k]["eligible"] and right[k]["eligible"])
    return {
        "t_minus_e": out,
        "common_exact_entities": common,
        "common_exact": {
            r["rule"]: rate(sum(indexed[k]["exact"] for k in common), len(common))
            for r, indexed in ((e, left), (t, right))
        },
        "changes": [
            {
                "entity": k,
                "e_exact": left[k]["exact"],
                "t_exact": right[k]["exact"],
                "added_predictions": sorted(set(right[k]["prediction"]) - set(left[k]["prediction"])),
                "added_reference": sorted(set(right[k]["reference"]) - set(left[k]["reference"])),
            }
            for k in sorted(left)
        ],
    }
