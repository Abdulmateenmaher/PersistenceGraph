"""Disposable synthetic reviewer packages. No pilot filesystem access."""
import csv
import json
import tempfile
import unittest
from pathlib import Path

from analysis.persistence_graph.reference_labels import lock_labels
from analysis.persistence_graph.review_lock import (seal, verify_lock, validate_package, prepare_selection,
                                                     prepare_handoff, lock_review, lock_resolution)
from analysis.persistence_graph.reviewer_package import (write_reviewer_package, ANNOTATION_COLUMNS,
                                                        TIMING_COLUMNS, scan_for_leakage)
from analysis.persistence_graph.stage6_cases import fingerprint_file

REV = "a" * 40


def csv_write(path, cols, rows):
    with path.open("w", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, fieldnames=cols)
        writer.writeheader()
        writer.writerows(rows)


class ReviewLockTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "src"
        self.source.mkdir()
        self.files = {}
        for i in range(5):
            name = f"PrivateKeyword{i}.cs"
            src = self.source / name
            src.write_text(f"class Example{i} {{}}\n")
            self.files[name] = dict(eligible=True, predicted_positive=i % 2 == 0,
                                    keyword_hit=i < 2, known_example=False, sha256=fingerprint_file(src))
        self.frame = dict(files=self.files, revision=REV, census=None, class_ids=["P|X", "P|Y"],
                          eligibility="PENDING_WORKFLOW_EVIDENCE")
        build = self.root/"build"
        build_hash = seal(build, REV, "build", {"build.json": b"{}"})
        predictions = self.root/"predictions"
        digest = seal(predictions, REV, "predictions", {
            "frame.json": json.dumps(self.frame).encode(),
            "metadata.json": json.dumps({"build_lock": build_hash, "protocol_fingerprint": "b"*64}).encode()})
        self.locks = {"predictions": (predictions, digest), "build": (build, build_hash)}
        packet = self.root/"packet"
        result = self.make(packet)
        self.locks["selection"] = result["lock"]
        self.mapping_path = packet/"private/mapping.json"
        self.mapping = json.loads(self.mapping_path.read_text())
        self.digest = result["mapping_sha256"]
        self.review = packet/"review"
        self.form = self.review/"review-form.csv"
        self.timing = self.review/"timing-form.csv"

    def make(self, out, median=20):
        return prepare_selection(self.locks["predictions"], REV, self.source, out,
                                 presentation_seed=37, median_minutes=median, budget_minutes=900)

    def rows(self, annotator="fixture"):
        with self.form.open(newline="") as f:
            rows = list(csv.DictReader(f))
        with self.timing.open(newline="") as f:
            timings = list(csv.DictReader(f))
        for i, (r, t) in enumerate(zip(rows, timings)):
            r.update(annotator=annotator, rationale="fixture", confidence="fixture", review_date="2000-01-01",
                     explicit_negative_file="false" if i == 0 else "true")
            t.update(start_time="2000-01-01T10:00:00", finish_time="2000-01-01T10:02:00", paused_minutes="1",
                     active_review_minutes="1", identified_operations="4" if i == 0 else "0",
                     negative_file_indicator=r["explicit_negative_file"])
        first = rows.pop(0)
        for i, (family, column) in enumerate([("Read", "read_evidence"), ("WriteB", "tracked_modification_evidence"),
                                              ("Unsupported", "unsupported_operation_evidence"),
                                              ("Unresolved", "unresolved_evidence")], 1):
            op = dict(first, operation_index=i, operation_family=family, class_or_record="Type", method="M",
                      context="Ctx", mapped_entity="Entity", source_line=1, source_span=f"1:{i}-1:{i+1}")
            op[column] = "fixture"
            if family == "Unsupported":
                op["unsupported_intent"] = "Write"
            if family == "WriteB":
                op.update(lookup_span="1:1-1:2", assignment_spans="1:2-1:3;1:3-1:4", local_instance="x",
                          guard_evidence="fixture", save_span="1:5-1:6", source_span="1:5-1:6")
            rows.insert(i-1, op)
        return rows, timings

    def test_blank_and_order_replay(self):
        self.assertEqual(self.mapping["second_review"], ["REV-005"])
        self.assertEqual(validate_package(self.review, self.mapping)["files"], 5)
        for p in self.review.rglob("*"):
            if p.is_file():
                self.assertNotIn("PrivateKeyword", p.read_text())
        self.assertEqual(self.make(self.root/"again")["mapping_sha256"], self.digest)
        self.assertEqual(self.make(self.root/"pending", None)["status"], "PENDING_CAP_INPUTS")
        self.assertNotEqual([m["relative_path"] for m in self.mapping["mapping"]], sorted(self.files))
        with self.assertRaises(ValueError):
            validate_package(self.review, self.mapping, completed=True)

    def test_tamper_disclosure_and_escape(self):
        (self.review/"files/C1").mkdir()
        self.assertTrue(scan_for_leakage(self.review))
        with self.assertRaises(ValueError):
            validate_package(self.review, self.mapping)
        for path in ("../secret.cs", "C:/outside.cs", "/a.cs", "x/../../b.cs"):
            with self.assertRaises(ValueError):
                write_reviewer_package([path], self.root/"other", source_root=self.source,
                                       analyst_mapping_path=self.root/"other.json")
        (self.source/next(iter(self.files))).write_text("changed")
        with self.assertRaises(ValueError):
            self.make(self.root/"stale")

    def test_second_reviewer_fifth_and_disputes(self):
        rows, times = self.rows()
        csv_write(self.form, ANNOTATION_COLUMNS, rows[-2:])
        csv_write(self.timing, TIMING_COLUMNS, times[-2:])
        result = validate_package(self.review, self.mapping, completed=True, disputed_ids=["REV-004"])
        self.assertEqual(result["scope"], ["REV-004", "REV-005"])
        with self.assertRaises(ValueError):
            validate_package(self.review, self.mapping, completed=True)

    def test_bad_forms(self):
        rows, times = self.rows()
        csv_write(self.timing, TIMING_COLUMNS, times)
        for broken in (rows[:-1], rows + rows[:1], [dict(rows[0], explicit_negative_file="true"), *rows[1:]],
                       [dict(rows[0], source_span="1:8-1:2"), *rows[1:]], [rows[0], dict(rows[1], save_span=""), *rows[2:]]):
            csv_write(self.form, ANNOTATION_COLUMNS, broken)
            with self.assertRaises(ValueError):
                validate_package(self.review, self.mapping, completed=True)
        csv_write(self.form, ANNOTATION_COLUMNS, rows)
        csv_write(self.timing, TIMING_COLUMNS, [dict(times[0], identified_operations=0), *times[1:]])
        with self.assertRaises(ValueError):
            validate_package(self.review, self.mapping, completed=True)

    def test_lock_and_handoff(self):
        for i in (1, 2):
            if i == 2:
                self.make(self.root/"second")
                self.review = self.root/"second/review"
                self.form, self.timing = self.review/"review-form.csv", self.review/"timing-form.csv"
            rows, times = self.rows(f"fixture{i}")
            csv_write(self.form, ANNOTATION_COLUMNS, rows)
            csv_write(self.timing, TIMING_COLUMNS, times)
            archive = self.root/f"locked{i}"
            lock = (archive, lock_review(self.review, self.mapping_path, self.digest, archive))
            self.locks["review" if i == 1 else "other"] = lock
            with self.assertRaises(FileExistsError):
                lock_review(self.review, self.mapping_path, self.digest, archive)
        second = self.locks.pop("other")
        self.locks["second_review"] = second
        digest = lock_resolution(self.root/"resolution", REV, self.locks["review"], second,
                        [dict(site="fixture", disagreement="fixture", judgement="fixture", reason="fixture")])
        self.locks["resolution"] = (self.root/"resolution", digest)
        label_file = self.root/"labels.json"
        example = dict(class_id="P|X", module="Fixture", status="assigned", revision=REV, reason="fixture")
        label_file.write_text(json.dumps([example]))
        dest = self.root/"modules"
        with self.assertRaises(ValueError):
            lock_labels(label_file, ["P|X"], REV, dest)
        label_file.write_text(json.dumps([dict(example, source="fixture.md"),
                                          dict(example, class_id="P|Y", status="shared")]))
        self.locks["modules"] = (dest, lock_labels(label_file, ["P|X", "P|Y"], REV, dest))
        self.assertEqual(json.loads((dest/"coverage.json").read_text())["coverage"], .5)
        prepare_handoff(self.root/"handoff.json", REV, self.locks, omissions=["fixture"])
        (dest/"coverage.json").write_text("{}")
        with self.assertRaises(ValueError):
            verify_lock(*self.locks["modules"], REV, "modules")
        with self.assertRaises(ValueError):
            prepare_handoff(self.root/"bad.json", REV, self.locks, omissions=[])
