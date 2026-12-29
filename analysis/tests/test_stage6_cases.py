"""Stage 6 formal-case infrastructure tests (hand-derived expectations)."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from analysis.persistence_graph import protocol as protocol_module
from analysis.persistence_graph.stage6_cases import (
    FormalExecutionBlocked, assert_formal_execution_allowed, build_compilation_manifest,
    ensure_empty_output_dir, file_eligibility, formal_execution_gate, get_case,
    case_hash, load_case_config, verify_source_commit,
)

REPO = Path(__file__).resolve().parents[2]
PROTOCOL_DIR = REPO / "protocol"
PINNED_FINGERPRINT = "72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8"


class TestCaseConfig(unittest.TestCase):
    def test_defaults_match_proposal_table_c4(self):
        cases = load_case_config()
        self.assertEqual(cases["A"]["name"], "Todo")
        self.assertEqual(cases["A"]["expected_commit"],
                         "daf46a6d250f85cf27e0489229f05cd3ccdde891")
        self.assertEqual(cases["B"]["name"], "Jellyfin")
        self.assertEqual(cases["B"]["expected_commit"],
                         "17c3d43ebed013d8f4463dcc45dd5fa616d9f9ab")
        self.assertEqual(cases["A"]["build_project"], "src/Web/Web.csproj")
        self.assertEqual(cases["B"]["build_project"], "Jellyfin.Server/Jellyfin.Server.csproj")
        self.assertEqual(cases["A"]["build_properties"]["OpenApiGenerateDocuments"], "false")
        self.assertIsNone(cases["A"]["repository"])  # never guessed

    def test_case_hash(self):
        self.assertEqual(case_hash("A"), 1)
        self.assertEqual(case_hash("B"), 2)
        with self.assertRaises(ValueError):
            case_hash("C")

    def test_get_case_unknown_rejected(self):
        with self.assertRaises(ValueError):
            get_case(load_case_config(), "Z")

    def test_override_file_replaces_case_and_validates(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cases.json"
            good = {"cases": {"A": {"code": "A", "name": "Todo", "repository": "https://example.invalid/repo",
                                    "expected_commit": "a" * 40, "build_project": "src/Web/Web.csproj",
                                    "build_properties": {}}}}
            path.write_text(json.dumps(good), encoding="utf-8")
            cases = load_case_config(path)
            self.assertEqual(cases["A"]["repository"], "https://example.invalid/repo")
            self.assertEqual(cases["B"]["name"], "Jellyfin")  # untouched default

            bad = json.loads(json.dumps(good))
            bad["cases"]["A"]["expected_commit"] = "xyz"
            path.write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_case_config(path)

            bad2 = json.loads(json.dumps(good))
            bad2["cases"]["A"]["build_project"] = "../outside.csproj"
            path.write_text(json.dumps(bad2), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_case_config(path)


class TestSourceVerification(unittest.TestCase):
    def test_missing_and_non_git_are_unavailable_not_pass(self):
        missing = verify_source_commit(Path("/nonexistent/checkout"), "a" * 40)
        self.assertEqual(missing["status"], "UNAVAILABLE")
        self.assertIsNone(missing["observed_commit"])
        with tempfile.TemporaryDirectory() as tmp:
            plain = verify_source_commit(Path(tmp), "a" * 40)
            self.assertEqual(plain["status"], "UNAVAILABLE")

    def test_match_and_mismatch_with_real_git_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
                   "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
            subprocess.run(["git", "init", "-q"], cwd=root, env={**__import__("os").environ, **env}, check=True)
            (root / "f.txt").write_text("x", encoding="utf-8")
            subprocess.run(["git", "add", "f.txt"], cwd=root, env={**__import__("os").environ, **env}, check=True)
            subprocess.run(["git", "commit", "-qm", "one"], cwd=root, env={**__import__("os").environ, **env}, check=True)
            head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root,
                                  capture_output=True, text=True, check=True).stdout.strip()
            match = verify_source_commit(root, head)
            self.assertEqual((match["status"], match["observed_commit"]), ("MATCH", head))
            mismatch = verify_source_commit(root, "b" * 40)
            self.assertEqual(mismatch["status"], "MISMATCH")
            self.assertEqual(mismatch["observed_commit"], head)


class TestEligibility(unittest.TestCase):
    def test_file_rules(self):
        self.assertTrue(file_eligibility("src/App/Handler.cs")[0])
        self.assertFalse(file_eligibility("src/App/Handler.g.cs")[0])
        self.assertFalse(file_eligibility("src/App/Migrations/20240101_Init.cs")[0])
        self.assertFalse(file_eligibility("tests/App.Tests/HandlerTests.cs")[0])
        self.assertFalse(file_eligibility("src/App/obj/Generated.cs")[0])
        self.assertFalse(file_eligibility("../outside.cs")[0])
        self.assertFalse(file_eligibility("src/App/notes.txt")[0])


class TestCompilationManifestAndDirs(unittest.TestCase):
    def test_missing_checkout_is_unavailable_with_notes(self):
        case = get_case(load_case_config(), "A")
        manifest = build_compilation_manifest(case, Path("/nonexistent/checkout"))
        self.assertEqual(manifest.status, "UNAVAILABLE")
        self.assertEqual(manifest.commit_status, "UNAVAILABLE")
        self.assertFalse(manifest.build_project_exists)
        self.assertTrue(manifest.notes)

    def test_ensure_empty_output_dir_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            ensure_empty_output_dir(out)
            (out / "keep.txt").write_text("x", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                ensure_empty_output_dir(out)
            ensure_empty_output_dir(out, overwrite=True)  # explicit only


class TestFormalGate(unittest.TestCase):
    def test_gate_blocked_while_draft_with_fingerprint_unchanged(self):
        gate = formal_execution_gate(PROTOCOL_DIR)
        self.assertFalse(gate["formal_execution_allowed"])
        self.assertEqual(gate["protocol_fingerprint"], PINNED_FINGERPRINT)
        self.assertEqual(gate["protocol_fingerprint"],
                         protocol_module.compute_protocol_fingerprint(PROTOCOL_DIR))
        self.assertTrue(any("DRAFT" in r or "not frozen" in r for r in gate["blocking_reasons"]))
        self.assertTrue(any("approved" in r for r in gate["blocking_reasons"]))

    def test_assert_raises_blocked(self):
        with self.assertRaises(FormalExecutionBlocked):
            assert_formal_execution_allowed(PROTOCOL_DIR)


if __name__ == "__main__":
    unittest.main()
