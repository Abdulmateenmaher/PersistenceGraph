"""Fixtures D and E plus independent checks of controls and stability."""

import math
import unittest
from dataclasses import replace
from pathlib import Path

from analysis.persistence_graph.community_diagnostics import (
    compute_partition_diagnostics,
)
from analysis.persistence_graph.inputs import ExtractionInputs
from analysis.persistence_graph.layers import build_layers
from analysis.persistence_graph.leiden import partition_edges
from analysis.persistence_graph.rescoring import Partition, omissions, rebuilt, rescore
from analysis.persistence_graph.robustness import (
    controls,
    frequencies,
    graph_checks,
    stability,
    summarize,
)

NODES = list("ABCD")
P = Partition("fixture", "r", "G2", "T", 1, 1, tuple(NODES), (0, 0, 1, 1))


class Fixed(unittest.TestCase):
    def score(self, a, b):
        return rescore(P, a, b, source="T", target="corrected", expected_hash=P.fingerprint)

    def test_fixture_d(self):
        before = P.fingerprint
        r = self.score({"e": "AB", "f": "AC"}, {"e": "AC", "g": "AD"})
        self.assertEqual(0.5, r["own_denominators"]["before"]["value"])
        self.assertEqual(0.5, r["own_denominators"]["signed"])
        self.assertEqual(1, r["common"]["absolute"])
        self.assertEqual((["f"], ["g"]), (r["leaving"], r["entering"]))
        self.assertEqual([2, 2], r["sizes"])
        self.assertEqual((before, before), (r["verified_hash"], P.fingerprint))

    def test_empty_and_missing(self):
        for evidence, status in ((None, "missing"), ({"e": "A"}, "undefined")):
            r = self.score({"e": "AB"}, evidence)
            self.assertIsNone(r["common"]["signed"])
            self.assertEqual(status, r["own_denominators"]["after"]["status"])

    def test_invalid_identity(self):
        for args in ({"classes": ("A",) * 4}, {"membership": [1] * 4}, {"seed": 11}, {"rule": "E"}):
            with self.assertRaises(ValueError):
                replace(P, **args)
        with self.assertRaises(ValueError):
            rescore(P, {}, {}, source="E", target="T", expected_hash="changed")
        with self.assertRaises(ValueError):
            self.score({}, {"e": "BZ"})

    def test_rebuilt_same_evidence(self):
        explicit = replace(P, config="E-G2", rule="E", membership=(1, 2, 1, 2))
        self.assertEqual(-1, rebuilt(explicit, P, {"e": "AB"}, "complete")["effect"]["signed"])
        with self.assertRaises(ValueError):
            rebuilt(replace(explicit, seed=2), P, {}, "partial")

    def test_omission(self):
        r = omissions(P, {"x": "AC", "y": "CD", "z": "B"})
        self.assertEqual([-0.5, 0.5], [v["effect"]["signed"] for v in r])
        self.assertIsNone(omissions(P, {"x": "AC"})[0]["effect"]["signed"])


class Validity(unittest.TestCase):
    def test_control(self):
        def run(method):
            return controls(
                NODES,
                list(P.membership),
                case_code="B",
                graph_index=2,
                leiden_seed=1,
                labelled={"A": "m", "B": "m", "C": "n"},
                structural_counts={("A", "B"): 3},
                writers_by_entity={"e": "AB"},
                interpolation=method,
            )

        a = run("synthetic-linear")
        self.assertEqual(a, run("synthetic-linear"))
        r = a["split_rate"]
        self.assertEqual((1020201, 1000, 0), (r["seed"], r["n_valid"], r["observed"]))
        m = r["shuffle_mean"]
        self.assertAlmostEqual(math.sqrt(m * (1 - m) / 999), r["monte_carlo_standard_error"])
        self.assertEqual(-m, r["difference"])
        self.assertEqual((0, 1), (r["percentile_2_5"], r["percentile_97_5"]))
        self.assertIsNone(run(None)["split_rate"]["percentile_2_5"])

    def test_shape_and_connectivity(self):
        d = compute_partition_diagnostics(
            NODES, [0] * 4, {("A", "B"): 6}, {"e": "AC", "f": "AB"}, g0_edges={(0, 1): 1}
        )
        self.assertTrue(d["collapsed"])
        self.assertEqual((0, 0), (d["crossing_rate"], d["split_rate"]))
        self.assertEqual([2, 1, 1, 1], [x["eligible"] for x in d["subset_rates"].values()])
        d = compute_partition_diagnostics(NODES, range(4), {}, {"e": "AC"}, g0_edges={})
        self.assertEqual(NODES, d["g0_isolated_classes"])
        self.assertIsNone(d["crossing_rate"])
        self.assertEqual(1, d["split_rate"])

    def test_graph_limits(self):
        accessed = {k: frozenset(["e"]) for k in "AB"}
        x = ExtractionInputs(
            Path(),
            {},
            NODES,
            {},
            [{"siteid": "x", "caller": "A", "target": "B"}],
            {"E": accessed, "T": accessed},
            {"E": {}, "T": {"B": accessed["B"]}},
            {"e": "ctx"},
        )
        layers, configs = build_layers(x)
        self.assertIsNone(layers.q_t)
        self.assertEqual((None,) * 3, (configs.g2_t, configs.g3_t, configs.g4_t))
        self.assertIsNotNone(configs.g1_t)
        x.writers["T"] = accessed
        layers, configs = build_layers(x)
        self.assertEqual(configs.g1_t, configs.g2_t)
        report = graph_checks(x, layers, configs)
        self.assertEqual([1e-12, 1e-13, 1e-11], [r["tolerance"] for r in report["comparisons"]])
        runs = []
        for cfg in ("G1", "G2"):
            membership, _, _ = partition_edges(NODES, [("A", "B", 1.0)], 1)
            runs.append(replace(P, membership=tuple(membership), config=cfg))
        self.assertTrue(stability(runs, {"G1": configs.g1_t, "G2": configs.g2_t})[0]["equivalent"])

    def test_weight_and_partition_equivalence(self):
        other = replace(P, config="G1", membership=(3, 3, 2, 2))
        graphs = {"G1": {(0, 1): 0.6, (2, 3): 0.4}, "G2": {(0, 1): 0.5, (2, 3): 0.5}}
        check = stability([P, other], graphs)[0]
        self.assertTrue(check["equivalent"])
        self.assertFalse(check["within_tolerance"])
        graphs["G2"] = graphs["G1"]
        with self.assertRaises(ValueError):
            stability([P, replace(other, membership=(1, 1, 1, 1))], graphs)

    def test_pair_frequency(self):
        runs = [P, replace(P, seed=2, membership=(0, 1, 1, 0))]
        out = list(frequencies(runs, {"G2": {"x": "AB"}, "G3": {"x": "AB"}}))
        self.assertEqual(0.5, out[0]["together"]["value"])
        self.assertEqual(2, out[0]["together"]["denominator"])
        self.assertIsNone(out[1]["together"]["value"])

    def test_matched(self):
        runs = [
            {"case": "A", "config": g, "seed": 1, "status": "success", "metrics": {"split": v}}
            for g, v in zip(("G0", "G2", "G3", "G4"), (0.5, 0.3, 0.7, 0.2))
        ]
        runs += [
            {"case": "A", "config": g, "seed": 2, "status": s, "metrics": {"split": 0}}
            for g, s in zip(("G0", "G2", "G4"), ("success", "failure", "unavailable"))
        ]
        s = summarize(runs, ["split"])
        self.assertTrue(s["reversals"][0]["reversal"])
        self.assertIsNone(s["reversals"][1]["reversal"])
        pair = s["paired"]["per_case"]["A"]["G2-G0"]["metrics"]["split"]
        self.assertEqual(
            ([1], [2], [-20], [0.2]),
            (pair["seeds"], pair["missing_seeds"], pair["percentage_points"], pair["absolute"]),
        )
        self.assertEqual(1, s["descriptive"]["per_config"]["A|G2"]["failure"])
