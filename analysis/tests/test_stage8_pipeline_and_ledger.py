"""Stage 8 pipeline adapter, approved-formula and safe-resume regression tests."""

import csv
import io
from pathlib import Path
import subprocess
import unittest

from analysis.persistence_graph.stage8_cases import stage8_formal_gate
from analysis.persistence_graph.stage8_ledger import (
    LEDGER_COLUMNS,
    ledger_csv_bytes,
    resume_state,
    synthetic_plan,
    synthetic_run_id,
    validate_synthetic_plan,
)
from analysis.persistence_graph.stage8_orchestration import PROTOCOL, ROOT, identity

PROTOCOL_DIR = ROOT / "protocol"
from analysis.persistence_graph.stage8_pipeline import (
    Stage8Snapshot,
    synthetic_extraction,
    synthetic_graphs,
    synthetic_partition,
)


class TestStage8Ledger(unittest.TestCase):
    def test_csv_projects_nested_metrics_and_does_not_fill_unavailable_scores(self):
        rows = [
            {"graph_hash": "abc", "status": "success", "metrics": {
                "split_rate": 0.0, "crossing_rate": 0.125, "largest_share": 0.5,
                "separation_rate": 0.25, "mixing_rate": None}},
            {"status": "unavailable", "reason": "no layer"},
            {"status": "failure", "reason": "exception"},
        ]
        first, *missing = csv.DictReader(io.StringIO(ledger_csv_bytes(rows).decode()))
        self.assertEqual(first["graph_sha256"], "abc")
        self.assertEqual(first["split_rate"], "0.0")
        self.assertEqual(first["writer_separation_rate"], "0.0")
        self.assertEqual(first["crossing_rate"], "0.125")
        self.assertEqual(first["largest_share"], "0.5")
        self.assertEqual(first["separation_rate"], "0.25")
        self.assertEqual(first["mixing_rate"], "")
        for row in missing:
            self.assertTrue(row["reason"])
            self.assertEqual(row["split_rate"], "")

    def test_plan_shape_and_ids(self):
        rows = synthetic_plan()
        self.assertEqual(len(rows), 140)
        self.assertTrue(validate_synthetic_plan(rows)["valid"])
        self.assertEqual(len({r["run_id"] for r in rows}), 140)
        self.assertTrue(all(r["run_id"].startswith("dev-S8-") for r in rows))
        self.assertEqual(synthetic_run_id("A", "G0", 1), "dev-S8-A01-G0-01")
        self.assertEqual(synthetic_run_id("B", "E-G2", 10, 2), "dev-S8-B10-E-G2-02")
        with self.assertRaises(ValueError):
            synthetic_run_id("C", "G0", 1)
        with self.assertRaises(ValueError):
            synthetic_run_id("A", "G5", 1)
        with self.assertRaises(ValueError):
            synthetic_run_id("A", "G0", 11)

    def test_resume_state_full_and_partial(self):
        plan = synthetic_plan()
        full = [{**row, "status": "success", "reason": ""} for row in plan]
        state = resume_state(plan, full)
        self.assertEqual(state["status"], "COMPLETE")
        self.assertEqual(state["completed_count"], 140)
        self.assertEqual(state["remaining_count"], 0)
        partial = [{**row, "status": "success", "reason": ""} for row in plan[:40]]
        interrupted = resume_state(plan, partial)
        self.assertEqual(interrupted["status"], "INTERRUPTED")
        self.assertEqual(interrupted["completed_count"], 40)
        self.assertEqual(interrupted["remaining_count"], 100)
        self.assertEqual(interrupted["next_attempts"][0]["run_id"], plan[40]["run_id"])

    def test_resume_first_success_wins_and_retries(self):
        plan = synthetic_plan()
        base = plan[0]
        retry2 = {**base, "attempt": 2, "run_id": base["run_id"][:-2] + "02",
                  "status": "success", "reason": ""}
        failed1 = {**base, "status": "failure", "reason": "backend error"}
        state = resume_state(plan, [failed1, retry2])
        self.assertEqual(state["remaining_count"], 139)
        self.assertIn(retry2["run_id"], state["completed_first_success"])
        # Once an earlier attempt succeeds, a later retry must not override it.
        state2 = resume_state(plan, [
            {**base, "status": "success", "reason": ""},
            {**retry2, "status": "failure", "reason": "later"},
        ])
        self.assertIn(base["run_id"], state2["completed_first_success"])

    def test_resume_rejects_invalid_ledger_states(self):
        plan = synthetic_plan()
        base = plan[0]
        with self.assertRaises(ValueError):
            resume_state(plan, [{**base, "status": "planned"}])
        with self.assertRaises(ValueError):
            resume_state(plan, [{**base, "status": "failure", "reason": ""}])
        with self.assertRaises(ValueError):
            resume_state(plan, [{**base, "status": "success", "reason": "", "seed": 2}])
        with self.assertRaises(ValueError):
            resume_state(plan, [{**base, "status": "success", "reason": "", "run_id": "A01-SG0-01"}])
        with self.assertRaises(ValueError):
            resume_state(plan, [{**base, "status": "success", "reason": ""},
                                {**base, "status": "success", "reason": ""}])
        missing_first = {**base, "attempt": 2, "run_id": base["run_id"][:-2] + "02",
                         "status": "success", "reason": ""}
        with self.assertRaises(ValueError):
            resume_state(plan, [missing_first])
        self.assertEqual(len(LEDGER_COLUMNS), 21)


class TestStage8Pipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ident = identity(stage8_formal_gate(PROTOCOL_DIR))
        cls.snapshot = Stage8Snapshot(cls.ident, PROTOCOL_DIR)
        cls.extraction = synthetic_extraction(cls.snapshot)
        cls.graphs = synthetic_graphs(cls.snapshot, cls.extraction)
        cls.attempt = synthetic_partition(
            cls.snapshot, cls.extraction, cls.graphs, "G2", 1, 1, "A"
        )

    def test_approved_graph_identity_and_all_configurations(self):
        self.assertLessEqual(self.graphs["identity_max_deviation"], 1e-12)
        self.assertEqual(set(self.graphs["edge_maps"]),
                         {"G0", "G1", "G2", "G3", "G4", "E-G1", "E-G2"})
        self.assertTrue(all(self.graphs["layers"].s is not None for _ in [0]))
        self.assertEqual(self.attempt["status"], "success")
        self.assertEqual(self.attempt["rule"], "T")
        self.assertEqual(self.attempt["scoring_rule"], "T")

    def test_partition_and_snapshot_determinism(self):
        again = synthetic_partition(
            Stage8Snapshot(self.ident, PROTOCOL_DIR), synthetic_extraction(self.snapshot),
            synthetic_graphs(self.snapshot, self.extraction), "G2", 1, 1, "A"
        )
        self.assertEqual(again["membership_hash"], self.attempt["membership_hash"])
        self.assertEqual(again["metrics"], self.attempt["metrics"])
        self.assertEqual(self.snapshot.digest, Stage8Snapshot(self.ident, PROTOCOL_DIR).digest)

    def test_unavailable_configuration_is_explicit(self):
        empty = dict(self.graphs, edge_maps={"G2": {}})
        row = synthetic_partition(self.snapshot, self.extraction, empty, "G2", 1, 1, "A")
        self.assertEqual(row["status"], "unavailable")
        self.assertIn("layer", row["reason"])

    def test_framework_revision_is_pinned(self):
        self.assertEqual(len(self.ident["framework_revision"]), 40)
        self.assertTrue(self.ident["synthetic"])
        self.assertEqual(self.ident["protocol"], PROTOCOL)
        self.assertEqual(self.ident["schema"], "persistencegraph.stage8.synthetic/1")
        checkout = Path(__file__).resolve().parents[2]
        self.assertEqual(ROOT.resolve(), checkout)
        head = subprocess.check_output(
            ["git", "rev-parse", "--verify", "HEAD"], cwd=checkout, text=True
        ).strip()
        self.assertEqual(self.ident["framework_revision"], head)


if __name__ == "__main__":
    unittest.main()
