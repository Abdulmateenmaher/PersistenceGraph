"""Audit Stage 6 selection before aggregating reviewed file totals."""

from .accuracy import KEYS, micro, scores
from .formal_sampling import (
    CELL_ORDER,
    CensusRecord,
    FrameRecord,
    build_todo_census,
    draw_jellyfin_sample,
)


def check_draw(manifest):
    if set(manifest["cells"]) != set(CELL_ORDER):
        raise ValueError("incomplete cell inventory")
    frame = [FrameRecord(p, False, False, known_example=True) for p in manifest["known_examples_excluded"]]
    for cell in CELL_ORDER:
        data = manifest["cells"][cell]
        pi = data["inclusion_probability"]
        if pi is not None and (type(pi) not in (int, float) or not 0 < pi <= 1):
            raise ValueError("invalid inclusion probability")
        if type(data["available"]) is not int:
            raise ValueError("invalid population size")
        frame.extend(
            FrameRecord(p, cell in ("C1", "C3"), cell in ("C1", "C2")) for p in data["ordered_paths"]
        )
    workload = manifest["workload"]
    options = (
        {"median_minutes": workload["median_minutes"], "budget_minutes": workload["budget_minutes"]}
        if workload is not None
        else {"cap_per_cell": manifest["cap_per_cell"]}
    )
    expected = draw_jellyfin_sample(frame, **options).to_manifest()
    for field in (
        "cells",
        "seed",
        "method",
        "workload",
        "status",
        "forecast_minutes",
        "nonempty_cells_k",
        "total_drawn",
        "empty_cells",
        "known_examples_excluded",
        "cap_per_cell",
    ):
        if expected[field] != manifest[field]:
            raise ValueError(f"inconsistent sampling manifest {field}")
    return expected["cells"]


def estimate(manifest, observations):
    """observations maps each sampled file to raw TP/FP/FN or None for nonresponse."""
    cells = check_draw(manifest)
    if set(observations) - {p for cell in cells.values() for p in cell["drawn"]}:
        raise ValueError("outside independent sample")
    missing, weighted, sample, strata = [], [], [], []
    for name, cell in cells.items():
        N, n = cell["available"], len(cell["drawn"])
        w = N / n if n else None
        observed = []
        for path in cell["drawn"]:
            row = observations.get(path)
            if row is None:
                missing.append(path)
                continue
            counts = [row[k] for k in KEYS]
            if any(type(x) is not int or x < 0 for x in counts):
                raise ValueError("expected nonnegative observed integers")
            observed.append(row)
            weighted.append(scores(*(w * x for x in counts)))
        sample.extend(observed)
        status = (
            "empty"
            if not N
            else "unsampled"
            if not n
            else "nonresponse"
            if len(observed) < n
            else "census"
            if N == n
            else "sample"
        )
        strata.append(
            {
                "cell": name,
                "population": N,
                "drawn": n,
                "responding": len(observed),
                "weight": w,
                "probability": cell["inclusion_probability"],
                "status": status,
                "observed": micro(observed),
            }
        )
    reason = (
        "unsampled_cell"
        if any(s["status"] == "unsampled" for s in strata)
        else "nonresponse"
        if missing
        else "empty_frame"
        if not sample
        else None
    )
    return {
        "unit": "site",
        "sampling_unit": "file",
        "strata": strata,
        "missing": missing,
        "observed": micro(sample),
        "estimated": None if reason else micro(weighted),
        "status": "unavailable" if reason else "available",
        "reason": reason,
        "excluded": manifest["known_examples_excluded"],
    }


def census(manifest, observations):
    rebuilt = build_todo_census(
        [CensusRecord(x["relative_path"], known_example=x["known_example"]) for x in manifest["handlers"]]
    )
    if rebuilt != manifest or set(observations) - {x["relative_path"] for x in rebuilt["handlers"]}:
        raise ValueError("inconsistent census")
    out = {}
    for known, label in ((False, "independent"), (True, "known_descriptive")):
        paths = [x["relative_path"] for x in rebuilt["handlers"] if x["known_example"] == known]
        missing = [p for p in paths if observations.get(p) is None]
        out[label] = {
            "files": paths,
            "missing": missing,
            "complete": bool(paths) and not missing,
            "observed": micro(observations[p] for p in paths if p not in missing),
        }
    return out
