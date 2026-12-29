"""Paired statistics tests (hand-derived matched-seed contrasts).

Case SYN: G0 s1 split .5, G1 s1 split .3 -> diff -.2 (-20 pp).
 G0 s2 split .4, G1 s2 unavailable -> seed 2 unmatched for split.
Membership G0 [0,0,1,1] vs G1 [0,1,0,1]: together pairs 2 and 2, common 0
-> disagree 4 of 6 -> change fraction 2/3.
"""

import unittest

from analysis.persistence_graph.paired_statistics import (
    paired_contrasts, per_config_summary)

OBS = [
    {"case": "SYN", "config": "G0", "seed": 1, "status": "success",
     "metrics": {"split_rate": 0.5, "crossing_rate": 0.2}, "membership": [0, 0, 1, 1]},
    {"case": "SYN", "config": "G1", "seed": 1, "status": "success",
     "metrics": {"split_rate": 0.3, "crossing_rate": 0.3}, "membership": [0, 1, 0, 1]},
    {"case": "SYN", "config": "G0", "seed": 2, "status": "success",
     "metrics": {"split_rate": 0.4, "crossing_rate": 0.4}, "membership": [0, 0, 1, 1]},
    {"case": "SYN", "config": "G1", "seed": 2, "status": "unavailable", "metrics": {}},
    {"case": "OTHER", "config": "G0", "seed": 1, "status": "success",
     "metrics": {"split_rate": 0.9, "crossing_rate": 0.9}},
]


class TestPerConfigSummary(unittest.TestCase):
    def test_counts_and_median(self):
        summary = per_config_summary(OBS, ["split_rate", "crossing_rate"])
        g1 = summary["per_config"]["SYN|G1"]
        self.assertEqual((g1["success"], g1["unavailable"]), (1, 1))
        self.assertEqual(g1["metrics"]["split_rate"]["n"], 1)
        g0 = summary["per_config"]["SYN|G0"]
        self.assertEqual(g0["metrics"]["split_rate"]["median"], 0.45)  # (0.5+0.4)/2
        self.assertIn("not independent systems", summary["unit_of_analysis"])


class TestPairedContrasts(unittest.TestCase):
    def setUp(self):
        self.result = paired_contrasts(OBS, ["split_rate", "crossing_rate"],
                                       rate_metrics=("split_rate", "crossing_rate"))

    def test_matched_counts_and_differences(self):
        contrast = self.result["per_case"]["SYN"]["G1-G0"]
        self.assertEqual(contrast["matched_seed_attempts"], 1)  # seed 2 G1 unavailable
        split = contrast["metrics"]["split_rate"]
        self.assertEqual(split["n"], 1)
        self.assertAlmostEqual(split["median"], -0.2)
        self.assertAlmostEqual(split["percentage_point_median"], -20.0)
        self.assertEqual((split["increases"], split["ties"], split["decreases"]), (0, 0, 1))
        self.assertEqual(split["seeds"], [1])

    def test_membership_change(self):
        change = self.result["per_case"]["SYN"]["G1-G0"]["membership_change"]
        self.assertEqual(change["n"], 1)
        self.assertAlmostEqual(change["median"], 4 / 6)

    def test_cases_never_pooled(self):
        other = self.result["per_case"]["OTHER"]["G1-G0"]
        self.assertEqual(other["matched_seed_attempts"], 0)  # no G1 in OTHER
        self.assertIsNone(other["metrics"]["split_rate"]["median"])
        self.assertEqual(set(self.result["per_case"]), {"SYN", "OTHER"})

    def test_duplicate_observation_rejected(self):
        with self.assertRaises(ValueError):
            paired_contrasts(OBS + [dict(OBS[0])], ["split_rate"])

    def test_no_significance_test_fields(self):
        # The approved methodology is descriptive: ensure no p-values exist anywhere.
        text = str(self.result).lower()
        self.assertNotIn("p_value", text)
        self.assertNotIn("p-value", text)


if __name__ == "__main__":
    unittest.main()
