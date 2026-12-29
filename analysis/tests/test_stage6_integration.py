"""Synthetic checks of Stage 6 safeguards and local Windows shells."""
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from analysis.stage6 import main
from analysis.persistence_graph.community_diagnostics import compute_partition_diagnostics
from analysis.persistence_graph.connectivity_report import build_connectivity_report, frozen_groups
from analysis.persistence_graph.experiment_plan import generate_plan, resume_plan, validate_plan
from analysis.persistence_graph.graph_compare import compare_graphs
from analysis.persistence_graph.paired_statistics import paired_contrasts, per_config_summary
from analysis.persistence_graph.randomization import partition_controls
from analysis.persistence_graph.stage6_cases import fingerprint_file

ROOT = Path(__file__).resolve().parents[2]


class IntegrationTests(unittest.TestCase):
    def test_retry_identity_and_failures(self):
        plan = generate_plan()
        first = dict(run_id="A01-SG0-01", status="failure")
        result = resume_plan(plan, [first])
        self.assertEqual(result["next_attempts"][0]["run_id"], "A01-SG0-02")
        second = dict(run_id="A01-SG0-02", status="success")
        third = dict(run_id="A01-SG0-03", status="success")
        result = resume_plan(plan, [third, first, second])
        self.assertEqual(result["completed_first_success"], ["A01-SG0-02"])
        self.assertEqual(result["attempt_counts"]["failure"], 1)
        for ledger in ([second], [first, first], [dict(first, seed=2)],
                       [first, dict(second, revision="other")], [dict(first, status="")]):
            with self.assertRaises(ValueError):
                resume_plan(plan, ledger)
        plan[1]["formula"] = "invalid"
        self.assertFalse(validate_plan(plan)["valid"])

    def test_no_formal_io_or_fallback(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()) as errors:
            with patch("analysis.persistence_graph.leiden.partition_edges", side_effect=ValueError("injected")) as call:
                self.assertEqual(main(["plan", "--output", tmp]), 0)
                call.assert_not_called()
                self.assertEqual(main(["synthetic-test", "--output", tmp + "/synth"]), 2)
                self.assertFalse((Path(tmp)/"synth/report.json").exists())
            self.assertEqual(main(["sample-jellyfin", "--frame", "does-not-exist", "--output", tmp]), 2)
            self.assertEqual(main(["reviewer-package", "--manifest", "missing", "--analyst-mapping", "missing",
                                   "--output", tmp]), 2)
            self.assertEqual(errors.getvalue().count("Formal experiment execution is blocked"), 2)
            self.assertEqual(main(["plan", "--output", tmp, "--overwrite"]), 2)

    def test_tolerance_and_differences(self):
        diff = compare_graphs("G2-G1", {(0, 1): .25 + 5e-13}, {(0, 1): .25})
        self.assertEqual(diff["changed_pairs"], 0)
        self.assertEqual(diff["counts_by_tolerance"]["1e-13"]["changed"], 1)
        self.assertFalse(diff["exactly_equal"])
        self.assertGreater(diff["absolute_differences"]["0-1"], 0)
        with self.assertRaises(ValueError):
            compare_graphs("G1-G0", {(0, 1): 0}, {})

    def test_no_site_estimation_and_frozen_groups(self):
        classes = ["A", "B", "C"]
        baseline = {(0, 1): 1.0}
        report = build_connectivity_report(classes, baseline, {"A": {"X"}, "C": {"X"}}, {"X": "ctx"},
                                            indirect_calls=[{"Reason": "interfaceDispatch", "Evidence": "ISender.Send(x)"}])
        self.assertTrue(report["indirect_dispatch_diagnostics"][0]["sender_send"])
        self.assertEqual(report["writers"][0]["neighbours"], ["B"])
        diag = compute_partition_diagnostics(classes, [1, 1, 2], writers_by_entity={"X": ("A", "A", "C")},
                                              g0_edges=baseline, entity_groups=frozen_groups(report))
        self.assertEqual(diag["g0_isolated_classes"], ["C"])
        self.assertIsNone(diag["crossing_rate"])
        self.assertIsNone(diag["total_call_sites"])
        self.assertEqual(diag["entities"][0]["writer_count"], 2)
        self.assertEqual(diag["subset_rates"]["isolated_writer_d"]["split_rate"], 1)
        with self.assertRaises(ValueError):
            compute_partition_diagnostics(classes, [1, 2, 1], writers_by_entity={"X": ("A", "B")},
                                          entity_groups=frozen_groups(report))

    def test_approved_controls(self):
        result = partition_controls(["A", "B", "C"], [0, 0, 1], case_code="B", graph_index=1, leiden_seed=3,
                                    labelled={"A": "fixture", "B": "fixture", "C": "other"},
                                    structural_counts={("A", "B"): 3, ("B", "C"): 1}, writers_by_entity={"e": ("A", "B")})
        self.assertEqual(result["crossing_rate"]["observed"], .25)
        self.assertEqual(result["split_rate"], result["separation_rate"])
        self.assertEqual(result["mixing_rate"]["seed"], 1020103)
        self.assertTrue(all(row["n_valid"] == 1000 for row in result.values()))

    def test_dispersion_denominators_and_revision(self):
        records = [dict(case="fixture", config="G0", seed=i, status="success", revision="a",
                        metrics={"rate": v}, membership=[0, 0, 1]) for i, v in enumerate([.2, .5, None], 1)]
        records.append(dict(records[0], config="G1", membership=[0, 1, 1]))
        summary = per_config_summary(records, ["rate"])["per_config"]["fixture|G0"]["metrics"]["rate"]
        self.assertEqual((summary["range"], summary["missing_success_values"]), (.3, 1))
        paired = paired_contrasts(records, ["rate"], rate_metrics=("rate",))["per_case"]["fixture"]["G1-G0"]
        self.assertEqual(paired["pair_counts"][0]["changed"], 2)
        self.assertEqual(paired["unmatched_seeds"], [2, 3])
        records[-1]["revision"] = "b"
        with self.assertRaises(ValueError):
            paired_contrasts(records, ["rate"])

    def shell_modes(self, shell):
        with tempfile.TemporaryDirectory(prefix="stage six ") as tmp:
            root = Path(tmp)
            (root / "classes.txt").write_text("X\nY\n")
            (root / "labels.json").write_text('{"X":"fixture"}')
            def invoke(mode, *extra, success=True):
                cmd = [shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                       str(ROOT / "scripts/Complete-Stage6.ps1"), "-Mode", mode,
                       "-OutputDir", "run one", "-PythonExecutable", sys.executable, *extra]
                proc = subprocess.run(cmd, cwd=root, capture_output=True, text=True, errors="replace", timeout=60,
                                      env={k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"})
                self.assertEqual(proc.returncode == 0, success, proc.stdout + proc.stderr)
            invoke("Preflight")
            invoke("pLAn")
            invoke("Plan", success=False)
            invoke("Readiness")
            invoke("SyntheticTest")
            args = ("-ClassesPath", "classes.txt", "-LabelsPath", "labels.json")
            invoke("Validate", *args)
            invoke("Validate", *args, success=False)
            out = root/"run one"
            self.assertEqual(json.loads((out/"label-validation.json").read_text())["coverage"], .5)
            self.assertFalse(json.loads((out/"readiness/stage6-readiness.json").read_text())["formal_execution_authorized"])
            self.assertEqual(len(json.loads((out/"plan/experiment-plan.json").read_text())["rows"]), 140)
            manifest = json.loads((out/"synthetic/manifest.json").read_text())
            self.assertEqual(len(manifest["output_sha256"]), 3)
            for name, digest in manifest["output_sha256"].items():
                self.assertEqual(fingerprint_file(out/"synthetic"/name), digest)

    @unittest.skipUnless(shutil.which("powershell.exe"), "Windows PowerShell unavailable")
    def test_windows_powershell(self):
        self.shell_modes("powershell.exe")

    @unittest.skipUnless(shutil.which("pwsh"), "PowerShell 7 unavailable")
    def test_pwsh(self):
        self.shell_modes("pwsh")
