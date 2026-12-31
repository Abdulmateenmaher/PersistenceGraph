"""Stage 8 end-to-end synthetic verification, replay, resume, export and refusal."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from analysis.persistence_graph.stage6_reporting import SYNTHETIC_BANNER, hash_tree
from analysis.persistence_graph.stage8_archive import validate_archive
from analysis.persistence_graph.stage8_cases import stage8_formal_gate
from analysis.persistence_graph.stage8_export import CHARTS, THESIS_TABLES, validate_export
from analysis.persistence_graph.stage8_orchestration import (
    MANIFEST,
    PROTOCOL,
    ROOT,
    identity,
    isolated,
    validate_package,
)

PROTOCOL_DIR = ROOT / "protocol"
from analysis.persistence_graph.stage8_readiness import build_readiness

PY = sys.executable


class TestStage8EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(tempfile.mkdtemp(prefix="pg8tests-"))
        cls.ident = identity(stage8_formal_gate(PROTOCOL_DIR))
        cls.full = cls.root / "full"
        cls.replay = cls.root / "replay"
        cls.partial = cls.root / "partial"
        cls.resumed = cls.root / "resumed"
        cls.report = cls.root / "report"
        cls.archive = cls.root / "archive"
        cls.cli("synthetic-test", "--output", str(cls.full))
        cls.cli("synthetic-test", "--output", str(cls.partial), "--max-attempts", "40")
        cls.cli("resume", "--input", str(cls.partial), "--output", str(cls.resumed))
        cls.cli("replay", "--input", str(cls.full), "--output", str(cls.replay))
        cls.cli("report", "--input", str(cls.full), "--output", str(cls.report),
                "--archive", str(cls.archive))
        cls.full_manifest, cls.full_state = validate_package(cls.full, cls.ident)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, ignore_errors=True)

    @classmethod
    def cli(cls, *args):
        return subprocess.run(
            [PY, "-m", "analysis.stage8", *args], cwd=ROOT,
            capture_output=True, text=True, check=True,
        )

    def test_full_synthetic_package_and_identity(self):
        self.assertEqual(self.full_state["status"], "COMPLETE")
        self.assertEqual(self.full_state["attempt_counts"]["success"], 140)
        self.assertEqual(len(hash_tree(self.full)), 148)
        summary = json.loads((self.full / "stage8-summary.json").read_bytes())
        self.assertEqual(summary["banner"], SYNTHETIC_BANNER)
        self.assertLessEqual(summary["identity_max_deviation"], 1e-12)
        self.assertEqual(summary["attempts"], 140)
        self.assertEqual(summary["status_counts"], {"success": 140})
        self.assertIs(summary["synthetic"], True)
        acc = summary["accuracy"]["T"]["sites"]["micro"]["Overall"]
        self.assertEqual((acc["tp"], acc["fp"], acc["fn"]), (5, 2, 3))
        self.assertEqual(len(summary["randomized"]), 240)  # 60 primary partitions x 4 metrics

    def test_validate_rejects_tampering(self):
        outcome = self.cli("validate", "--input", str(self.full))
        self.assertIn('"status": "VALID"', outcome.stdout)
        with tempfile.TemporaryDirectory() as tmp:
            clone = Path(tmp) / "clone"
            shutil.copytree(self.full, clone)
            target = clone / "stage8-summary.md"
            target.write_bytes(target.read_bytes() + b"tampered\n")
            with self.assertRaises(ValueError):
                validate_package(clone, self.ident)
            # Tampering is also caught via the CLI with a nonzero exit code.
            proc = subprocess.run([PY, "-m", "analysis.stage8", "validate",
                                   "--input", str(clone)], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 1)

    def test_replay_is_byte_identical(self):
        proc = self.cli("replay", "--input", str(self.full), "--output", str(self.root / "replay2"))
        result = json.loads(proc.stdout)
        self.assertEqual(result["status"], "IDENTICAL")
        self.assertEqual(result["manifest"], self.full_manifest)
        self.assertEqual(hash_tree(self.full), hash_tree(self.replay))

    def test_safe_interruption_and_resumption_are_byte_identical(self):
        partial_manifest, state = validate_package(self.partial, self.ident)
        self.assertEqual(state["status"], "INTERRUPTED")
        self.assertEqual(state["completed_count"], 40)
        self.assertEqual(state["remaining_count"], 100)
        before = hash_tree(self.partial)
        proc = self.cli("resume", "--input", str(self.partial), "--output", str(self.root / "resumed2"))
        result = json.loads(proc.stdout)
        self.assertEqual(result["resumed_from"], partial_manifest)
        self.assertEqual(result["executed"], 100)
        self.assertEqual(result["manifest"], self.full_manifest)
        self.assertEqual(hash_tree(self.partial), before)  # original evidence untouched
        self.assertEqual(hash_tree(self.resumed), hash_tree(self.full))

    def test_thesis_export_all_families_formats_and_banner(self):
        export_manifest = validate_export(self.report, self.ident)
        self.assertEqual(len(export_manifest), 64)
        for name in THESIS_TABLES:
            csv_path = self.report / (name + ".csv")
            self.assertTrue(csv_path.stat().st_size > 0)
            header = csv_path.read_text(encoding="utf-8").splitlines()[0]
            self.assertIn("synthetic", header)
            self.assertIn("banner", header)
        for chart in CHARTS:
            svg = (self.report / "charts" / chart).read_text(encoding="utf-8")
            self.assertIn("<svg", svg)
            self.assertIn(SYNTHETIC_BANNER, svg)
        control_chart = (self.report / "charts" / "size-control-differences.svg").read_text()
        self.assertIn('stroke="#2d3748" stroke-width="1.2"', control_chart)
        self.assertNotIn('height="0.0"', control_chart)
        results = json.loads((self.report / "thesis-results.json").read_bytes())
        self.assertIs(results["synthetic"], True)
        self.assertEqual(set(results["tables"]), set(THESIS_TABLES))
        self.assertEqual(results["package_manifest_sha256"], self.full_manifest)
        md = (self.report / "thesis-results.md").read_text(encoding="utf-8")
        self.assertIn(SYNTHETIC_BANNER, md)
        self.assertIn("No empirical Todo, Jellyfin or pilot results", md)
        for forbidden in ("p-value", "significance test"):
            self.assertNotIn("<" + forbidden, md)
        structural = results["tables"]["structural-dependencies"]
        self.assertEqual(structural[0]["class_a"], "Fixture|Ledger.A")
        self.assertEqual(structural[0]["class_b"], "Fixture|Ledger.B")
        self.assertEqual(structural[0]["call_site_count"], 2)
        self.assertEqual(structural[0]["normalized_s_weight"], 0.2)

    def test_archive_is_read_only_and_verified(self):
        before = hash_tree(self.full)
        result = validate_archive(self.archive, self.ident)
        self.assertEqual(len(result), 64)
        self.assertEqual(hash_tree(self.archive / "package"), before)
        manifest = json.loads((self.archive / "archive-manifest.json").read_bytes())
        self.assertEqual(manifest["source_manifest_sha256"], self.full_manifest)

    def test_readiness_and_plan_never_authorize_formal_work(self):
        report = build_readiness(PROTOCOL_DIR)
        self.assertTrue(report["engineering_ready"])
        self.assertFalse(report["formal_execution_authorized"])
        self.assertEqual(report["counts"].get("FAIL", 0), 0)
        self.assertEqual(report["counts"]["BLOCKED_BY_PROTOCOL"], 2)
        self.assertEqual(report["counts"]["DEFERRED"], 1)
        self.assertEqual(report["counts"]["PENDING_RESEARCHER"], 9)
        proc = self.cli("plan", "--output", str(self.root / "plan"))
        plan = json.loads(proc.stdout)
        self.assertEqual(plan["formal_dry_run_attempts"], 140)
        self.assertEqual(plan["synthetic_rehearsal_attempts"], 140)
        self.assertFalse(plan["formal_execution_allowed"])

    def test_formal_refusal_and_invalid_states(self):
        proc = subprocess.run([PY, "-m", "analysis.stage8", "formal"],
                              cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("Stage 8 formal execution blocked", proc.stderr)
        for mode, extra in (
            ("preflight", []),
            ("validate", ["--input", str(self.partial)]),
            ("replay", ["--input", str(self.partial)]),
            ("report", ["--input", str(self.partial)]),
        ):
            out = ["--output", str(self.root / ("probe-" + mode))] if mode in ("replay", "report") else []
            proc = subprocess.run([PY, "-m", "analysis.stage8", mode, *extra, *out],
                                  cwd=ROOT, capture_output=True, text=True)
            if mode in ("replay", "report"):
                self.assertEqual(proc.returncode, 1)  # both require a complete package
            else:
                self.assertEqual(proc.returncode, 0, proc.stderr)
        # Protected / repository destinations are refused.
        proc = subprocess.run(
            [PY, "-m", "analysis.stage8", "synthetic-test", "--output", str(ROOT / "artifacts" / "pg8")],
            cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("protected location", proc.stderr)
        # Existing output directories are never overwritten.
        proc = subprocess.run(
            [PY, "-m", "analysis.stage8", "synthetic-test", "--output", str(self.full)],
            cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("already exists", proc.stderr)
        with self.assertRaises(ValueError):
            isolated(self.root / "stage8" / "nested")
        # Missing required inputs are rejected.
        proc = subprocess.run([PY, "-m", "analysis.stage8", "validate"],
                              cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("--input is required", proc.stderr)


class TestStage8ExportCharts(unittest.TestCase):
    def test_signed_grouped_bars_render_negative_values_below_zero(self):
        from analysis.persistence_graph.stage8_export import grouped_bar_svg
        svg = grouped_bar_svg(
            "Signed difference", "Synthetic only", ["neg", "zero", "pos"],
            [("difference", "#6b46c1", [-0.5, 0.0, 0.5])], "Difference",
        ).decode("utf-8")
        import re
        self.assertIn("-0.5", svg)
        self.assertIn('stroke="#2d3748" stroke-width="1.2"', svg)  # zero baseline
        heights = [float(h) for h in re.findall(
            r'<rect x="[^"]+" y="[^"]+" width="[^"]+" height="([0-9.]+)" fill="#6b46c1"/>', svg)]
        self.assertEqual(len(heights), 4)   # 3 data bars + 1 legend swatch
        self.assertGreater(heights[0], 0)   # negative value drawn below zero
        self.assertEqual(heights[1], 0.0)   # exact zero bar
        self.assertGreater(heights[2], 0)   # positive value drawn above zero



if __name__ == "__main__":
    unittest.main()
