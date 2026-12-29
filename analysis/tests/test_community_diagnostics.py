"""Community diagnostics tests (hand-derived partition).

Classes [A,B,C,D], membership [0,0,1,1] -> {A,B},{C,D}.
Call sites: A-B=3, C-D=2, B-C=1 (total 6, crossing 1 -> rate 1/6).
Writers: E1=(A,B) joined; E2=(A,C) split; E3=(C,D) joined; E4=(D,) ineligible.
Readers: E1 reader C (separated from writers' community); E2 reader B.
G0 support connects all four (A-B, C-D, B-C) -> all eligible in subset B.
"""

import unittest

from analysis.persistence_graph.community_diagnostics import (
    compute_partition_diagnostics, diagnose_attempts)

CLASSES = ["A", "B", "C", "D"]
COUNTS = {("A", "B"): 3, ("C", "D"): 2, ("B", "C"): 1}
WRITERS = {"E1": ("A", "B"), "E2": ("A", "C"), "E3": ("C", "D"), "E4": ("D",)}
READERS = {"E1": ("C",), "E2": ("B",)}
G0 = {(0, 1): 1.0, (2, 3): 1.0, (1, 2): 1.0}


def diagnostics(membership=(0, 0, 1, 1), **overrides):
    kwargs = dict(structural_counts=COUNTS, writers_by_entity=WRITERS,
                  readers_by_entity=READERS, g0_edges=G0)
    kwargs.update(overrides)
    return compute_partition_diagnostics(CLASSES, list(membership), **kwargs)


class TestPartitionDiagnostics(unittest.TestCase):
    def test_shape_and_crossing(self):
        d = diagnostics()
        self.assertEqual(d["community_count"], 2)
        self.assertEqual(d["size_vector"], [2, 2])
        self.assertEqual(d["largest_community_size"], 2)
        self.assertEqual(d["largest_share"], 0.5)
        self.assertEqual(d["singleton_count"], 0)
        self.assertFalse(d["collapsed"])
        self.assertEqual(d["total_call_sites"], 6)
        self.assertEqual(d["crossing_call_sites"], 1)
        self.assertAlmostEqual(d["crossing_rate"], 1 / 6)

    def test_split_and_subsets(self):
        d = diagnostics()
        self.assertEqual((d["eligible_entities"], d["split_entities"]), (3, 1))
        self.assertAlmostEqual(d["split_rate"], 1 / 3)
        self.assertEqual(d["subset_rates"]["all_eligible"]["split"], 1)
        self.assertEqual(d["subset_rates"]["connected_b"]["eligible"], 3)
        self.assertEqual(d["subset_rates"]["spanning_c"]["eligible"], 0)
        self.assertIsNone(d["subset_rates"]["spanning_c"]["split_rate"])
        self.assertIsNone(d["subset_rates"]["isolated_writer_d"]["split_rate"])
        e2 = [e for e in d["entities"] if e["entity_id"] == "E2"][0]
        self.assertTrue(e2["split"])
        self.assertEqual(e2["communities_spanned"], 2)

    def test_reader_separation(self):
        d = diagnostics()
        self.assertEqual(d["reader_entities"], 2)
        self.assertEqual(d["reader_separated_entities"], 1)  # E1 only
        self.assertEqual(d["reader_separation_rate"], 0.5)

    def test_collapsed_partition(self):
        d = diagnostics((0, 0, 0, 0))
        self.assertTrue(d["collapsed"])
        self.assertEqual(d["split_rate"], 0.0)
        self.assertEqual(d["crossing_rate"], 0.0)
        self.assertEqual(d["largest_share"], 1.0)

    def test_all_singletons(self):
        d = diagnostics((0, 1, 2, 3))
        self.assertEqual(d["singleton_count"], 4)
        self.assertEqual(d["singleton_share_of_communities"], 1.0)
        self.assertEqual(d["crossing_rate"], 1.0)
        self.assertEqual(d["split_rate"], 1.0)

    def test_zero_denominator_crossing_unavailable(self):
        d = diagnostics(structural_counts={})
        self.assertEqual(d["total_call_sites"], 0)
        self.assertIsNone(d["crossing_rate"])

    def test_unknown_class_in_counts_rejected(self):
        with self.assertRaises(ValueError):
            diagnostics(structural_counts={("A", "Z"): 1})


class TestDiagnoseAttempts(unittest.TestCase):
    def test_unavailable_and_failed_preserved(self):
        attempts = [
            {"run_id": "r1", "status": "success", "membership": [0, 0, 1, 1]},
            {"run_id": "r2", "status": "unavailable", "reason": "zero-total Q layer"},
            {"run_id": "r3", "status": "failure", "failure_reason": "boom"},
            {"run_id": "r4", "status": "success"},  # missing membership -> failure row
        ]
        results = diagnose_attempts(CLASSES, attempts, structural_counts=COUNTS,
                                    writers_by_entity=WRITERS, readers_by_entity=READERS,
                                    g0_edges=G0)
        self.assertEqual([r["status"] for r in results],
                         ["success", "unavailable", "failure", "failure"])
        self.assertIsNone(results[1]["diagnostics"])  # never zero-filled as a success
        self.assertEqual(results[1]["reason"], "zero-total Q layer")
        self.assertIsNotNone(results[0]["diagnostics"])


if __name__ == "__main__":
    unittest.main()
