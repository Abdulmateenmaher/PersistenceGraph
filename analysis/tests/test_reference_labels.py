"""Independent architectural reference-label tests (hand-derived pairs).

Classes A B C D E. Labels: A=M1, B=M1, D=M2; C conflicts M1/M2 (ambiguous);
E marked ambiguous; Z unknown. Coverage = 3/5 = 0.6.
Membership A0 B1 C1 D0 E0: same-module labelled pairs: (A,B) apart -> 1/1.
Different-module pairs: (A,D) together, (B,D) apart -> mixing 1/2.
"""

import csv
import json
import tempfile
import unittest
from pathlib import Path

from analysis.persistence_graph.reference_labels import (
    LabelRecord, load_labels, separation_mixing, validate_labels)

CLASSES = ["A", "B", "C", "D", "E"]
RECORDS = [
    LabelRecord("A", "M1"), LabelRecord("B", "M1"), LabelRecord("B", "M1"),
    LabelRecord("C", "M1"), LabelRecord("C", "M2"),
    LabelRecord("D", "M2"), LabelRecord("E", "ambiguous"),
    LabelRecord("Z", "M1"),
]


class TestValidation(unittest.TestCase):
    def test_coverage_conflicts_unknown(self):
        v = validate_labels(CLASSES, RECORDS)
        self.assertEqual(v.labelled, {"A": "M1", "B": "M1", "D": "M2"})
        self.assertAlmostEqual(v.coverage, 0.6)
        self.assertEqual(v.ambiguous, ["C", "E"])
        self.assertEqual(v.unassigned, [])
        self.assertEqual(v.unknown, ["Z"])
        self.assertEqual(v.duplicates, ["B"])  # exact duplicate row reported
        self.assertEqual(len(v.conflicts), 1)
        self.assertEqual(v.conflicts[0]["class_id"], "C")

    def test_empty_class_list_coverage_undefined(self):
        v = validate_labels([], [LabelRecord("A", "M1")])
        self.assertIsNone(v.coverage)
        self.assertEqual(v.unknown, ["A"])


class TestSeparationMixing(unittest.TestCase):
    def test_hand_derived_rates(self):
        v = validate_labels(CLASSES, RECORDS)
        result = separation_mixing(CLASSES, v.labelled, [0, 1, 1, 0, 0])
        self.assertEqual(result["same_module_pairs"], 1)
        self.assertEqual(result["same_module_apart"], 1)
        self.assertEqual(result["separation_rate"], 1.0)
        self.assertEqual(result["different_module_pairs"], 2)
        self.assertEqual(result["different_module_together"], 1)
        self.assertEqual(result["mixing_rate"], 0.5)

    def test_missing_pair_categories_are_unavailable(self):
        only_same = separation_mixing(["A", "B", "C"], {"A": "M", "B": "M"}, [0, 0, 1])
        self.assertEqual(only_same["separation_rate"], 0.0)
        self.assertIsNone(only_same["mixing_rate"])  # no different-module pairs
        single = separation_mixing(["A", "B"], {"A": "M"}, [0, 1])
        self.assertIsNone(single["separation_rate"])
        self.assertIsNone(single["mixing_rate"])

    def test_unknown_labelled_class_rejected(self):
        with self.assertRaises(ValueError):
            separation_mixing(["A"], {"Z": "M"}, [0])


class TestLoading(unittest.TestCase):
    def test_csv_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "labels.csv"
            with path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["class_id", "module", "source", "reason"])
                writer.writerow(["A", "M1", "README", "orders module"])
                writer.writerow(["B", "", "", "undocumented"])
            records = load_labels(path)
            self.assertEqual(records[0], LabelRecord("A", "M1", "README", "orders module"))
            self.assertIsNone(records[1].module)
            v = validate_labels(["A", "B"], records)
            self.assertEqual(v.labelled, {"A": "M1"})
            self.assertEqual(v.unassigned, [])

    def test_json_object_form(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "labels.json"
            path.write_text(json.dumps({"A": "M1", "B": None}), encoding="utf-8")
            records = load_labels(path)
            self.assertEqual(records, [LabelRecord("A", "M1"), LabelRecord("B", None)])


if __name__ == "__main__":
    unittest.main()
