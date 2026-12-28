"""Unit tests for research protocol consistency validation and fingerprinting."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from analysis.persistence_graph.protocol import (
    compute_protocol_fingerprint,
    validate_protocol,
)

REPO_PROTOCOL_DIR = Path(__file__).resolve().parents[2] / "protocol"


class TestProtocolValidation(unittest.TestCase):
    def test_repo_protocol_is_valid_and_draft(self) -> None:
        report = validate_protocol(REPO_PROTOCOL_DIR)
        self.assertTrue(report["valid"], report["errors"])
        self.assertEqual(report["status"], "DRAFT — RESEARCHER REVIEW REQUIRED")
        self.assertIsNotNone(report["fingerprint"])
        self.assertEqual(len(report["fingerprint"]), 64)

    def test_fingerprint_is_deterministic(self) -> None:
        fp1 = compute_protocol_fingerprint(REPO_PROTOCOL_DIR)
        fp2 = compute_protocol_fingerprint(REPO_PROTOCOL_DIR)
        self.assertEqual(fp1, fp2)

    def test_commit_mismatch_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            copy_dir = Path(tmp) / "protocol"
            shutil.copytree(REPO_PROTOCOL_DIR, copy_dir)
            case_file = copy_dir / "case-manifest.json"
            data = json.loads(case_file.read_text(encoding="utf-8"))
            data["pilot"]["commit"] = "0000000000000000000000000000000000000000"
            case_file.write_text(json.dumps(data), encoding="utf-8")

            report = validate_protocol(copy_dir)
            self.assertFalse(report["valid"])
            self.assertTrue(any("commit mismatch" in e for e in report["errors"]))

    def test_missing_protocol_file_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report = validate_protocol(Path(tmp))
            self.assertFalse(report["valid"])
            self.assertTrue(report["errors"])


if __name__ == "__main__":
    unittest.main()
