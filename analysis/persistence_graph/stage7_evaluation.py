"""Evaluate the closed synthetic case using the existing graph and Leiden implementations."""

from .accuracy import GROUPS, agreement, match
from .community_diagnostics import compute_partition_diagnostics
from .connectivity_report import build_connectivity_report, frozen_groups
from .layers import build_layers
from .leiden import partition_edges
from .paired_statistics import paired_contrasts
from .reference_labels import separation_mixing
from .rescoring import (
    CONFIGS,
    Partition,
    omissions,
    rebuilt,
    rescore,
    split_rate,
    splits,
)
from .robustness import controls, frequencies, graph_checks, stability, summarize
from .sampling_estimates import estimate
from .stage7_inputs import CASE, REVISION, digest, load_fixture
from .writer_recovery import recovery, rule_difference


def extraction(data, refs, predictions, paths, negatives):
    results = {}
    for rule in "ET":
        audit = match(refs, predictions, paths, negatives, rule=rule, policy=data["policy"], investigate=True)
        weighted = {}
        for category in GROUPS:
            rows = {p: row["sites"][category] if row["sites"] else None for p, row in audit["files"].items()}
            weighted[category] = estimate(data["selection"]["selection"], rows)
        # The same confirmed A+B+unsupported universe for both rules' broader coverage.
        broad = (
            audit
            if rule == "T"
            else match(
                refs,
                [p for p in predictions if p.family != "WriteB"],
                paths,
                negatives,
                rule="T",
                policy=data["policy"],
            )
        )
        broader = recovery(broad, data["possible_files"])
        coverage = {
            "confirmed_forms": "A+B+unsupported writes",
            "sites": broad["micro"]["Writes"]["recall"],
            "writers": broader["writers"]["recall"],
            "weighted": estimate(
                data["selection"]["selection"],
                {p: r["sites"]["Writes"] if r["sites"] else None for p, r in broad["files"].items()},
            ),
        }
        results[rule] = {
            "sites": audit,
            "design": weighted,
            "recovery": recovery(audit, data["possible_files"]),
            "overall_coverage": coverage,
        }
    return results


def by_entity(inputs, rule):
    owners = {e: [] for e in inputs.entity_context}
    for c in sorted(inputs.writers[rule]):
        for e in inputs.writers[rule][c]:
            owners[e].append(c)
    return owners


def attempts(graphs, nodes):
    ledger, successful = [], []
    for config, rule in CONFIGS.items():
        graph = graphs[config]
        edges = [(nodes[a], nodes[b], w) for (a, b), w in sorted((graph or {}).items())]
        graph_hash = digest(edges)
        for seed in range(1, 11):
            row = {
                "case": CASE,
                "revision": REVISION,
                "config": config,
                "rule": rule,
                "seed": seed,
                "attempt": 1,
                "graph_hash": graph_hash,
                "edge_count": len(edges),
                "metrics": {},
            }
            ledger.append(row)
            if not graph:
                row.update(status="unavailable", reason="required layer unavailable")
                continue
            try:
                vector, modularity, _ = partition_edges(nodes, edges, seed)
            except (ValueError, RuntimeError) as exc:
                row.update(status="failure", reason=str(exc))
                continue
            p = Partition(CASE, REVISION, config, rule, seed, 1, tuple(nodes), tuple(vector))
            row.update(
                status="success", membership=vector, membership_hash=p.fingerprint, modularity=modularity
            )
            successful.append(p)
    return ledger, successful


RATES = (
    "split_rate",
    "crossing_rate",
    "reader_separation_rate",
    "largest_share",
    "singleton_share_of_communities",
    "separation_rate",
    "mixing_rate",
)
SUBSETS = ("connected_b", "spanning_c", "isolated_writer_d")
PRIMARY = ("G0", "G1", "G2")


def evaluate(data, identity):
    inputs, reads, labels, refs, predictions, paths, negatives = load_fixture(data, identity)
    nodes = inputs.class_ids
    metrics = extraction(data, refs, predictions, paths, negatives)
    writers = {rule: by_entity(inputs, rule) for rule in "ET"}
    reviewed = {
        status: {
            r["entity"]: sorted(r["reference"])
            for r in metrics["T"]["recovery"]["entities"]
            if r["status"] == status
        }
        for status in ("complete", "partial")
    }
    layers, configs = build_layers(inputs)
    checks = graph_checks(inputs, layers, configs)
    graphs = {
        "G0": configs.g0,
        "G1": configs.g1_t,
        "G2": configs.g2_t,
        "G3": configs.g3_t,
        "G4": configs.g4_t,
        "E-G1": configs.g1_e,
        "E-G2": configs.g2_e,
    }
    counts = {(nodes[a], nodes[b]): n for (a, b), n in layers.structural_raw.items()}
    profiles = {
        r: build_connectivity_report(nodes, configs.g0, inputs.writers[r], inputs.entity_context)
        for r in "ET"
    }
    groups = {r: frozen_groups(profiles[r]) for r in "ET"}
    ledger, successful = attempts(graphs, nodes)
    return _score_partitions(data, identity, nodes, graphs, counts, profiles, groups, writers,
                             reviewed, reads, labels, ledger, successful, metrics, checks, refs, negatives)


def _score_partitions(data, identity, nodes, graphs, counts, profiles, groups, writers,
                      reviewed, reads, labels, ledger, successful, metrics, checks, refs, negatives):
    """Shared calculations on caller-validated memberships and sealed references."""
    index = {(p.config, p.seed): p for p in successful}
    fixed, rebuilt_rows, omitted, randomized = [], [], [], []
    for row in ledger:
        if row["status"] != "success":
            continue
        p = index[row["config"], row["seed"]]
        key = {"config": p.config, "rule": p.rule, "seed": p.seed, "attempt": p.attempt}
        rule = "E" if p.rule == "E" else "T"
        d = compute_partition_diagnostics(
            nodes, p.membership, counts, writers[rule], reads, groups[rule], g0_edges=graphs["G0"]
        )
        external = separation_mixing(nodes, labels.labelled, p.membership)
        external["unavailable_reasons"] = {
            k: "no eligible labelled pairs" for k in ("separation_rate", "mixing_rate") if external[k] is None
        }
        m = {k: (d | external)[k] for k in RATES}
        m.update({k: d["subset_rates"][k]["split_rate"] for k in SUBSETS})
        row.update(diagnostics=d, architecture=external, metrics=m, scoring_rule=rule)
        for target, inventory in (writers | reviewed).items():
            fixed.append(
                dict(
                    key,
                    **rescore(
                        p,
                        writers[rule],
                        inventory,
                        source=rule,
                        target=target,
                        expected_hash=row["membership_hash"],
                    ),
                )
            )
        for status, inventory in reviewed.items():
            m["reviewed_" + status] = split_rate(splits(p, inventory))["value"]
            explicit = index.get(("E-" + p.config, p.seed))
            if explicit:
                rebuilt_rows.append(rebuilt(explicit, p, inventory, status))
        omitted.extend(dict(key, **v) for v in omissions(p, writers[rule]))
        if p.config in PRIMARY:
            summary = controls(
                nodes,
                list(p.membership),
                case_code=data["shuffle_index"],
                graph_index=int(p.config[1]),
                leiden_seed=p.seed,
                labelled=labels.labelled,
                structural_counts=counts,
                writers_by_entity=writers[rule],
                interpolation=data["interpolation"],
            )
            for k, v in summary.items():
                if v["observed"] != m[k]:
                    raise ValueError("size control observed metric differs from original")
                randomized.append(dict(key, metric=k, control=v))
                m["adjusted_" + k] = v["difference"]

    names = [*RATES, *SUBSETS, "reviewed_complete", "reviewed_partial"]
    stats = summarize(ledger, names)
    adjusted = [r for r in ledger if r["config"] in PRIMARY]
    stats["size_adjusted"] = paired_contrasts(
        adjusted,
        ["adjusted_" + k for k in ("split_rate", "crossing_rate", "separation_rate", "mixing_rate")],
        rate_metrics=tuple("adjusted_" + k for k in RATES),
    )
    # G0 is shared. Its E evaluation reuses the exact vector, without counting an extra attempt.
    e_rows = []
    for row in ledger:
        if row["config"] not in ("G0", "E-G1", "E-G2"):
            continue
        e_row = dict(row, config=row["config"].removeprefix("E-"), metrics=dict(row["metrics"]))
        if row["config"] == "G0" and row["status"] == "success":
            d = compute_partition_diagnostics(
                nodes, row["membership"], counts, writers["E"], reads, groups["E"], g0_edges=graphs["G0"]
            )
            row["explicit_diagnostics"] = d
            e_row["metrics"].update({k: d[k] for k in RATES if k in d})
            e_row["metrics"].update({k: d["subset_rates"][k]["split_rate"] for k in SUBSETS})
        e_rows.append(e_row)
    stats["explicit"] = paired_contrasts(e_rows, names, rate_metrics=tuple(names))
    scoped = {cfg: writers["E" if rule == "E" else "T"] for cfg, rule in CONFIGS.items()}
    decisions = [(s.id, s.family) for s in refs] + [(p, "Negative") for p in negatives]
    return {
        "identity": identity,
        "inputs_hash": digest(data),
        "extraction": metrics,
        "labels": labels.to_dict(),
        "agreement": agreement([k for k, _ in decisions], decisions, []),
        "writer_difference": rule_difference(metrics["E"]["recovery"], metrics["T"]["recovery"]),
        "graph_checks": checks,
        "connectivity": profiles,
        "ledger": ledger,
        "rescoring": fixed,
        "rebuilt": rebuilt_rows,
        "omissions": omitted,
        "randomized": randomized,
        "stability": stability(successful, graphs),
        "frequencies": list(frequencies(successful, scoped)),
        "statistics": stats,
    }
