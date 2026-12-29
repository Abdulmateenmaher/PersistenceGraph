"""Runtime checks using isolated packages, Windows PowerShell and the active interpreter."""

import csv
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from analysis.persistence_graph.pilot_review import PilotFileRecord, write_pilot_review_package
from analysis.tests.test_stage5_readiness import _build_completed_review, _build_full_run, PINNED_COMMIT

ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(os.name == "nt" and shutil.which("powershell.exe"), "requires Windows PowerShell")
class WindowsReview(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="pilot review ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.run_dir = self.root / "sample"
        self.review = self.run_dir / "manual-review"
        self.scripts = ROOT / "scripts"
        self.timing = self.review / "pilot-timing-form.csv"
        self.state = self.review / "pilot-timer-state.json"

    def ps(self, script, *args, answers="", ok=True):
        cmd = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
               str(self.scripts / (script + ".ps1")), "-PythonExecutable", sys.executable, *map(str, args)]
        result = subprocess.run(cmd, cwd=ROOT, input=answers, text=True, errors="replace",
                                capture_output=True, timeout=60,
                                env={**{k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"},
                                     "PATH": str(self.root) + os.pathsep + os.environ["PATH"]})
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def timer(self, action, *args, **kwargs):
        return self.ps("Start-PilotReviewTimer", "-Action", action, "-ManualReviewDir", self.review,
                       *args, **kwargs)

    def package(self):
        write_pilot_review_package([PilotFileRecord("src/Space A.cs", has_context_reference=True),
                                    PilotFileRecord("src/Other.cs")], self.review, source_commit=PINNED_COMMIT)
        with self.timing.open(encoding="utf8", newline="") as handle:
            return list(csv.DictReader(handle))

    def test_timer_actions_guards_reset_and_unicode(self):
        a, b = self.package()

        def start(row, **kw):
            return self.timer("Start", "-RunId", "sample", "-FileId", row["file_id"],
                              "-RelativePath", row["relative_path"], "-Group", row["group"], **kw)
        start(a)
        start(b, ok=False)
        self.timer("Pause")
        self.timer("Resume")
        self.timer("Finish", "-FileId", b["file_id"], ok=False)
        self.timer("Finish", "-FileId", a["file_id"], "-IdentifiedOperations", "-1", ok=False)
        self.assertEqual(json.loads(self.timer("Status"))["state"]["status"], "running")
        self.timer("Finish", "-FileId", a["file_id"], "-IdentifiedOperations", "0",
                   "-NegativeFileIndicator", "True", "-ReviewerNotes", 'caf\u00e9, "two words"')
        saved = self.timing.read_bytes()
        self.assertIn('caf\u00e9, ""two words""'.encode(), saved)
        self.assertIn(b",0,true,", saved)
        self.timer("Reset")
        start(a)
        self.timer("Finish", "-FileId", a["file_id"], ok=False)
        self.assertEqual(saved, self.timing.read_bytes())
        self.timer("reset")
        start(b)
        self.assertEqual(json.loads(self.timer("sTaTus"))["state"]["file_id"], b["file_id"])
        self.assertEqual(len(list(self.review.glob("pilot-timer-state.json.bak-*"))), 2)

    def test_validation_workload_and_reconciliation(self):
        _build_completed_review(self.review)
        self.ps("verify-protocol")
        self.ps("verify-manual-review", "-ManualReviewDir", self.review, "-Mode", "completed")
        self.ps("Validate-PilotReviewCsvs", "-ManualReviewDir", self.review, "-Mode", "structureonly")
        out = self.root / "work load.json"
        self.ps("calculate-pilot-workload", "-TimingCsv", self.timing, "-OutputJson", out, "-Cells", 3)
        data = json.loads(out.read_text())
        self.assertEqual([data[key + "_active_minutes"] for key in ("total", "minimum", "maximum", "mean")],
                         [11, 1, 10, 5.5])
        self.assertEqual((data["median_minutes"], data["cap_per_cell"]), (5.5, 15))
        self.ps("calculate-pilot-workload", "-TimingCsv", self.timing, "-Cells", -1, ok=False)
        ops = self.root / "operations.jsonl"
        ops.write_text('{"File":"src/ContextA.cs","OperationId":"x","Category":"Read","Line":10}')
        rec = ("reconcile-pilot-review", "-ArtifactsRoot", self.root, "-RunId", "sample", "-ExtractionDir", self.root)
        original = self.timing.read_bytes()
        self.assertIn("approval", self.ps(*rec, ok=False))
        self.ps(*rec, "-ApproveMatchingRules")
        report = self.run_dir / "reconciliation/reconciliation-report.json"
        saved = report.read_bytes()
        self.assertEqual(json.loads(saved)["metrics"]["true_positives"], 1)
        self.ps(*rec, "-ApproveMatchingRules", ok=False)
        self.assertEqual(report.read_bytes(), saved)
        self.assertEqual(self.timing.read_bytes(), original)

    def test_guided_skip_interrupt_resume_multiple_rows_and_negative(self):
        _build_full_run(self.run_dir)
        a, b = self.package()
        source = self.root / "source tree"
        (source / "src").mkdir(parents=True)
        for row in (a, b):
            (source / row["relative_path"]).write_text("class Demo {}")
        for name in ("classes.jsonl", "calls.jsonl", "unresolved.jsonl", "contexts.jsonl", "entities.jsonl",
                     "operations.jsonl", "writers-E.csv", "writers-T.csv"):
            (self.run_dir / "extraction" / name).touch()
        (self.run_dir / "graphs/graph-manifest.json").write_text("{}")
        def git(*args):
            return subprocess.check_output(["git", "-C", str(source), *args], text=True).strip()
        git("init", "-q")
        git("add", ".")
        git("-c", "user.name=Fixture", "-c", "user.email=test@example.org", "commit", "-qm", "fixture")
        # Only the disposable script copy uses the synthetic commit. Stub VS Code, never open user files.
        self.scripts = self.root / "scripts"
        shutil.copytree(ROOT / "scripts", self.scripts)
        shutil.copytree(ROOT / "protocol", self.root / "protocol")
        entry = self.scripts / "Complete-Stage5.ps1"
        entry.write_text(entry.read_text().replace(PINNED_COMMIT, git("rev-parse", "HEAD")))
        (self.root / "code.cmd").write_text("@exit /b 0\n")
        base = ("Complete-Stage5", "-RunId", "sample", "-SourceRoot", source, "-ArtifactsRoot", self.root)
        self.ps(*base, "-Mode", "Preflight")
        self.ps(*base, "-Mode", "Validate", ok=False)
        self.ps("reconcile-pilot-review", "-RunId", "sample", "-ArtifactsRoot", self.root,
                "-ExtractionDir", self.root, "-ApproveMatchingRules", ok=False)
        guided = (*base, "-Mode", "Guided")
        self.assertIn("Skipping", self.ps(*guided, answers="n\nn\n"))
        self.assertFalse(self.state.exists())
        self.ps(*guided, answers="y\npause\nresume\nstop\n")
        self.assertEqual(json.loads(self.state.read_text())["status"], "paused")
        form = self.review / "pilot-review-form.csv"
        with form.open(encoding="utf8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        with form.open("w", encoding="utf8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            for line in (5, 9):
                writer.writerow(dict(rows[0], source_line=line, operation_family="Read", read_evidence="fixture"))
            writer.writerow(dict(rows[1], explicit_negative_file="true"))
        self.ps(*guided, answers="y\ndone\ny\n2\ny\ndone\ny\n0\n")
        self.ps(*base, "-Mode", "Validate")
        self.ps(*base, "-Mode", "Workload")
        with self.timing.open(encoding="utf8", newline="") as handle:
            self.assertEqual([r["identified_operations"] for r in csv.DictReader(handle)], ["2", "0"])
        self.assertEqual(len(list(self.review.glob(".backups/*/pilot-review-form.csv"))), 3)
        self.assertFalse(list(self.review.glob(".backups/*/.backups")))
        for suffix in (".md", ".json"):
            self.assertTrue((self.run_dir / "stage5-output" / ("stage5-readiness" + suffix)).is_file())
        (source / "dirty.txt").touch()
        self.ps(*base, "-Mode", "Preflight", ok=False)
