"""Stage 6 graph-comparison tests (hand-computed edge maps).

higher {(0,1):.50,(0,2):.25} vs lower {(0,1):.25,(1,2):.25}:
diffs +.25 (changed both), +.25 (added), -.25 (removed);
sum|diff|=.75 mean=.25 max=.25 increased=2 decreased=1.
"""

import unittest

from analysis.persistence_graph.graph_compare import (
    build_comparison_report, compare_graphs, layers_identical)
from analysis.persistence_graph.layers import GraphConfigurations, LayerSet

HIGHER = {(0, 1): 0.50, (0, 2): 0.25}
LOWER = {(0, 1): 0.25, (1, 2): 0.25}


class TestCompareGraphs(unittest.TestCase):
    def test_hand_derived_contrast(self):
        result = compare_graphs("G1-G0", HIGHER, LOWER)
        self.assertTrue(result["available"])
        self.assertEqual(result["pairs_compared"], 3)
        self.assertEqual(result["added_edges"], 1)
        self.assertEqual(result["removed_edges"], 1)
        self.assertEqual(result["changed_edges"], 1)  # (0,1) in both, weight changed
        self.assertEqual(result["increased"], 2)
        self.assertEqual(result["decreased"], 1)
        self.assertAlmostEqual(result["total_abs_difference"], 0.75)
        self.assertAlmostEqual(result["mean_abs_difference"], 0.25)
        self.assertAlmostEqual(result["max_abs_difference"], 0.25)
        self.assertFalse(result["identical_graphs"])

    def test_identical_graphs(self):
        result = compare_graphs("G2-G1", HIGHER, dict(HIGHER))
        self.assertTrue(result["identical_graphs"])
        self.assertEqual(result["added_edges"], 0)
        self.assertEqual(result["changed_edges"], 0)
        self.assertAlmostEqual(result["total_abs_difference"], 0.0)

    def test_empty_union_mean_max_undefined(self):
        result = compare_graphs("G1-G0", {}, {})
        self.assertTrue(result["available"])
        self.assertEqual(result["pairs_compared"], 0)
        self.assertEqual(result["total_abs_difference"], 0.0)
        self.assertIsNone(result["mean_abs_difference"])
        self.assertIsNone(result["max_abs_difference"])

    def test_unavailable_configuration_not_zero_filled(self):
        result = compare_graphs("G2-G1", None, LOWER)
        self.assertFalse(result["available"])
        self.assertIsNone(result["total_abs_difference"])
        self.assertIsNone(result["added_edges"])
        self.assertIn("G2", result["unavailable_reason"])


class TestLayersIdentical(unittest.TestCase):
    def test_cases(self):
        self.assertTrue(layers_identical({(0, 1): 0.5}, {(0, 1): 0.5}))
        self.assertFalse(layers_identical({(0, 1): 0.5}, {(0, 1): 0.25}))
        self.assertFalse(layers_identical({(0, 1): 0.5}, {(0, 2): 0.5}))
        self.assertIsNone(layers_identical(None, {(0, 1): 0.5}))
        self.assertIsNone(layers_identical({}, None))


def _layers(p_t, q_t):
    return LayerSet(structural_raw={(0, 1): 1}, access_raw_t={}, writes_raw_t={},
                    access_raw_e={}, writes_raw_e={}, s={(0, 1): 1.0},
                    p_t=p_t, q_t=q_t, p_e=p_t, q_e=q_t)


class TestComparisonReport(unittest.TestCase):
    def test_identity_deviation_hand_computed(self):
        # G2-G1 on pair (0,2) is +0.5 while 0.25*(Q-P) is 0 there -> deviation 0.5.
        configs = GraphConfigurations(
            g0={(0, 1): 1.0}, g1_t={(0, 1): 1.0}, g2_t={(0, 1): 0.5, (0, 2): 0.5},
            g3_t=None, g4_t=None, g1_e={(0, 1): 1.0}, g2_e={(0, 1): 0.5, (0, 2): 0.5})
        report = build_comparison_report(_layers({(0, 1): 1.0}, {(0, 1): 1.0}), configs)
        self.assertAlmostEqual(report["identity"]["T"]["identity_max_deviation"], 0.5)
        self.assertTrue(report["identity"]["T"]["p_equals_q"])
        self.assertFalse(report["identity"]["T"]["g1_g2_support_equal"])
        self.assertFalse(report["configuration_available"]["G3_T"])
        self.assertEqual(report["contrasts"]["T"][1]["contrast"], "G2-G1")
        self.assertEqual(report["contrasts"]["T"][1]["added_edges"], 1)

    def test_empty_q_layer_reported_unavailable(self):
        configs = GraphConfigurations(
            g0={(0, 1): 1.0}, g1_t={(0, 1): 1.0}, g2_t=None,
            g3_t=None, g4_t=None, g1_e=None, g2_e=None)
        report = build_comparison_report(_layers({(0, 1): 1.0}, None), configs)
        self.assertIn("Q_T", report["empty_layers"])
        self.assertIsNone(report["identity"]["T"]["p_equals_q"])
        g2_contrast = report["contrasts"]["T"][1]
        self.assertFalse(g2_contrast["available"])
        self.assertIsNone(g2_contrast["total_abs_difference"])


if __name__ == "__main__":
    unittest.main()
