"""Independent synthetic accounting checks, including fixtures A, B, C and E."""

import copy
import itertools
import math
import random
import unittest
from dataclasses import replace

from analysis.persistence_graph.accuracy import POLICY, Site, agreement, match, scores
from analysis.persistence_graph.formal_sampling import (
    CensusRecord,
    FrameRecord,
    build_todo_census,
    draw_jellyfin_sample,
)
from analysis.persistence_graph.sampling_estimates import census, estimate
from analysis.persistence_graph.writer_recovery import recovery, rule_difference


def site(i, family="Read", owner="X", ctx="C", mapped="M", file="f", **kwargs):
    return Site(str(i), file, f"{i}:1-{i}:4", owner, ctx, mapped, family, **kwargs)


def compare(a, b, files=("f",), negatives=(), rule="T"):
    return match(a, b, files, negatives, rule=rule, policy=POLICY, investigate=True)


def episode(name="x", file="f", lookup="1:1-1:4", changes=("3:1-3:4", "4:1-4:2")):
    return Site(name, file, "7:1-7:5", "X", "C", "M", "WriteB", method="Edit",
                changes=changes, save_span="7:1-7:5", local=name, lookup_span=lookup)


class Accuracy(unittest.TestCase):
    def test_shared_save_is_one_to_one_despite_order_and_sequence_ids(self):
        x, y = episode(), episode("y", lookup="2:1-2:4", changes=("5:1-5:4",))
        a, b = replace(x, id="p2"), replace(y, id="p1")
        result = compare([x, y], [b, a])
        self.assertEqual({"p1": ["y"], "p2": ["x"]},
                         {r["id"]: r["candidates"] for r in result["audit"]})
        self.assertEqual(2, len({r["episode_id"] for r in result["audit"]}))
        self.assertEqual(x.episode_id, a.episode_id)
        self.assertEqual(scores(1, 0, 1), compare([x, y], [a])["micro"]["WriteB"])
        self.assertEqual(scores(0, 1, 1), compare([x], [b])["micro"]["WriteB"])
        self.assertEqual(scores(0, 0, 0), compare([x, y], [a, b], rule="E")["micro"]["Overall"])
        self.assertNotEqual(x.episode_id, replace(x, lookup_span="2:1-2:4").episode_id)

    def test_shared_save_incomplete_or_competing_evidence_blocks_scoring(self):
        x = episode()
        for change in (dict(local=""), dict(save_span="9:1-9:3"), dict(changes=()),
                       dict(changes=("8:2-8:3",)), dict(lookup_span="")):
            with self.assertRaises(ValueError):
                replace(x, **change)
        duplicate = replace(x, id="duplicate")
        for refs, preds in (([x, duplicate], [x]), ([x], [duplicate, x]),
                            ([x], [replace(x, changes=("6:1-6:2",))])):
            with self.assertRaisesRegex(ValueError, "adjudication"):
                compare(refs, preds)

    def test_fixture_a(self):
        refs = [replace(site(i), id=f"R{i}") for i in range(1, 6)]
        result = compare(refs, refs[:3] + [replace(site(6), id="P4")])
        s = result["micro"]["Overall"]
        self.assertEqual((3, 1, 2), (s["tp"], s["fp"], s["fn"]))
        for k, v in zip(("precision", "recall", "f1"), (0.75, 0.6, 2 / 3)):
            self.assertEqual(v, s[k]["value"])
        self.assertEqual(
            ["R4", "R5"], next(r for r in result["audit"] if r["result"] == "fp")["investigation_only"]
        )

    def test_policy_and_invalid_inputs(self):
        for bad in ("", "tolerant", "approved"):
            with self.assertRaises(ValueError):
                match([], [], [], [], rule="T", policy=bad)
        for args in (([site(1)] * 2, []), ([], [site(1, file="g")]), ([site(1)], [], ["f"], ["f"])):
            with self.assertRaises(ValueError):
                compare(*args)
        with self.assertRaises(ValueError):
            replace(site(1), span="1")
        with self.assertRaises(ValueError):
            scores(math.nan, 0, 1)

    def test_duplicates_excluded_both_directions(self):
        a = site(1)
        for refs, preds in (([a], [a, replace(a, id="p")]), ([a, replace(a, id="r")], [a])):
            r = compare(refs, preds)
            self.assertEqual({"ambiguous": 3}, r["counts_by_reason"])
            self.assertIsNone(r["micro"]["Overall"]["f1"]["value"])

    def test_terminals_bindings_full_spans(self):
        a = replace(site(1), span="1:1-2:2")
        rows = [
            a,
            replace(a, id="b", context="D"),
            replace(a, id="c", mapped_type="N"),
            replace(a, id="d", span="1:6-2:9"),
        ]
        self.assertEqual(4, compare(rows, rows)["micro"]["Read"]["tp"])
        for field in ("owner", "context", "mapped_type", "span"):
            pred = replace(a, **{field: "1:2-2:2" if field == "span" else "other"})
            self.assertEqual(scores(0, 1, 1), compare([a], [pred])["micro"]["Overall"])

    def test_category_mismatch(self):
        s = compare([site(1)], [site(1, "WriteA")])
        self.assertEqual(2, s["counts_by_reason"]["wrong_family"])
        self.assertEqual(1, s["micro"]["Read"]["fn"])
        self.assertEqual(1, s["micro"]["Writes"]["fp"])
        self.assertEqual(0, s["micro"]["Overall"]["f1"]["value"])

    def test_empty_and_negative(self):
        for a, b, negative, expected in (
            ([], [], ["f"], (None, None, None)),
            ([site(1)], [], [], (None, 0, 0)),
            ([], [site(2)], ["f"], (0, None, 0)),
        ):
            r = compare(a, b, negatives=negative)["micro"]["Overall"]
            self.assertEqual(expected, tuple(r[k]["value"] for k in ("precision", "recall", "f1")))
        self.assertEqual("missing_review", compare([], [site(1)])["files"]["f"]["status"])
        self.assertEqual({"negative_agreement": 1}, compare([], [], negatives=["f"])["file_decisions"])

    def test_uncertain_save_preserves_read(self):
        unknown = replace(site(1), id="u", context="", family="Unresolved", span="7:1-7:5")
        s = compare([site(1), unknown], [site(1), episode()])
        self.assertEqual(scores(1, 0, 0), s["micro"]["Overall"])
        self.assertEqual(2, s["counts_by_reason"]["indeterminate"])
        self.assertEqual("indeterminate", compare([], [unknown], negatives=["f"])["files"]["f"]["status"])

    def test_episode_and_rule_difference(self):
        b = episode()
        rows = [site(1), b]
        e, t = [compare(rows, rows, rule=rule) for rule in "ET"]
        self.assertEqual(1, t["micro"]["Writes"]["tp"])
        self.assertEqual(0, e["micro"]["Writes"]["tp"])
        self.assertEqual(e["micro"]["Read"], t["micro"]["Read"])
        delta = rule_difference(*(recovery(x, {"C|M": ["f"]}) for x in (e, t)))
        self.assertEqual(["X"], delta["changes"][0]["added_predictions"])

    def test_agreement(self):
        first = [("x", "Read"), ("y", "Read"), ("z", "Read"), ("w", "Read")]
        other = [("x", "WriteA"), ("y", "Read"), ("w", "Read"), ("w", "Read")]
        a = agreement("xyzw", first, other, [("x", "WriteA")])
        self.assertEqual({"agree": 1, "disagree": 1, "missing": 1, "duplicate": 1}, a["counts"])
        self.assertEqual(0.5, a["diagnostic"]["value"])
        self.assertEqual(("x", "Read"), first[0])
        self.assertIsNone(agreement("xyzw", first, [])["diagnostic"]["value"])
        with self.assertRaises(ValueError):
            agreement("x", first, other)


class Writers(unittest.TestCase):
    @staticmethod
    def measure(ref, pred):
        rows = [
            [site(i, "WriteA", owner) for i, owner in enumerate(sorted(writers), 1)]
            for writers in (ref, pred)
        ]
        return recovery(compare(*rows, negatives=[] if ref else ["f"]), {"C|M": ["f"]})

    def test_fixture_b(self):
        r = self.measure("ABC", "ABD")
        self.assertEqual(scores(2, 1, 1), r["writers"])
        self.assertEqual(scores(1, 2, 2), r["pairs"])
        self.assertEqual(1 / 3, r["pairs"]["f1"]["value"])
        self.assertEqual(1, r["sets"]["both"])
        self.assertFalse(r["entities"][0]["exact"])

    def test_pair_oracle(self):
        rng = random.Random(61)
        for _ in range(60):
            ref, pred = [[str(i) for i in range(10) if rng.randrange(2)] for _ in range(2)]
            a, b = [set(itertools.combinations(x, 2)) for x in (ref, pred)]
            self.assertEqual(scores(len(a & b), len(b - a), len(a - b)), self.measure(ref, pred)["pairs"])

    def test_sparse_stress(self):
        many = [str(i) for i in range(5000)]
        self.assertEqual(12497500, self.measure(many, many)["pairs"]["tp"])

    def test_unsupported_coverage_and_dedup(self):
        refs = [
            site(1, "WriteA"),
            site(2, "Unsupported", intent="Write"),
            site(3, "Unsupported", owner="Y", intent="Write"),
            episode(file="g"),
        ]
        s = compare(refs, [refs[0], refs[-1], replace(refs[1], intent="")], files=["f", "g"])
        self.assertEqual(2, s["micro"]["Overall"]["fn"])
        self.assertEqual(1, s["micro"]["Supported"]["recall"]["value"])
        r = recovery(s, {"C|M": ["f", "g"]})
        self.assertEqual(1, r["supported_recall"]["value"])
        self.assertEqual(0.5, r["writers"]["recall"]["value"])
        self.assertEqual(3, len(r["entities"][0]["reference"]["X"]))

    def test_unresolved_is_never_complete(self):
        s = compare([site(1, "WriteA"), site(2, "Unresolved")], [site(1, "WriteA")])
        r = recovery(s, {"C|M": ["f"]})
        self.assertEqual("unresolved", r["entities"][0]["status"])
        self.assertIsNone(r["exact"]["value"])

    def test_pair_identity_includes_context(self):
        rows = [
            site(i, "WriteA", owner, ctx) for i, (ctx, owner) in enumerate(itertools.product("CD", "AB"), 1)
        ]
        self.assertEqual(2, recovery(compare(rows, rows), {"C|M": ["f"], "D|M": ["f"]})["pairs"]["tp"])

    def test_exact_requires_complete_nonempty(self):
        self.assertIsNone(self.measure("", "")["exact"]["value"])
        self.assertEqual(0, self.measure("", "B")["exact"]["value"])
        self.assertIsNone(self.measure("A", "A")["pairs"]["precision"]["value"])
        self.assertEqual(1, self.measure("A", "A")["exact"]["value"])
        s = compare([site(1, "WriteA")], [])
        for paths, status in ((["f", "g"], "partial"), (None, "partial")):
            r = recovery(s, {"C|M": paths, "D|M": ["g"]})
            self.assertEqual([status, "unreviewed"], [x["status"] for x in r["entities"]])
            self.assertIsNone(r["exact"]["value"])


class Sampling(unittest.TestCase):
    def setUp(self):
        self.frame = [FrameRecord(f"F{i}.cs", True, i < 100) for i in range(120)]
        self.draw = draw_jellyfin_sample(self.frame, cap_per_cell=10)
        self.data = {p: scores(0, 0, 0) for p in self.draw.drawn_paths()}
        self.manifest = self.draw.to_manifest()

    def test_fixture_c(self):
        for cell, counts in zip(("C1", "C3"), ((4, 1, 2), (6, 3, 1))):
            self.data[self.draw.cells[cell]["drawn"][0]] = scores(*counts)
        r = estimate(self.manifest, self.data)
        self.assertEqual(scores(10, 4, 3), r["observed"])
        self.assertEqual(scores(52, 16, 22), r["estimated"])
        self.assertEqual(
            [52 / 68, 52 / 74, 104 / 142], [r["estimated"][k]["value"] for k in ("precision", "recall", "f1")]
        )
        self.assertEqual([10, None, 2, None], [x["weight"] for x in r["strata"]])

    def test_design_status_and_known_exclusions(self):
        self.manifest["status"] = "PENDING_CAP_INPUTS"
        with self.assertRaises(ValueError):
            estimate(self.manifest, self.data)
        frame = self.frame + [FrameRecord("Example.cs", True, True, known_example=True)]
        m = draw_jellyfin_sample(frame, cap_per_cell=10).to_manifest()
        self.assertEqual(["Example.cs"], estimate(m, self.data)["excluded"])

    def test_invalid_design(self):
        for key, value in (
            ("inclusion_probability", 0),
            ("inclusion_probability", 0.5),
            ("available", 2),
            ("drawn", ["A.cs"] * 10),
            ("ordered_paths", ["A.cs"] * 100),
        ):
            bad = copy.deepcopy(self.manifest)
            bad["cells"]["C1"][key] = value
            with self.assertRaises(ValueError):
                estimate(bad, self.data)
        del self.manifest["cells"]["C3"]
        with self.assertRaises(ValueError):
            estimate(self.manifest, {})

    def test_nonresponse_and_no_draw(self):
        self.data.popitem()
        self.assertIsNone(estimate(self.manifest, self.data)["estimated"])
        draw = draw_jellyfin_sample(self.frame, cap_per_cell=0)
        self.assertEqual("unsampled_cell", estimate(draw.to_manifest(), {})["reason"])

    def test_census_and_known_files(self):
        frame = self.frame[:2] + [FrameRecord("known.cs", True, True, known_example=True)]
        m = draw_jellyfin_sample(frame, cap_per_cell=2).to_manifest()
        rows = {x.relative_path: scores(2, 0, 0) for x in frame[:2]}
        self.assertEqual(scores(4, 0, 0), estimate(m, rows)["estimated"])
        rows["known.cs"] = scores(0, 10, 0)
        with self.assertRaises(ValueError):
            estimate(m, rows)
        todo = build_todo_census(
            [CensusRecord(x.relative_path, known_example=x.known_example) for x in frame]
        )
        self.assertEqual(0, census(todo, rows)["independent"]["observed"]["fp"])
        self.assertEqual(10, census(todo, rows)["known_descriptive"]["observed"]["fp"])
