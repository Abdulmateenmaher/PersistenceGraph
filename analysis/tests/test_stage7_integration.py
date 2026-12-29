"""Sealed, fictional fixtures only. Tests never locate or use a real review package."""

import csv
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from analysis import stage7
from analysis.persistence_graph.rescoring import CONFIGS
from analysis.persistence_graph.stage6_reporting import hash_tree
from analysis.persistence_graph.stage7_evaluation import attempts
from analysis.persistence_graph.stage7_inputs import encode, fixture, load_fixture


class Contracts(unittest.TestCase):
    def test_stage6_projection(self):
        data = fixture({})
        inputs, _, labels, refs, predicted, paths, negatives = load_fixture(data, {})
        self.assertEqual(11, len(paths))
        self.assertEqual(4, len(negatives))
        self.assertEqual(6, len(labels.labelled))
        self.assertEqual(12, len(inputs.class_ids))
        for group in (refs, predicted):
            (b,) = [s for s in group if s.family == "WriteB"]
            self.assertEqual(("6:1-6:6", "7:1-7:6"), b.changes)
            self.assertNotIn(b.entity, inputs.writers_of("E", b.owner))
            self.assertIn(b.entity, inputs.writers_of("T", b.owner))

    def test_incompatible_records(self):
        for section, key in (
            ("identity", "synthetic"),
            ("identity", "framework_revision"),
            ("frame", "case"),
            ("frame", "revision"),
            ("frame", "class_ids"),
            ("frame", "entities"),
            ("selection", "prediction_lock"),
            ("mapping", "revision"),
            ("modules", "revision"),
            ("decisions", "source_span"),
            ("decisions", "operation_family"),
        ):
            data = fixture({})
            target = data[section]
            if isinstance(target, list):
                target = target[0]
            target[key] = "different"
            with self.assertRaises(ValueError):
                load_fixture(data, {})

    def test_refuses_formal_and_unknown_arguments(self):
        for args in (
            ["formal"],
            ["synthetic-test", "--force"],
            ["synthetic-test", "--input", "ignored"],
            ["validate"],
            ["replay"],
            ["formal", "--input", "ignored"],
        ):
            r = subprocess.run(
                [sys.executable, "-m", "analysis.stage7", *args],
                cwd=stage7.ROOT,
                check=False,
                capture_output=True,
            )
            self.assertNotEqual(0, r.returncode)
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(stage7.readiness(Path(tmp))["formal_execution_allowed"])

    def test_dry_modes(self):
        before = hash_tree(stage7.ROOT / "protocol")
        with patch("analysis.stage7.evaluate", side_effect=AssertionError):
            for mode in ("preflight", "plan", "readiness"):
                out = stage7.run(mode)
                self.assertEqual(0, out["measurements"])
                self.assertFalse(out["gate"]["formal_execution_allowed"])
                self.assertEqual(stage7.PROTOCOL, out["gate"]["protocol_fingerprint"])
        self.assertEqual(before, hash_tree(stage7.ROOT / "protocol"))

    def test_protected_destinations(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("artifacts", "protocol", "manual-review", "pilot", "Formal", "Jellyfin"):
                path = Path(tmp) / name / "untouched"
                with self.assertRaises(ValueError):
                    stage7.run("synthetic-test", path)
                self.assertFalse(path.parent.exists())

    def test_unavailable_and_failed_ledger(self):
        graphs = {cfg: None for cfg in CONFIGS}
        graphs["G0"] = {(0, 1): 1}
        with patch(
            "analysis.persistence_graph.stage7_evaluation.partition_edges",
            side_effect=RuntimeError("fixture"),
        ):
            ledger, ok = attempts(graphs, ["A", "B"])
        self.assertFalse(ok)
        self.assertEqual(60, sum(r["status"] == "unavailable" for r in ledger))
        self.assertEqual(10, sum(r["status"] == "failure" for r in ledger))


class Pipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.directory = Path(folder.name)
        cls.first = cls.directory / "synthetic run Ω"
        cls.verified = stage7.run("synthetic-test", cls.first)
        cls.result = json.loads((cls.first / "stage7-summary.json").read_bytes())

    def test_accounting(self):
        self.assertEqual(70, len(self.result["ledger"]))
        self.assertEqual(280, len(self.result["rescoring"]))
        self.assertTrue(all(r["original_hash"] == r["verified_hash"] for r in self.result["rescoring"]))
        self.assertEqual(40, len(self.result["rebuilt"]))
        self.assertEqual(120, len(self.result["randomized"]))
        self.assertTrue(all(r["control"]["n_valid"] == 1000 for r in self.result["randomized"]))
        self.assertTrue(
            all(
                v["identity_max_deviation"] <= 1e-12
                for v in self.result["graph_checks"]["comparisons"][0]["identity"].values()
            )
        )
        e, t = [self.result["extraction"][k] for k in "ET"]
        self.assertEqual(5, t["sites"]["micro"]["Overall"]["tp"])
        self.assertAlmostEqual(11 / 3, t["design"]["Overall"]["estimated"]["fn"])
        self.assertEqual(1, t["recovery"]["sets"]["exact"])
        self.assertEqual(2, t["recovery"]["sets"]["eligible"])
        self.assertEqual(3 / 6, e["overall_coverage"]["writers"]["value"])
        self.assertEqual(4 / 6, t["overall_coverage"]["writers"]["value"])
        self.assertIsNone(self.result["agreement"]["diagnostic"]["value"])

    def test_leakage_and_denominators(self):
        inputs, _, labels, *_ = load_fixture(fixture({}), {})
        self.assertNotIn("labelled", vars(inputs))
        self.assertEqual((6, 1, 5), (len(labels.labelled), len(labels.ambiguous), len(labels.unassigned)))
        for r in self.result["ledger"]:
            self.assertEqual(10, r["diagnostics"]["total_call_sites"])
            self.assertEqual(6, r["architecture"]["same_module_pairs"])
            self.assertEqual(9, r["architecture"]["different_module_pairs"])
            self.assertEqual(12, sum(r["diagnostics"]["size_vector"]))

    def test_reports(self):
        for path in self.first.glob("*.csv"):
            with path.open(encoding="utf8", newline="") as f:
                rows = list(csv.DictReader(f, strict=True))
                self.assertTrue(rows)
                self.assertTrue(all(r["case"] == "SyntheticLedger" and None not in r for r in rows))
        with self.assertRaises(ValueError):
            encode({"metric": float("nan")})

    def test_replay(self):
        r = stage7.run("replay", self.directory / "again", self.first)
        self.assertEqual("IDENTICAL", r["status"])
        self.assertEqual(self.verified["manifest"], r["manifest"])
        self.assertEqual(hash_tree(self.first), hash_tree(self.directory / "again"))

    def test_membership_cannot_be_replaced_by_rehashing_summary(self):
        target = self.directory / "changed"
        shutil.copytree(self.first, target)
        summary = target / "stage7-summary.json"
        data = json.loads(summary.read_bytes())
        data["ledger"][0]["membership"][0] += 1
        summary.write_bytes(encode(data))
        manifest = target / "evaluation-manifest.json"
        m = json.loads(manifest.read_bytes())
        m["hashes"][summary.name] = stage7.fingerprint_file(summary)
        manifest.write_bytes(encode(m))
        with self.assertRaisesRegex(ValueError, "membership"):
            stage7.run("validate", source=target)

    def test_overwrite_and_tampering(self):
        with self.assertRaises(FileExistsError):
            stage7.run("synthetic-test", self.first)
        with self.assertRaises(ValueError):
            stage7.run("replay", self.first / "nested", self.first)
        for i, name in enumerate(
            (
                "inputs/fixture.json",
                "inputs/lock.json",
                "architectural-validity.csv",
                "stage7-summary.json",
                "evaluation-manifest.json",
            )
        ):
            target = self.directory / f"corrupt{i}"
            shutil.copytree(self.first, target)
            (target / name).write_bytes(b"{}")
            with self.assertRaises((ValueError, KeyError)):
                stage7.run("validate", source=target)


class WindowsWorkflow(unittest.TestCase):
    def test_powershell_modes_when_installed(self):
        for executable in ("powershell", "pwsh"):
            if not shutil.which(executable):
                continue
            with self.subTest(host=executable), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp) / "case Ω with spaces"

                def invoke(mode, *args, ok=True, executable=executable):
                    r = subprocess.run(
                        [
                            executable,
                            "-NoProfile",
                            "-ExecutionPolicy",
                            "Bypass",
                            "-File",
                            stage7.ROOT / "scripts" / "Complete-Stage7.ps1",
                            "-Mode",
                            mode,
                            "-PythonExecutable",
                            sys.executable,
                            *args,
                        ],
                        cwd=tmp,
                        check=False,
                        capture_output=True,
                    )
                    self.assertEqual(ok, r.returncode == 0, (r.stdout, r.stderr))

                for mode in ("Preflight", "Readiness", "Plan", "SyntheticTest"):
                    invoke(mode, "-OutputDir", root / mode)
                first = root / "SyntheticTest"
                invoke("Validate", "-InputDir", first)
                invoke("Replay", "-InputDir", first, "-OutputDir", root / "Replay")
                self.assertEqual(hash_tree(first), hash_tree(root / "Replay"))
                invoke("SyntheticTest", "-OutputDir", first, ok=False)
                invoke("Validate", "-InputDir", root / "Plan", ok=False)
