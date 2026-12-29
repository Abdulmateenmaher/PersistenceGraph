"""Stage 6 reporting / readiness / CLI tests."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from analysis.persistence_graph.experiment_plan import generate_plan
from analysis.persistence_graph.stage6_readiness import (
    BLOCKED, PENDING_RESEARCHER, build_stage6_readiness, write_stage6_readiness)
from analysis.persistence_graph.stage6_reporting import (
    SYNTHETIC_BANNER, build_run_manifest, c11_template_rows, environment_details,
    markdown_summary, write_report_bundle)
from analysis.stage6 import main as stage6_main

REPO = Path(__file__).resolve().parents[2]
PROTOCOL_DIR = REPO / "protocol"


class TestReporting(unittest.TestCase):
    def test_environment_and_manifest(self):
        env = environment_details(PROTOCOL_DIR)
        self.assertIn("python_version", env)
        self.assertEqual(env["protocol_fingerprint"],
                         "72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8")
        manifest = build_run_manifest(case={"code": "A"}, source_commit="a" * 40,
                                      configurations=["G0"], seeds=[1],
                                      artifact_hashes={"f.csv": "0" * 64}, synthetic=True)
        self.assertEqual(manifest["banner"], SYNTHETIC_BANNER)
        self.assertTrue(manifest["synthetic"])

    def test_c11_template_rows_blank(self):
        rows = c11_template_rows(generate_plan())
        self.assertEqual(len(rows), 140)
        self.assertTrue(all(r["split"] == "" and r["calls"] == "" for r in rows))
        self.assertIn("awaiting", rows[0]["note"])

    def test_markdown_unavailable_never_zero(self):
        report = {"unit_of_analysis": "case",
                  "per_case": {"A": {"G1-G0": {"matched_seed_attempts": 0,
                                               "metrics": {"split_rate": {
                                                   "n": 0, "median": None, "mean": None,
                                                   "min": None, "max": None, "increases": 0,
                                                   "ties": 0, "decreases": 0}}}}}}
        text = markdown_summary(report)
        self.assertIn("unavailable", text)
        self.assertNotIn("Formal results remain empty", text.replace(
            "Formal results remain empty until authorised execution under a frozen protocol.", ""))
        synthetic = markdown_summary(report, synthetic=True)
        self.assertTrue(synthetic.startswith(f"> **{SYNTHETIC_BANNER}**"))

    def test_write_bundle(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "bundle"
            report = {"per_case": {}}
            manifest = build_run_manifest(case=None, source_commit=None, configurations=[],
                                          seeds=[], artifact_hashes={}, synthetic=True)
            paths = write_report_bundle(report, manifest, out, synthetic=True)
            self.assertTrue(all(p.is_file() for p in paths))
            self.assertTrue((out / "summary.md").read_text(encoding="utf-8").startswith("> **"))


class TestReadiness(unittest.TestCase):
    def test_readiness_blocked_and_decisions_pending(self):
        report = build_stage6_readiness(PROTOCOL_DIR)
        data = report.to_dict()
        self.assertFalse(data["formal_execution_authorized"])
        statuses = {i["component"]: i["status"] for i in data["items"]}
        self.assertEqual(statuses["formal_execution_gate"], BLOCKED)
        for decision in ("D1", "D2", "D3", "D4", "D5", "D6", "D7"):
            self.assertEqual(statuses[f"researcher_decision_{decision}"], PENDING_RESEARCHER)
        self.assertEqual(statuses["stage5_human_validation"], "DEFERRED")

    def test_write_readiness(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "readiness"
            paths = write_stage6_readiness(build_stage6_readiness(PROTOCOL_DIR), out)
            self.assertTrue(all(p.is_file() for p in paths))
            text = (out / "stage6-readiness.md").read_text(encoding="utf-8")
            self.assertIn("BLOCKED_BY_PROTOCOL", text)


class TestStage6Cli(unittest.TestCase):
    def _run(self, argv):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            code = stage6_main(argv)
        return code, buffer.getvalue()

    def test_preflight_and_gate(self):
        code, out = self._run(["preflight"])
        self.assertEqual(code, 0, out)
        self.assertIn("72df430c", out)
        self.assertIn("Formal execution allowed: false", out)
        code, out = self._run(["gate-check"])
        self.assertEqual(code, 0, out)
        self.assertIn("blocked", out.lower())

    def test_plan_and_synthetic(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out = self._run(["plan", "--output", str(Path(tmp) / "plan")])
            self.assertEqual(code, 0, out)
            self.assertEqual(len((Path(tmp) / "plan" / "experiment-plan.csv")
                                 .read_text(encoding="utf-8").splitlines()), 141)
            code, out = self._run(["synthetic-test", "--output", str(Path(tmp) / "synth")])
            self.assertEqual(code, 0, out)
            self.assertIn("SYNTHETIC DEMONSTRATION", out)
            report = json.loads((Path(tmp) / "synth" / "report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["banner"], SYNTHETIC_BANNER)
            for label in ("G0", "G1", "G2"):
                diag = report["diagnostics"][label]
                self.assertTrue(0.0 <= diag["crossing_rate"] <= 1.0)
                self.assertEqual(diag["total_call_sites"], 11)  # 5+5+1 hand fixture

    def test_synthetic_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = str(Path(tmp) / "synth")
            self.assertEqual(self._run(["synthetic-test", "--output", target])[0], 0)
            code, _out = self._run(["synthetic-test", "--output", target])
            self.assertEqual(code, 2)

    def test_validate_labels_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            classes = Path(tmp) / "classes.txt"
            classes.write_text("A\nB\nC\n", encoding="utf-8")
            labels = Path(tmp) / "labels.json"
            labels.write_text(json.dumps({"A": "M1", "B": "M1", "C": "M2"}), encoding="utf-8")
            out_json = Path(tmp) / "validation.json"
            code, out = self._run(["validate-labels", "--classes", str(classes),
                                   "--labels", str(labels), "--output", str(out_json)])
            self.assertEqual(code, 0, out)
            payload = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(payload["coverage"], 1.0)


if __name__ == "__main__":
    unittest.main()
