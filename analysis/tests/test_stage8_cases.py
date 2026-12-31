"""Stage 8 formal-case configuration, provenance and gate regression tests."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from analysis.persistence_graph.stage6_cases import FormalExecutionBlocked
from analysis.persistence_graph.stage8_pipeline import FormalStageAdapter
from analysis.persistence_graph.stage8_cases import (
    AUTHORIZATION_SCHEMA,
    assert_stage8_authorized,
    build_compilation_manifest,
    load_case_config,
    load_stage8_authorization,
    stage8_formal_gate,
    validate_case_config,
    verify_source_commit,
)

REPO = Path(__file__).resolve().parents[2]
PROTOCOL = REPO / "protocol"
FINGERPRINT = "72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8"


class TestStage8Gate(unittest.TestCase):
    def test_default_gate_closed_with_explicit_reasons(self):
        gate = stage8_formal_gate(PROTOCOL)
        self.assertFalse(gate["formal_execution_allowed"])
        self.assertFalse(gate["stage6_gate_allowed"])
        self.assertEqual(gate["protocol_fingerprint"], FINGERPRINT)
        self.assertIn("DRAFT", gate["protocol_status"])
        self.assertFalse(gate["authorization_present"])
        self.assertEqual(gate["reviewed_adapters"], [])
        joined = " ".join(gate["blocking_reasons"])
        for phrase in ("Stage 5 human validation deferred", "D1-D7 pending",
                       "explicit Stage 8 formal authorization", "reviewed trusted"):
            self.assertIn(phrase, joined)

    def test_authorization_record_never_opens_formal_execution(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "authorization.json"
            path.write_text(json.dumps({
                "schema": AUTHORIZATION_SCHEMA,
                "authorized": True,
                "scope": "stage8-formal",
                "authorizer": "Researcher",
                "protocol_fingerprint": FINGERPRINT,
            }), encoding="utf-8")
            record, reasons = load_stage8_authorization(path, FINGERPRINT)
            self.assertIsNotNone(record)
            self.assertEqual(reasons, [])
            gate = stage8_formal_gate(PROTOCOL, path)
            self.assertTrue(gate["authorization_present"])
            self.assertFalse(gate["formal_execution_allowed"])
            self.assertIn("no separately reviewed trusted Stage 8 formal evidence/scoring adapter",
                          gate["blocking_reasons"])
            with self.assertRaises(FormalExecutionBlocked):
                assert_stage8_authorized(PROTOCOL, path)

    def test_invalid_authorization_records_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "auth.json"
            cases = [
                {"schema": "wrong"},
                {"schema": AUTHORIZATION_SCHEMA, "authorized": False,
                 "scope": "stage8-formal", "authorizer": "X", "protocol_fingerprint": FINGERPRINT},
                {"schema": AUTHORIZATION_SCHEMA, "authorized": True,
                 "scope": "other", "authorizer": "X", "protocol_fingerprint": FINGERPRINT},
                {"schema": AUTHORIZATION_SCHEMA, "authorized": True,
                 "scope": "stage8-formal", "authorizer": "X", "protocol_fingerprint": "0" * 64},
            ]
            for payload in cases:
                bad.write_text(json.dumps(payload), encoding="utf-8")
                _, reasons = load_stage8_authorization(bad, FINGERPRINT)
                self.assertTrue(reasons)
            _, missing = load_stage8_authorization(Path(tmp) / "absent.json", FINGERPRINT)
            self.assertTrue(missing)

    def test_formal_adapter_and_entry_point_refuse(self):
        from analysis.persistence_graph.stage8_orchestration import formal
        adapter = FormalStageAdapter(PROTOCOL)
        with self.assertRaises(FormalExecutionBlocked):
            adapter.run()
        with self.assertRaises(FormalExecutionBlocked):
            formal(PROTOCOL)

    def test_case_configuration_defaults_preserved(self):
        cases = load_case_config()
        self.assertEqual(set(cases), {"A", "B"})
        self.assertEqual(cases["A"]["expected_commit"],
                         "daf46a6d250f85cf27e0489229f05cd3ccdde891")
        self.assertEqual(cases["B"]["expected_commit"],
                         "17c3d43ebed013d8f4463dcc45dd5fa616d9f9ab")
        with self.assertRaises(ValueError):
            validate_case_config({"code": "C", "name": "X"})


class TestStage8Provenance(unittest.TestCase):
    def _git_repo(self, root: Path) -> str:
        def git(*args):
            return subprocess.run(["git", *args], cwd=root, check=True,
                                  capture_output=True, text=True)
        git("init", "-q")
        git("config", "user.email", "test@example.org")
        git("config", "user.name", "Stage 8 Test")
        (root / "Demo.csproj").write_text("<Project/>\n", encoding="utf-8")
        git("add", ".")
        git("commit", "-q", "-m", "fixture")
        return git("rev-parse", "HEAD").stdout.strip()

    def test_commit_verification_and_compilation_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "checkout"
            root.mkdir()
            commit = self._git_repo(root)
            case = {"code": "A", "name": "FictionalCase", "repository": None,
                    "expected_commit": commit, "build_project": "Demo.csproj",
                    "build_properties": {}}
            self.assertEqual(verify_source_commit(root, commit)["status"], "MATCH")
            self.assertEqual(verify_source_commit(root, "f" * 40)["status"], "MISMATCH")
            self.assertEqual(verify_source_commit(root / "missing", commit)["status"], "UNAVAILABLE")
            log = Path(tmp) / "build.log"
            log.write_text("Build succeeded.\n", encoding="utf-8")
            manifest = build_compilation_manifest(case, root, log)
            self.assertEqual(manifest.status, "RECORDED_CLEAN")
            self.assertEqual(manifest.build_log_error_lines, 0)
            self.assertEqual(manifest.discovered_projects, ["Demo.csproj"])
            log.write_text("error CS0001: broken\n", encoding="utf-8")
            self.assertEqual(build_compilation_manifest(case, root, log).status, "RECORDED_WITH_ERRORS")
            (root / "Demo.csproj").write_text("<Project/>\n<!-- dirty -->\n", encoding="utf-8")
            dirty = build_compilation_manifest(case, root, log)
            self.assertEqual(dirty.commit_status, "UNAVAILABLE")
            self.assertEqual(dirty.status, "UNAVAILABLE")


if __name__ == "__main__":
    unittest.main()
