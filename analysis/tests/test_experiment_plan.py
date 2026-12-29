"""Experiment-plan tests: 140-attempt matrix, safe resume, DRAFT blocking."""

import tempfile
import unittest
from pathlib import Path

from analysis.persistence_graph.experiment_plan import (
    execute_formal_plan, formal_run_id, generate_plan, resume_plan,
    validate_plan, write_plan_outputs)
from analysis.persistence_graph.stage6_cases import FormalExecutionBlocked

REPO = Path(__file__).resolve().parents[2]


class TestPlan(unittest.TestCase):
    def test_matrix_is_140_with_table_c11_ids(self):
        plan = generate_plan()
        self.assertEqual(len(plan), 140)  # 2 cases x 7 configs x 10 seeds
        self.assertEqual(plan[0]["run_id"], "A01-SG0-01")
        self.assertEqual(plan[1]["run_id"], "A01-TG1-01")
        self.assertIn("B10-EG2-01", {r["run_id"] for r in plan})
        self.assertTrue(validate_plan(plan)["valid"])
        for row in plan:  # blank results: awaiting runs, never prefilled
            self.assertEqual(row["split"], "")
            self.assertEqual(row["status"], "planned")

    def test_run_id_validation(self):
        self.assertEqual(formal_run_id("B", 7, "T", "G2"), "B07-TG2-01")
        with self.assertRaises(ValueError):
            formal_run_id("A", 1, "E", "G3")  # E replays only G1/G2
        with self.assertRaises(ValueError):
            formal_run_id("A", 11, "T", "G1")

    def test_validate_detects_duplicates_and_gaps(self):
        plan = generate_plan()
        broken = plan[:-1] + [dict(plan[0])]
        validation = validate_plan(broken)
        self.assertFalse(validation["valid"])
        self.assertTrue(any("duplicate" in i for i in validation["issues"]))

    def test_write_outputs_and_overwrite_refusal(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "plan"
            paths = write_plan_outputs(generate_plan(), out)
            self.assertTrue(all(p.is_file() for p in paths))
            lines = (out / "experiment-plan.csv").read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 141)  # header + 140
            with self.assertRaises(FileExistsError):
                write_plan_outputs(generate_plan(), out)


class TestResume(unittest.TestCase):
    def test_first_success_completes_and_rest_stays_open(self):
        plan = generate_plan()
        done = plan[0]
        ledger = [
            {"run_id": done["run_id"], "case_code": "A", "seed": 1, "rule": "S",
             "graph": "G0", "status": "success"},
            {"run_id": "A01-TG1-01", "case_code": "A", "seed": 1, "rule": "T",
             "graph": "G1", "status": "failure"},  # stays open for a retry
            {"run_id": "XX99-ZZ9-99", "status": "success"},  # unknown to plan
        ]
        result = resume_plan(plan, ledger)
        self.assertEqual(result["completed_count"], 1)
        self.assertEqual(result["remaining_count"], 139)
        self.assertEqual(result["unknown_ledger_run_ids"], ["XX99-ZZ9-99"])
        remaining_ids = {r["run_id"] for r in result["remaining"]}
        self.assertIn("A01-TG1-01", remaining_ids)
        self.assertNotIn(done["run_id"], remaining_ids)


class TestGateBlocking(unittest.TestCase):
    def test_execute_blocked_under_draft_protocol(self):
        with self.assertRaises(FormalExecutionBlocked) as ctx:
            execute_formal_plan(generate_plan(), REPO / "protocol")
        self.assertIn("blocked", str(ctx.exception).lower())


if __name__ == "__main__":
    unittest.main()
