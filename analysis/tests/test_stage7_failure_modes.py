"""Stage 7 failure and recovery behaviour not covered by the main suites.

Complements test_stage7_integration (content tampering, overwrite refusal,
protected destinations) and test_stage7_accuracy (manifest mutation,
nonresponse): invalid-JSON and missing-file evidence packages, stale
fixed-partition hashes, empty sampling frames, out-of-draw observations and
the unapproved-policy gate. All fixtures are synthetic and isolated.
"""

import shutil
import tempfile
import unittest
from pathlib import Path

from analysis import stage7
from analysis.persistence_graph.accuracy import match
from analysis.persistence_graph.formal_sampling import FrameRecord, draw_jellyfin_sample
from analysis.persistence_graph.rescoring import Partition, rescore
from analysis.persistence_graph.sampling_estimates import estimate


class EvidencePackageFailures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.directory = Path(folder.name)
        cls.base = cls.directory / "synthetic base"
        stage7.run("synthetic-test", cls.base)

    def copy_package(self, name):
        target = self.directory / name
        shutil.copytree(self.base, target)
        return target

    def test_invalid_json_manifest_rejected(self):
        package = self.copy_package("bad json")
        (package / stage7.MANIFEST).write_bytes(b"{ not json")
        with self.assertRaises(ValueError):
            stage7.run("validate", source=package)

    def test_missing_payload_file_rejected(self):
        package = self.copy_package("missing payload")
        (package / "writer-recovery.csv").unlink()
        with self.assertRaises(ValueError):
            stage7.run("validate", source=package)

    def test_missing_lock_file_rejected(self):
        package = self.copy_package("missing lock")
        (package / "inputs" / "lock.json").unlink()
        with self.assertRaises(ValueError):
            stage7.run("validate", source=package)

    def test_missing_input_directory_rejected(self):
        with self.assertRaises(OSError):
            stage7.run("validate", source=self.directory / "never built")


class MetricGuardFailures(unittest.TestCase):
    def test_rescore_rejects_stale_membership_hash(self):
        partition = Partition("Synthetic", "rev0", "G0", "S", 1, 1, ("A", "B", "C", "D"), (0, 0, 1, 1))
        with self.assertRaisesRegex(ValueError, "stale membership"):
            rescore(partition, {"E1": ["A", "B"]}, {"E1": ["A", "C"]},
                    source="T", target="reviewed", expected_hash="0" * 64)

    def test_empty_frame_estimate_is_unavailable_not_zero(self):
        manifest = draw_jellyfin_sample([], cap_per_cell=15).to_manifest()
        result = estimate(manifest, {})
        self.assertEqual("unavailable", result["status"])
        self.assertEqual("empty_frame", result["reason"])
        self.assertIsNone(result["estimated"])

    def test_known_examples_do_not_create_a_population(self):
        frame = [FrameRecord("known.cs", True, True, known_example=True)]
        manifest = draw_jellyfin_sample(frame, cap_per_cell=15).to_manifest()
        result = estimate(manifest, {})
        self.assertEqual("empty_frame", result["reason"])
        self.assertEqual(["known.cs"], result["excluded"])

    def test_observation_outside_draw_rejected(self):
        frame = [FrameRecord(f"f{i}.cs", i % 2 == 0, i % 3 == 0) for i in range(40)]
        manifest = draw_jellyfin_sample(frame, cap_per_cell=5).to_manifest()
        with self.assertRaisesRegex(ValueError, "outside independent sample"):
            estimate(manifest, {"outside.cs": {"tp": 1, "fp": 0, "fn": 0}})

    def test_match_rejects_unapproved_policy_and_rule(self):
        with self.assertRaisesRegex(ValueError, "D7 pending"):
            match([], [], [], [], rule="T", policy="tolerant-v0")
        with self.assertRaisesRegex(ValueError, "D7 pending"):
            match([], [], [], [], rule="X", policy="synthetic-full-span-v1")


if __name__ == "__main__":
    unittest.main()
