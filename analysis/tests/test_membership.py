"""Stage 4 canonical-membership tests (no igraph dependency).

Expected values are hand-derived from the membership vectors written here.
Run from the repository root: python -m unittest discover -s analysis/tests -v
"""

from __future__ import annotations

import random
import unittest

from analysis.persistence_graph.membership import (
    canonicalize_membership,
    comembership_differences,
    partitions_equivalent,
)

CLASSES = ["App|Ns.A", "App|Ns.B", "App|Ns.C", "App|Ns.D"]


class TestCanonicalization(unittest.TestCase):
    def test_canonical_id_is_lowest_class_in_group(self) -> None:
        partition = canonicalize_membership(CLASSES, [7, 7, 3, 3])
        # Group {A,B} -> canonical id A; group {C,D} -> canonical id C.
        self.assertEqual(
            ["App|Ns.A", "App|Ns.A", "App|Ns.C", "App|Ns.C"],
            list(partition.canonical_vector),
        )
        self.assertEqual([2, 2], list(partition.stats.size_vector))
        self.assertEqual(2, partition.stats.community_count)
        self.assertEqual(4, partition.stats.sizes_sum)

    def test_renumbered_memberships_are_equivalent(self) -> None:
        first = [0, 0, 1, 2]
        renumbered = [42, 42, 9, -5]
        self.assertTrue(partitions_equivalent(CLASSES, first, renumbered))
        self.assertEqual(
            canonicalize_membership(CLASSES, first).canonical_vector,
            canonicalize_membership(CLASSES, renumbered).canonical_vector,
        )

    def test_different_groupings_are_not_equivalent(self) -> None:
        self.assertFalse(partitions_equivalent(CLASSES, [0, 0, 1, 1], [0, 1, 0, 1]))
        self.assertFalse(partitions_equivalent(CLASSES, [0, 0, 1, 1], [0, 1, 1, 1]))

    def test_original_membership_is_preserved(self) -> None:
        partition = canonicalize_membership(CLASSES, [5, 5, 9, 9])
        self.assertEqual([5, 5, 9, 9], [row.original_membership for row in partition.rows])
        by_canonical = {c.canonical_community_id: c.original_membership for c in partition.communities}
        self.assertEqual({"App|Ns.A": 5, "App|Ns.C": 9}, by_canonical)

    def test_class_order_is_preserved_in_rows(self) -> None:
        partition = canonicalize_membership(CLASSES, [1, 1, 1, 1])
        self.assertEqual(CLASSES, [row.class_id for row in partition.rows])
        self.assertEqual([0, 1, 2, 3], [row.vertex_index for row in partition.rows])


class TestPartitionStats(unittest.TestCase):
    def test_singleton_preservation(self) -> None:
        partition = canonicalize_membership(CLASSES, [0, 0, 0, 1], isolated_class_ids={"App|Ns.D"})
        self.assertEqual(1, partition.stats.singleton_count)
        self.assertEqual(1, partition.stats.min_size)
        self.assertEqual(3, partition.stats.max_size)
        self.assertAlmostEqual(0.75, partition.stats.largest_share)
        isolated = [c for c in partition.communities if c.canonical_community_id == "App|Ns.D"][0]
        self.assertTrue(isolated.singleton)
        self.assertTrue(isolated.isolated_vertex)
        self.assertTrue(partition.rows[3].isolated_in_graph)
        self.assertFalse(partition.rows[0].isolated_in_graph)

    def test_collapsed_single_community_flagged(self) -> None:
        partition = canonicalize_membership(CLASSES, [4, 4, 4, 4])
        self.assertTrue(partition.stats.collapsed)
        self.assertEqual(1, partition.stats.community_count)
        self.assertEqual(0, partition.stats.singleton_count)
        self.assertAlmostEqual(1.0, partition.stats.largest_share)

    def test_all_singletons_not_collapsed(self) -> None:
        partition = canonicalize_membership(CLASSES, [0, 1, 2, 3])
        self.assertFalse(partition.stats.collapsed)
        self.assertEqual(4, partition.stats.singleton_count)
        self.assertAlmostEqual(0.25, partition.stats.largest_share)

    def test_median_with_even_community_count(self) -> None:
        # Sizes 1, 2, 3, 4 -> median = (2 + 3) / 2 = 2.5.
        classes = [f"App|Ns.C{i:02d}" for i in range(10)]
        membership = [0] + [1] * 2 + [2] * 3 + [3] * 4
        stats = canonicalize_membership(classes, membership).stats
        self.assertEqual((1, 2, 3, 4), stats.size_vector)
        self.assertEqual(2.5, stats.median_size)
        self.assertEqual(10, stats.sizes_sum)

    def test_one_class(self) -> None:
        partition = canonicalize_membership(["App|Ns.Solo"], [0], isolated_class_ids={"App|Ns.Solo"})
        self.assertEqual(1, partition.stats.community_count)
        self.assertEqual(1, partition.stats.singleton_count)
        self.assertTrue(partition.stats.collapsed)  # a single group, trivially
        self.assertEqual(("App|Ns.Solo",), partition.canonical_vector)

    def test_empty_membership(self) -> None:
        partition = canonicalize_membership([], [])
        self.assertEqual(0, partition.stats.vertex_count)
        self.assertEqual(0, partition.stats.community_count)
        self.assertIsNone(partition.stats.min_size)
        self.assertIsNone(partition.stats.median_size)
        self.assertIsNone(partition.stats.max_size)
        self.assertIsNone(partition.stats.largest_share)
        self.assertFalse(partition.stats.collapsed)

    def test_length_mismatch_rejected(self) -> None:
        with self.assertRaises(ValueError):
            canonicalize_membership(CLASSES, [0, 0, 1])

    def test_non_integer_labels_rejected(self) -> None:
        with self.assertRaises(ValueError):
            canonicalize_membership(CLASSES, [0, 0, 1, "x"])
        with self.assertRaises(ValueError):
            canonicalize_membership(CLASSES, [0, 0, 1, True])

    def test_duplicate_classes_rejected(self) -> None:
        with self.assertRaises(ValueError):
            canonicalize_membership(["App|Ns.A", "App|Ns.A"], [0, 0])

    def test_unknown_isolated_class_rejected(self) -> None:
        with self.assertRaises(ValueError):
            canonicalize_membership(CLASSES, [0, 0, 1, 1], isolated_class_ids={"App|Ns.Ghost"})


class TestComembershipDifferences(unittest.TestCase):
    @staticmethod
    def brute_force(first, second) -> int:
        disagreements = 0
        n = len(first)
        for i in range(n):
            for j in range(i + 1, n):
                if (first[i] == first[j]) != (second[i] == second[j]):
                    disagreements += 1
        return disagreements

    def test_identical_and_renumbered_have_zero_differences(self) -> None:
        disagreeing, total, fraction = comembership_differences([0, 0, 1, 1], [8, 8, 3, 3])
        self.assertEqual(0, disagreeing)
        self.assertEqual(6, total)
        self.assertEqual(0.0, fraction)

    def test_hand_derived_difference_count(self) -> None:
        # [0,0,1,1] groups pairs AB, CD. [0,1,0,1] groups AC, BD.
        # Disagreeing pairs: AB, CD, AC, BD = 4 of 6.
        disagreeing, total, fraction = comembership_differences([0, 0, 1, 1], [0, 1, 0, 1])
        self.assertEqual(4, disagreeing)
        self.assertEqual(6, total)
        self.assertAlmostEqual(4 / 6, fraction)

    def test_matches_brute_force_on_random_partitions(self) -> None:
        rng = random.Random(20261228)
        for n in (1, 2, 7, 12):
            for _ in range(40):
                first = [rng.randrange(3) for _ in range(n)]
                second = [rng.randrange(4) for _ in range(n)]
                disagreeing, total, fraction = comembership_differences(first, second)
                self.assertEqual(self.brute_force(first, second), disagreeing)
                self.assertEqual(n * (n - 1) // 2, total)
                if total:
                    self.assertAlmostEqual(disagreeing / total, fraction)
                else:
                    self.assertIsNone(fraction)

    def test_no_pairs_is_undefined_fraction(self) -> None:
        self.assertEqual((0, 0, None), comembership_differences([0], [3]))
        self.assertEqual((0, 0, None), comembership_differences([], []))

    def test_length_mismatch_rejected(self) -> None:
        with self.assertRaises(ValueError):
            comembership_differences([0, 1], [0])


if __name__ == "__main__":
    unittest.main()
