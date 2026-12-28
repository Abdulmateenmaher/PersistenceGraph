"""Stage 4 Leiden and graph-loader tests.

Leiden expectations use graphs whose modularity-optimal grouping is known by
construction (strong within-group weights, negligible between-group weights);
no arbitrary Leiden output is hard-coded. Loader tests tamper with hand-built
Stage 3 directories and state the expected rejection.

Run from the repository root: python -m unittest discover -s analysis/tests -v
"""

from __future__ import annotations

import csv
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from analysis.persistence_graph.errors import GraphInputError
from analysis.persistence_graph.graph_loader import load_graphs
from analysis.persistence_graph.membership import canonicalize_membership

try:
    from analysis.tests.graph_fixture import refresh_manifest, two_group_edges, write_graph_dir
except ImportError:  # imported as a top-level test module by unittest discovery
    from graph_fixture import refresh_manifest, two_group_edges, write_graph_dir

try:
    import igraph  # noqa: F401

    HAS_IGRAPH = True
except ImportError:
    HAS_IGRAPH = False

if HAS_IGRAPH:
    from analysis.persistence_graph.leiden import (
        build_igraph_graph,
        modularity_of,
        partition_edges,
        partition_graph,
    )

GROUP_A = ["App|Ns.A1", "App|Ns.A2", "App|Ns.A3"]
GROUP_B = ["App|Ns.B1", "App|Ns.B2", "App|Ns.B3"]
ALL_CLASSES = GROUP_A + GROUP_B


def groups_of(class_ids, membership) -> set[frozenset[str]]:
    partition = canonicalize_membership(class_ids, membership)
    return {frozenset(c.members) for c in partition.communities}


@unittest.skipUnless(HAS_IGRAPH, "python-igraph is not installed in this environment")
class TestLeidenPartitioning(unittest.TestCase):
    def test_two_strongly_connected_groups(self) -> None:
        for seed in (1, 2, 3):
            membership, modularity, _graph = partition_edges(ALL_CLASSES, two_group_edges(), seed)
            self.assertEqual({frozenset(GROUP_A), frozenset(GROUP_B)}, groups_of(ALL_CLASSES, membership))
            self.assertIsNotNone(modularity)
            self.assertGreater(modularity, 0.0)

    def test_disconnected_components_stay_separate(self) -> None:
        edges = [e for e in two_group_edges() if e[2] > 1.0]  # drop the weak cross edge
        membership, _mod, _graph = partition_edges(ALL_CLASSES, edges, 1)
        self.assertEqual({frozenset(GROUP_A), frozenset(GROUP_B)}, groups_of(ALL_CLASSES, membership))

    def test_isolated_vertices_remain_singletons(self) -> None:
        classes = ALL_CLASSES + ["App|Ns.Iso"]
        membership, _mod, _graph = partition_edges(classes, two_group_edges(), 1)
        groups = groups_of(classes, membership)
        self.assertIn(frozenset({"App|Ns.Iso"}), groups)
        self.assertIn(frozenset(GROUP_A), groups)
        self.assertIn(frozenset(GROUP_B), groups)

    def test_one_class_graph(self) -> None:
        membership, modularity, graph = partition_edges(["App|Ns.Solo"], [], 5)
        self.assertEqual([0], membership)
        self.assertIsNone(modularity)
        self.assertEqual(1, graph.vcount())

    def test_empty_graph(self) -> None:
        graph = build_igraph_graph([], [])
        self.assertEqual([], partition_graph(graph, 1))
        self.assertIsNone(modularity_of(graph, []))

    def test_edgeless_graph_returns_singletons(self) -> None:
        # igraph 0.11.9 never terminates on edgeless modularity Leiden; the guarded
        # singleton result is the stable partition (see leiden.py documentation).
        classes = ["App|Ns.A", "App|Ns.B", "App|Ns.C"]
        membership, modularity, _graph = partition_edges(classes, [], 2)
        self.assertEqual([0, 1, 2], membership)
        self.assertIsNone(modularity)

    def test_same_seed_is_deterministic(self) -> None:
        _m1, _q1, graph = partition_edges(ALL_CLASSES, two_group_edges(), 4)
        first = partition_graph(graph, 4)
        partition_graph(graph, 9)  # intervening different-seed call must not leak RNG state
        second = partition_graph(graph, 4)
        self.assertEqual(first, second)

    def test_identical_graphs_with_shuffled_edge_input(self) -> None:
        edges = two_group_edges()
        shuffled = list(reversed(edges))
        first, _q1, _g1 = partition_edges(ALL_CLASSES, edges, 3)
        second, _q2, _g2 = partition_edges(ALL_CLASSES, shuffled, 3)
        self.assertEqual(first, second)  # sorted construction makes even labels agree

    def test_uniformly_rescaled_weights_keep_partition(self) -> None:
        edges = two_group_edges()
        scaled = [(a, b, w * 100.0) for a, b, w in edges]
        first, _q1, _g1 = partition_edges(ALL_CLASSES, edges, 2)
        second, _q2, _g2 = partition_edges(ALL_CLASSES, scaled, 2)
        self.assertEqual(
            canonicalize_membership(ALL_CLASSES, first).canonical_vector,
            canonicalize_membership(ALL_CLASSES, second).canonical_vector,
        )

    def test_seed_validation(self) -> None:
        graph = build_igraph_graph(ALL_CLASSES, two_group_edges())
        for bad_seed in (-1, 1.5, "1", True, None):
            with self.subTest(seed=bad_seed):
                with self.assertRaises(ValueError):
                    partition_graph(graph, bad_seed)

    def test_partition_completeness(self) -> None:
        membership, _mod, _graph = partition_edges(ALL_CLASSES, two_group_edges(), 1)
        self.assertEqual(len(ALL_CLASSES), len(membership))
        partition = canonicalize_membership(ALL_CLASSES, membership)
        self.assertEqual(len(ALL_CLASSES), partition.stats.sizes_sum)


@unittest.skipUnless(HAS_IGRAPH, "python-igraph is not installed in this environment")
class TestLeidenEdgeValidation(unittest.TestCase):
    def assert_rejected(self, edges) -> None:
        with self.assertRaises(ValueError):
            build_igraph_graph(ALL_CLASSES, edges)

    def test_negative_weight_rejected(self) -> None:
        self.assert_rejected([("App|Ns.A1", "App|Ns.A2", -1.0)])

    def test_zero_weight_rejected(self) -> None:
        self.assert_rejected([("App|Ns.A1", "App|Ns.A2", 0.0)])

    def test_nan_and_infinite_weights_rejected(self) -> None:
        self.assert_rejected([("App|Ns.A1", "App|Ns.A2", float("nan"))])
        self.assert_rejected([("App|Ns.A1", "App|Ns.A2", float("inf"))])

    def test_self_loop_rejected(self) -> None:
        self.assert_rejected([("App|Ns.A1", "App|Ns.A1", 1.0)])

    def test_duplicate_edges_rejected_including_reversed(self) -> None:
        self.assert_rejected([("App|Ns.A1", "App|Ns.A2", 1.0), ("App|Ns.A1", "App|Ns.A2", 2.0)])
        self.assert_rejected([("App|Ns.A1", "App|Ns.A2", 1.0), ("App|Ns.A2", "App|Ns.A1", 2.0)])

    def test_unknown_class_rejected(self) -> None:
        self.assert_rejected([("App|Ns.A1", "App|Ns.Ghost", 1.0)])

    def test_duplicate_class_list_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_igraph_graph(["App|Ns.A1", "App|Ns.A1"], [])


class TestGraphLoader(unittest.TestCase):
    """Loader validation needs no igraph; fixtures are hand-built Stage 3 directories."""

    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="pg-loader-test-"))
        self.addCleanup(lambda: shutil.rmtree(self.root, ignore_errors=True))

    def write_two_groups(self, **kwargs) -> Path:
        classes = list(reversed(ALL_CLASSES))  # file order shuffled; loader sorts ordinally
        edges = two_group_edges()
        by_config = {config_id: edges for config_id in ("G0", "T-G1", "T-G2")}
        by_config["E-G1"] = edges
        return write_graph_dir(self.root / "graphs", classes, by_config, **kwargs)

    def rewrite_edges(self, directory: Path, relative: str, rows: list[tuple[str, str, str]], *, refresh: bool = True) -> None:
        path = directory / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(["ClassA", "ClassB", "Weight"])
            writer.writerows(rows)
        if refresh:
            refresh_manifest(directory)

    def test_loads_available_and_unavailable_configurations(self) -> None:
        directory = self.write_two_groups()
        loaded = load_graphs(directory)
        self.assertEqual(tuple(sorted(ALL_CLASSES)), loaded.class_ids)
        self.assertTrue(loaded.graphs["G0"].available)
        self.assertTrue(loaded.graphs["T-G1"].available)
        self.assertTrue(loaded.graphs["E-G1"].available)
        self.assertFalse(loaded.graphs["T-G3"].available)
        self.assertFalse(loaded.graphs["T-G4"].available)
        self.assertFalse(loaded.graphs["E-G2"].available)
        self.assertEqual(7, len(loaded.graphs["T-G2"].edges))
        g0 = loaded.graphs["G0"]
        self.assertEqual(0, len(g0.isolated_class_ids))
        self.assertIn("G0.csv", loaded.input_hashes)
        self.assertIn("rule-E/G1.csv", loaded.input_hashes)

    def test_selected_configuration_subset(self) -> None:
        directory = self.write_two_groups()
        loaded = load_graphs(directory, ["T-G2", "G0"])
        self.assertEqual(["G0", "T-G2"], list(loaded.graphs.keys()))

    def test_negative_weight_rejected(self) -> None:
        directory = self.write_two_groups()
        self.rewrite_edges(directory, "G0.csv", [("App|Ns.A1", "App|Ns.A2", "-1.0")])
        with self.assertRaises(GraphInputError):
            load_graphs(directory, ["G0"])

    def test_nan_and_infinite_weights_rejected(self) -> None:
        for bad in ("nan", "inf", "-inf"):
            with self.subTest(weight=bad):
                directory = self.write_two_groups()
                self.rewrite_edges(directory, "G0.csv", [("App|Ns.A1", "App|Ns.A2", bad)])
                with self.assertRaises(GraphInputError):
                    load_graphs(directory, ["G0"])

    def test_duplicate_edge_rejected(self) -> None:
        directory = self.write_two_groups()
        self.rewrite_edges(
            directory, "G0.csv",
            [("App|Ns.A1", "App|Ns.A2", "1.0"), ("App|Ns.A2", "App|Ns.A1", "2.0")],
        )
        with self.assertRaises(GraphInputError):
            load_graphs(directory, ["G0"])

    def test_self_loop_rejected(self) -> None:
        directory = self.write_two_groups()
        self.rewrite_edges(directory, "G0.csv", [("App|Ns.A1", "App|Ns.A1", "1.0")])
        with self.assertRaises(GraphInputError):
            load_graphs(directory, ["G0"])

    def test_unknown_class_identifier_rejected(self) -> None:
        directory = self.write_two_groups()
        self.rewrite_edges(directory, "G0.csv", [("App|Ns.A1", "App|Ns.Ghost", "1.0")])
        with self.assertRaises(GraphInputError):
            load_graphs(directory, ["G0"])

    def test_tampered_file_fails_manifest_hash(self) -> None:
        directory = self.write_two_groups()
        self.rewrite_edges(directory, "G0.csv", [("App|Ns.A1", "App|Ns.A2", "999.0")], refresh=False)
        with self.assertRaises(GraphInputError):
            load_graphs(directory, ["G0"])

    def test_summary_pair_count_mismatch_rejected(self) -> None:
        directory = self.write_two_groups()
        summary_path = directory / "graph-summary.json"
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        summary["configurations"]["G0"]["positivePairs"] = 999
        summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        refresh_manifest(directory)
        with self.assertRaises(GraphInputError):
            load_graphs(directory, ["G0"])

    def test_available_file_missing_rejected(self) -> None:
        directory = self.write_two_groups()
        (directory / "G1.csv").unlink()
        refresh_manifest(directory)  # manifest no longer lists it; summary still says available
        with self.assertRaises(GraphInputError):
            load_graphs(directory, ["T-G1"])

    def test_empty_node_set_rejected(self) -> None:
        directory = Path(self.root) / "graphs"
        write_graph_dir(directory, [], {})
        with self.assertRaises(GraphInputError):
            load_graphs(directory, ["G0"])

    def test_available_empty_graph_is_partitionable_shape(self) -> None:
        directory = write_graph_dir(
            self.root / "solo", ["App|Ns.Solo"], {"G0": []}, available_empty=frozenset({"G0"})
        )
        loaded = load_graphs(directory, ["G0"])
        self.assertTrue(loaded.graphs["G0"].available)
        self.assertEqual((), loaded.graphs["G0"].edges)
        self.assertEqual(frozenset({"App|Ns.Solo"}), loaded.graphs["G0"].isolated_class_ids)

    def test_missing_nodes_file_rejected(self) -> None:
        with self.assertRaises(GraphInputError):
            load_graphs(self.root / "does-not-exist")


if __name__ == "__main__":
    unittest.main()
