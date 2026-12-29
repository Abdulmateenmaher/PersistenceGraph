"""In-memory tests only. No checkout, pilot files, labels or experiment inputs."""

import csv
import io
import unittest

from analysis.persistence_graph.review_packet import reviewer_index


class ReviewerIndexTests(unittest.TestCase):
    def test_order_quoting_and_unicode_survive_round_trip(self):
        paths = ["src/Z,eta.cs", "src/\u03b1.cs", r"src\A.cs"]
        encoded = reviewer_index(paths)
        self.assertEqual(encoded, reviewer_index(paths))
        rows = list(csv.reader(io.StringIO(encoded.decode("utf8"))))
        self.assertEqual(rows, [["review_order", "relative_path"], ["1", paths[0]],
                                ["2", paths[1]], ["3", "src/A.cs"]])

    def test_private_records_cannot_be_serialized(self):
        for field in ("prediction", "cell", "weight", "review_label", "exposure"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                reviewer_index([{"relative_path": "src/A.cs", field: "private"}])

    def test_duplicate_paths_after_separator_normalization_fail(self):
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            reviewer_index(["src/A.cs", r"src\A.cs"])

    def test_empty_or_unsafe_input_fails(self):
        for paths in ([], "a.cs", ["../a.cs"], ["src/../a.cs"], ["/a.cs"],
                      [r"C:\a.cs"], [r"\\server\a.cs"], ["a.txt"], ["@a.cs"], ["a\nb.cs"]):
            with self.subTest(paths=paths), self.assertRaises(ValueError):
                reviewer_index(paths)
