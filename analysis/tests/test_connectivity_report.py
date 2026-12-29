"""Connectivity report tests (hand-derived components/groups).

Classes A B C D Iso; G0 edges A-B, C-D. Components {A,B},{C,D},{Iso}.
E1 writers A,B (group B); E2 writers C,D (group B); E3 writer D only.
"""

import csv
import tempfile
import unittest
from pathlib import Path

from analysis.persistence_graph.connectivity_report import (
    build_connectivity_report, classify_indirect_calls, write_connectivity_reports)

CLASSES = ["A", "B", "C", "D", "Iso"]
G0 = {(0, 1): 0.5, (2, 3): 0.5}
WRITERS = {"A": frozenset({"E1"}), "B": frozenset({"E1"}),
           "C": frozenset({"E2"}), "D": frozenset({"E2", "E3"})}
CONTEXT = {"E1": "Ctx", "E2": "Ctx", "E3": "Ctx"}


def report(**kwargs):
    return build_connectivity_report(CLASSES, G0, WRITERS, CONTEXT, **kwargs)


class TestConnectivityReport(unittest.TestCase):
    def test_components_isolation_and_distribution(self):
        result = report()
        self.assertEqual(result["component_sizes_descending"], [2, 2, 1])
        self.assertEqual(result["component_size_distribution"], {1: 1, 2: 2})
        self.assertEqual(result["isolated_classes"], ["Iso"])
        self.assertEqual(result["zero_degree_classes"], ["Iso"])
        self.assertEqual(result["group_counts"],
                         {"A_eligible_multi_writer": 2, "B_connected": 2,
                          "C_spanning_components": 0, "D_isolated_writer": 0})

    def test_writer_and_entity_rows(self):
        result = report()
        writers = {w["class_id"]: w for w in result["writers"]}
        self.assertEqual(writers["A"]["degree"], 1)
        self.assertAlmostEqual(writers["A"]["strength"], 0.5)
        self.assertEqual(writers["A"]["component_size"], 2)
        self.assertFalse(writers["A"]["isolated"])
        self.assertEqual(writers["D"]["entities_written"], ["E2", "E3"])
        self.assertNotIn("Iso", writers)  # never writes: no writer row

        entities = {e["entity_id"]: e for e in result["entities"]}
        self.assertEqual(set(entities), {"E1", "E2", "E3"})  # ALL entities with writers
        self.assertTrue(entities["E1"]["connected_subset_b"])
        self.assertFalse(entities["E3"]["eligible_group_a"])
        pair = entities["E1"]["writer_pair_reachability"][0]
        self.assertTrue(pair["same_component"])

    def test_spanning_and_isolated_writer_groups(self):
        writers = {"A": frozenset({"E1"}), "Iso": frozenset({"E1"})}
        result = build_connectivity_report(CLASSES, G0, writers, {"E1": "Ctx"})
        entity = result["entities"][0]
        self.assertTrue(entity["eligible_group_a"])
        self.assertTrue(entity["spanning_subset_c"])
        self.assertTrue(entity["isolated_writer_subset_d"])  # overlapping subset D
        self.assertFalse(entity["writer_pair_reachability"][0]["same_component"])

    def test_indirect_dispatch_never_becomes_edge(self):
        result = report(indirect_calls=[
            {"caller": "A", "target": "ISender", "call_name": "Send", "kind": "mediator"}])
        diag = result["indirect_dispatch_diagnostics"]
        self.assertEqual(len(diag), 1)
        self.assertEqual(diag[0]["category"], "mediator_dispatch_diagnostic")
        self.assertFalse(diag[0]["counts_as_g0_edge"])
        writers = {w["class_id"]: w for w in result["writers"]}
        self.assertEqual(writers["A"]["degree"], 1)  # unchanged: no invented edge

    def test_classify_indirect_generic(self):
        rows = classify_indirect_calls([{"caller": "A", "target": "External", "kind": "interface"}])
        self.assertEqual(rows[0]["category"], "mediator_dispatch_diagnostic")
        rows = classify_indirect_calls([{"caller": "A"}])
        self.assertEqual(rows[0]["category"], "unresolved_indirect_diagnostic")

    def test_empty_population_status(self):
        result = build_connectivity_report([], None, {}, {})
        self.assertEqual(result["status"], "EMPTY_POPULATION")
        self.assertEqual(result["entities"], [])

    def test_write_reports_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = write_connectivity_reports(report(), Path(tmp) / "out")
            self.assertTrue(all(p.is_file() for p in paths))
            with (Path(tmp) / "out" / "entities.csv").open(newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual([r["entity_id"] for r in rows], ["E1", "E2", "E3"])
            self.assertEqual(rows[0]["writers"], "A;B")
            self.assertEqual(rows[0]["eligible_group_a"], "true")


if __name__ == "__main__":
    unittest.main()
