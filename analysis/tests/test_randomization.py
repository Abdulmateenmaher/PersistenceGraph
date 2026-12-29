"""Size-preserving randomization tests (hand-verifiable).

Membership [0,0,1,1] (sizes 2,2). Metric: 1.0 when positions 0 and 2 are in
different communities else 0.0. Of the C(4,2)=6 equally likely size-2 label
sets, positions 0,2 are together in 2 ({0,2} and {1,3}) and apart in 4, so
the shuffle mean of the apart-indicator tends to 4/6.
Percentiles (type-7 linear): sorted [0,0,0,1]: p97.5 rank 2.925 -> 0.925.
"""

import unittest
from collections import Counter

from analysis.persistence_graph.randomization import (
    run_size_control, shuffle_seed, shuffled_membership, size_vector_preserved,
    summarize_shuffles)


def apart_indicator(membership):
    return 1.0 if membership[0] != membership[2] else 0.0


class TestSeeds(unittest.TestCase):
    def test_proposal_seed_formula(self):
        self.assertEqual(shuffle_seed("A", 2, 1), 1_000_000 + 10_000 + 200 + 1)
        self.assertEqual(shuffle_seed("B", 0, 10), 1_000_000 + 20_000 + 10)
        with self.assertRaises(ValueError):
            shuffle_seed("A", 3, 1)
        with self.assertRaises(ValueError):
            shuffle_seed("A", 0, 11)


class TestShuffle(unittest.TestCase):
    def test_size_vector_always_preserved(self):
        original = [0, 0, 0, 1, 1, 2]
        for seed in range(50):
            shuffled = shuffled_membership(original, seed)
            self.assertTrue(size_vector_preserved(original, shuffled))
            self.assertEqual(Counter(shuffled), Counter(original))

    def test_deterministic_per_seed(self):
        self.assertEqual(shuffled_membership([0, 0, 1, 1], 42),
                         shuffled_membership([0, 0, 1, 1], 42))


class TestSummarize(unittest.TestCase):
    def test_hand_computed_summary(self):
        summary = summarize_shuffles(1.0, [0.0, 0.0, 0.0, 1.0], n_requested=4)
        self.assertEqual(summary["shuffle_mean"], 0.25)
        self.assertEqual(summary["percentile_2_5"], 0.0)
        self.assertAlmostEqual(summary["percentile_97_5"], 0.925)
        self.assertAlmostEqual(summary["difference"], 0.75)
        # sample sd of [0,0,0,1] = sqrt(((3*.0625)+.5625)/3)= sqrt(.25)=.5; mcse=.5/2=.25
        self.assertAlmostEqual(summary["shuffle_sd"], 0.5)
        self.assertAlmostEqual(summary["monte_carlo_standard_error"], 0.25)

    def test_unavailable_values_counted_not_zero_filled(self):
        summary = summarize_shuffles(0.5, [None, None], n_requested=2)
        self.assertEqual(summary["n_valid"], 0)
        self.assertEqual(summary["n_unavailable"], 2)
        self.assertIsNone(summary["shuffle_mean"])
        self.assertIsNone(summary["difference"])


class TestRunSizeControl(unittest.TestCase):
    def test_observed_and_reproducibility(self):
        result = run_size_control([0, 0, 1, 1], apart_indicator, seed=99, n_shuffles=60)
        self.assertEqual(result["observed"], 1.0)  # positions 0,2 apart
        self.assertEqual(result["n_valid"] + result["n_unavailable"], 60)
        self.assertTrue(0.0 <= result["shuffle_mean"] <= 1.0)
        again = run_size_control([0, 0, 1, 1], apart_indicator, seed=99, n_shuffles=60)
        self.assertEqual(result, again)  # bit-identical rerun

    def test_all_unavailable_metric(self):
        result = run_size_control([0, 0, 1, 1], lambda m: None, seed=1, n_shuffles=5)
        self.assertEqual(result["n_valid"], 0)
        self.assertIsNone(result["observed"])

    def test_invalid_inputs_rejected(self):
        with self.assertRaises(ValueError):
            run_size_control([0, 1], apart_indicator, seed=1, n_shuffles=0)


if __name__ == "__main__":
    unittest.main()
