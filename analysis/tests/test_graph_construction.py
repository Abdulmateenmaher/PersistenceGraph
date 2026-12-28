"""Stage 3 acceptance tests (Implementation Plan, Stage 3).

All fixtures are synthetic extractor outputs constructed in code. Every expected value is
hand-derived independently of the implementation. Run from the repository root:
  python -m unittest discover -s analysis/tests -v
"""

from __future__ import annotations

import csv
import json
import math
import shutil
import tempfile
import unittest
from pathlib import Path

from analysis.persistence_graph.errors import GraphInputError
from analysis.persistence_graph.layers import jaccard_pairs, normalize, structural_raw_pairs
from analysis.persistence_graph.pipeline import build_graphs

CTX = "App|Ns.AppDbContext"


def entity(name: str) -> str:
    return f"{CTX}|Ns.{name}"


def class_id(symbol: str) -> str:
    return f"App|Ns.{symbol}"


class FixtureBuilder:
    """Builds a synthetic extractor output directory."""

    def __init__(self) -> None:
        self.classes: list[str] = []
        self.calls: list[dict] = []
        self.accesses: dict[str, set[tuple[str, str]]] = {"E": set(), "T": set()}
        self.writers: dict[str, set[tuple[str, str]]] = {"E": set(), "T": set()}

    def add_class(self, symbol: str) -> str:
        cid = class_id(symbol)
        self.classes.append(cid)
        return cid

    def add_call(self, caller: str, target: str) -> str:
        site = f"site-{len(self.calls) + 1:04d}"
        self.calls.append(
            {"SiteId": site, "Caller": caller, "Target": target, "Site": "App/X.cs:1", "Kind": "method"}
        )
        return site

    def access(self, symbol: str, entity_name: str, rule: str = "T") -> None:
        self.accesses[rule].add((class_id(symbol), entity(entity_name)))

    def write(self, symbol: str, entity_name: str, rule: str = "T") -> None:
        # A writer always also accesses (Wi subset of Ai).
        self.writers[rule].add((class_id(symbol), entity(entity_name)))
        self.accesses[rule].add((class_id(symbol), entity(entity_name)))

    def finalize_rules(self) -> None:
        """Copies T access/write sets into E unless a test overrides them afterwards."""
        self.accesses["E"] = set(self.accesses["T"])
        self.writers["E"] = set(self.writers["T"])

    def write_to(self, directory: Path) -> Path:
        directory.mkdir(parents=True, exist_ok=True)
        with (directory / "classes.jsonl").open("w", encoding="utf-8") as handle:
            for cid in self.classes:
                project, symbol = cid.split("|", 1)
                handle.write(json.dumps({"ClassId": cid, "Project": project, "Symbol": symbol}) + "\n")
        with (directory / "calls.jsonl").open("w", encoding="utf-8") as handle:
            for call in self.calls:
                handle.write(json.dumps(call) + "\n")
        for rule in ("E", "T"):
            with (directory / f"accesses-{rule}.csv").open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(["Rule", "ClassId", "ContextId", "EntityId"])
                for cid, ent in sorted(self.accesses[rule]):
                    writer.writerow([rule, cid, CTX, ent])
            with (directory / f"writers-{rule}.csv").open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(["Rule", "ContextId", "EntityId", "WriterClassId", "SupportingOperationIds"])
                for cid, ent in sorted(self.writers[rule]):
                    writer.writerow([rule, CTX, ent, cid, "op-0001"])
        # The extractor always writes manifest.json; graph construction now requires it
        # and rejects incomplete builds (compileErrors > 0 / incompleteBuild notes).
        manifest = {
            "Case": "fixture",
            "Counts": {
                "productionClasses": len(self.classes),
                "callSites": len(self.calls),
                "compileErrors": 0,
                "accessesE": len(self.accesses["E"]),
                "accessesT": len(self.accesses["T"]),
                "writersE": len(self.writers["E"]),
                "writersT": len(self.writers["T"]),
            },
            "Notes": None,
        }
        (directory / "manifest.json").write_text(json.dumps(manifest) + "\n", encoding="utf-8")
        return directory


def read_edges(path: Path) -> dict[tuple[str, str], float]:
    edges: dict[tuple[str, str], float] = {}
    with path.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            edges[(row["ClassA"], row["ClassB"])] = float(row["Weight"])
    return edges


def assert_edge(test: unittest.TestCase, edges: dict, a: str, b: str, expected: float) -> None:
    key = (a, b) if (a, b) in edges else (b, a)
    test.assertIn(key, edges, f"missing edge {a} - {b}")
    test.assertAlmostEqual(edges[key], expected, delta=1e-12)


class TempDirCase(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="pg-test-"))
        self.addCleanup(lambda: shutil.rmtree(self.root, ignore_errors=True))

    def run_builder(self, builder: FixtureBuilder, name: str = "case") -> tuple[Path, Path, dict]:
        in_dir = builder.write_to(self.root / f"{name}-in")
        out_dir = self.root / f"{name}-out"
        summary = build_graphs(in_dir, out_dir, case=name)
        return in_dir, out_dir, summary


class TestMathAcceptance(TempDirCase):
    """X,Y write Order; Z only reads Order; only call X->Z (plan's acceptance fixture)."""

    def build(self) -> FixtureBuilder:
        b = FixtureBuilder()
        for symbol in ("X", "Y", "Z"):
            b.add_class(symbol)
        b.add_call(class_id("X"), class_id("Z"))
        for symbol in ("X", "Y", "Z"):
            b.access(symbol, "Order", "T")
        for symbol in ("X", "Y"):
            b.write(symbol, "Order", "T")
        b.finalize_rules()
        return b

    def test_expected_values(self) -> None:
        _in, out, _summary = self.run_builder(self.build())
        x, y, z = class_id("X"), class_id("Y"), class_id("Z")

        s = read_edges(out / "S.csv")
        self.assertEqual({(x, z): 1.0}, s)

        p = read_edges(out / "P.csv")
        self.assertEqual(3, len(p))
        for pair in ((x, y), (x, z), (y, z)):
            assert_edge(self, p, pair[0], pair[1], 1.0 / 3.0)

        q = read_edges(out / "Q.csv")
        self.assertEqual({(x, y): 1.0}, q)

        g1 = read_edges(out / "G1.csv")
        assert_edge(self, g1, x, y, 1.0 / 6.0)
        assert_edge(self, g1, x, z, 2.0 / 3.0)
        assert_edge(self, g1, y, z, 1.0 / 6.0)

        g2 = read_edges(out / "G2.csv")
        assert_edge(self, g2, x, y, 1.0 / 3.0)
        assert_edge(self, g2, x, z, 7.0 / 12.0)
        assert_edge(self, g2, y, z, 1.0 / 12.0)

        raw = read_edges(out / "structural-raw.csv")
        self.assertEqual({(x, z): 1.0}, raw)

    def test_sum_abs_difference_is_one_third(self) -> None:
        _in, _out, summary = self.run_builder(self.build())
        self.assertAlmostEqual(summary["contrasts"]["G2-G1"]["sumAbs"], 1.0 / 3.0, delta=1e-12)

    def test_identity_holds(self) -> None:
        _in, _out, summary = self.run_builder(self.build())
        deviation = summary["identityCheckG2MinusG1"]["maxAbsDeviationFromQuarterQMinusP"]
        self.assertLessEqual(deviation, 1e-12)

    def test_all_invariants_pass(self) -> None:
        _in, _out, summary = self.run_builder(self.build())
        failed = [item["name"] for item in summary["invariants"] if not item["passed"]]
        self.assertEqual([], failed)

    def test_nodes_include_isolated_y(self) -> None:
        _in, out, _summary = self.run_builder(self.build())
        with (out / "nodes.csv").open("r", encoding="utf-8", newline="") as handle:
            rows = {row["ClassId"]: row for row in csv.DictReader(handle)}
        self.assertEqual(3, len(rows))
        self.assertEqual("true", rows[class_id("Y")]["Isolated"])
        self.assertEqual(class_id("X"), rows[class_id("X")]["ComponentId"])
        self.assertEqual(class_id("X"), rows[class_id("Z")]["ComponentId"])
        self.assertEqual("2", rows[class_id("X")]["ComponentSize"])


class TestEmptyAndDegenerate(TempDirCase):
    def test_single_isolated_class(self) -> None:
        b = FixtureBuilder()
        b.add_class("Solo")
        b.finalize_rules()
        _in, out, summary = self.run_builder(b)
        for name in ("G0", "G1", "G2", "G3", "G4"):
            info = summary["configurations"][name]
            self.assertFalse(info["available"], name)
            self.assertEqual({}, read_edges(out / f"{name}.csv"))
        self.assertEqual([], [i for i in summary["invariants"] if not i["passed"]])

    def test_zero_persistence_structural_only(self) -> None:
        b = FixtureBuilder()
        b.add_class("A")
        b.add_class("B")
        b.add_call(class_id("A"), class_id("B"))
        b.finalize_rules()
        _in, out, summary = self.run_builder(b)
        self.assertTrue(summary["configurations"]["G0"]["available"])
        for name in ("G1", "G2", "G3", "G4"):
            self.assertFalse(summary["configurations"][name]["available"], name)
        for name in ("G1", "G2", "G3", "G4"):
            self.assertEqual({}, read_edges(out / f"{name}.csv"))

    def test_no_calls_persistence_only(self) -> None:
        b = FixtureBuilder()
        for symbol in ("A", "B"):
            b.add_class(symbol)
            b.access(symbol, "Order", "T")
            b.write(symbol, "Order", "T")
        b.finalize_rules()
        _in, _out, summary = self.run_builder(b)
        self.assertFalse(summary["configurations"]["G0"]["available"])
        self.assertFalse(summary["configurations"]["G1"]["available"])
        self.assertFalse(summary["configurations"]["G2"]["available"])

    def test_identical_p_and_q(self) -> None:
        # Every accessor also writes; P == Q so G1 must equal G2 (Rule T).
        b = FixtureBuilder()
        for symbol in ("A", "B", "C"):
            b.add_class(symbol)
        b.add_call(class_id("A"), class_id("B"))
        b.access("A", "Order", "T"); b.access("B", "Order", "T"); b.access("C", "Order", "T")
        b.access("A", "Invoice", "T"); b.access("B", "Invoice", "T")
        for symbol in ("A", "B", "C"):
            b.write(symbol, "Order", "T")
        b.write("A", "Invoice", "T"); b.write("B", "Invoice", "T")
        b.finalize_rules()
        _in, out, summary = self.run_builder(b)
        g1 = read_edges(out / "G1.csv")
        g2 = read_edges(out / "G2.csv")
        self.assertEqual(set(g1), set(g2))
        for pair in g1:
            self.assertAlmostEqual(g1[pair], g2[pair], delta=1e-12)
        self.assertAlmostEqual(summary["contrasts"]["G2-G1"]["sumAbs"], 0.0, delta=1e-12)


class TestConnectivity(TempDirCase):
    def test_groups_partition_and_isolated_diagnostic(self) -> None:
        # A-B call in one component; C isolated. Order writers {A,B} -> group B.
        # Invoice writers {A,C} -> groups A and C and D (C isolated), B+C partition A.
        b = FixtureBuilder()
        for symbol in ("A", "B", "C"):
            b.add_class(symbol)
        b.add_call(class_id("A"), class_id("B"))
        b.write("A", "Order", "T"); b.write("B", "Order", "T")
        b.write("A", "Invoice", "T"); b.write("C", "Invoice", "T")
        b.write("A", "Product", "T")  # single writer: no group membership
        b.finalize_rules()
        _in, out, summary = self.run_builder(b)
        groups = summary["connectivity"]["groups"]
        self.assertEqual(2, groups["A"])
        self.assertEqual(1, groups["B"])
        self.assertEqual(1, groups["C"])
        self.assertEqual(1, groups["D"])
        self.assertEqual(groups["B"] + groups["C"], groups["A"])
        self.assertEqual(1, summary["connectivity"]["isolatedClasses"])

        with (out / "entity-connectivity.csv").open("r", encoding="utf-8", newline="") as handle:
            rows = {row["EntityId"]: row for row in csv.DictReader(handle)}
        order_row = rows[entity("Order")]
        self.assertEqual("true", order_row["InGroupB"])
        self.assertEqual("false", order_row["InGroupD"])
        invoice_row = rows[entity("Invoice")]
        self.assertEqual("true", invoice_row["InGroupC"])
        self.assertEqual("true", invoice_row["InGroupD"])
        product_row = rows[entity("Product")]
        self.assertEqual("false", product_row["InGroupA"])

    def test_degree_and_strength(self) -> None:
        b = FixtureBuilder()
        for symbol in ("A", "B", "C"):
            b.add_class(symbol)
        b.add_call(class_id("A"), class_id("B"))
        b.add_call(class_id("A"), class_id("B"))
        b.add_call(class_id("B"), class_id("C"))
        b.finalize_rules()
        _in, out, _summary = self.run_builder(b)
        with (out / "nodes.csv").open("r", encoding="utf-8", newline="") as handle:
            rows = {row["ClassId"]: row for row in csv.DictReader(handle)}
        # Raw counts: AB=2, BC=1 -> S: AB=2/3, BC=1/3. A strength=2/3, B strength=1, C=1/3.
        self.assertEqual("2", rows[class_id("B")]["Degree"])
        self.assertAlmostEqual(float(rows[class_id("A")]["Strength"]), 2.0 / 3.0, delta=1e-12)
        self.assertAlmostEqual(float(rows[class_id("B")]["Strength"]), 1.0, delta=1e-12)
        self.assertAlmostEqual(float(rows[class_id("C")]["Strength"]), 1.0 / 3.0, delta=1e-12)


class TestLayers(TempDirCase):
    def test_duplicate_calls_and_self_calls(self) -> None:
        b = FixtureBuilder()
        b.add_class("A")
        b.add_class("B")
        site = b.add_call(class_id("A"), class_id("B"))
        b.add_call(class_id("A"), class_id("B"))
        b.calls.append({"SiteId": site, "Caller": class_id("A"), "Target": class_id("B"), "Site": "App/X.cs:1", "Kind": "method"})
        b.add_call(class_id("A"), class_id("A"))  # self-call must be excluded
        b.finalize_rules()
        _in, _out, summary = self.run_builder(b)
        self.assertEqual(1, summary["input"]["duplicateCallRecords"])
        self.assertEqual(1, summary["input"]["ignoredCallSites"])  # the self-call
        self.assertEqual(2.0, summary["layers"]["S"]["totalRaw"])

    def test_calls_outside_node_set_ignored(self) -> None:
        b = FixtureBuilder()
        b.add_class("A")
        b.add_class("B")
        b.add_call(class_id("A"), "App|Ns.External")
        b.add_call(class_id("A"), class_id("B"))
        b.finalize_rules()
        _in, _out, summary = self.run_builder(b)
        self.assertEqual(1, summary["input"]["ignoredCallSites"])

    def test_disconnected_components(self) -> None:
        b = FixtureBuilder()
        for symbol in ("A", "B", "C", "D"):
            b.add_class(symbol)
        b.add_call(class_id("A"), class_id("B"))
        b.add_call(class_id("C"), class_id("D"))
        b.finalize_rules()
        _in, out, summary = self.run_builder(b)
        self.assertEqual(2, summary["connectivity"]["components"])
        with (out / "nodes.csv").open("r", encoding="utf-8", newline="") as handle:
            rows = {row["ClassId"]: row for row in csv.DictReader(handle)}
        self.assertEqual(class_id("A"), rows[class_id("B")]["ComponentId"])
        self.assertEqual(class_id("C"), rows[class_id("D")]["ComponentId"])

    def test_same_entity_different_contexts_are_distinct(self) -> None:
        # Ns.Order in two contexts must not produce an access similarity.
        b = FixtureBuilder()
        b.add_class("A")
        b.add_class("B")
        b.finalize_rules()
        in_dir = b.write_to(self.root / "ctx-in")
        # Rewrite accesses-T with two different contexts for the same type name.
        (in_dir / "accesses-T.csv").write_text(
            "Rule,ClassId,ContextId,EntityId\n"
            f"T,{class_id('A')},App|Ns.Db1,App|Ns.Db1|Ns.Order\n"
            f"T,{class_id('B')},App|Ns.Db2,App|Ns.Db2|Ns.Order\n",
            encoding="utf-8",
        )
        (in_dir / "accesses-E.csv").write_text(
            "Rule,ClassId,ContextId,EntityId\n"
            f"E,{class_id('A')},App|Ns.Db1,App|Ns.Db1|Ns.Order\n"
            f"E,{class_id('B')},App|Ns.Db2,App|Ns.Db2|Ns.Order\n",
            encoding="utf-8",
        )
        out_dir = self.root / "ctx-out"
        summary = build_graphs(in_dir, out_dir)
        self.assertFalse(summary["layers"]["P_T"]["available"])
        self.assertEqual({}, read_edges(out_dir / "P.csv"))

    def test_sparse_jaccard_matches_brute_force(self) -> None:
        sets = [
            frozenset({"e1", "e2"}),
            frozenset({"e2", "e3"}),
            frozenset(),
            frozenset({"e1", "e2", "e3"}),
            frozenset({"e4"}),
        ]
        got = jaccard_pairs(sets)
        expected: dict[tuple[int, int], float] = {}
        for i in range(len(sets)):
            for j in range(i + 1, len(sets)):
                union = sets[i] | sets[j]
                if union:
                    value = len(sets[i] & sets[j]) / len(union)
                    if value > 0:
                        expected[(i, j)] = value
        self.assertEqual(set(expected), set(got))
        for pair in expected:
            self.assertAlmostEqual(expected[pair], got[pair], delta=1e-15)

    def test_inverted_index_pair_count_bound(self) -> None:
        # 200 classes each touching one private entity + one shared: pairs must stay sparse.
        sets = [frozenset({f"private-{i}", "shared"}) for i in range(200)]
        got = jaccard_pairs(sets)
        # Every pair shares "shared": C(200,2) pairs, each J=1/3. This is inherent to the data.
        self.assertEqual(200 * 199 // 2, len(got))
        self.assertAlmostEqual(got[(0, 199)], 1.0 / 3.0, delta=1e-15)

    def test_structural_raw_pairs_unit(self) -> None:
        index_of = {class_id("A"): 0, class_id("B"): 1}
        calls = [
            {"siteid": "s1", "caller": class_id("A"), "target": class_id("B")},
            {"siteid": "s2", "caller": class_id("B"), "target": class_id("A")},
            {"siteid": "s2", "caller": class_id("B"), "target": class_id("A")},
            {"siteid": "s3", "caller": class_id("A"), "target": class_id("A")},
        ]
        counts, ignored, duplicates = structural_raw_pairs(calls, index_of)
        self.assertEqual({(0, 1): 2}, counts)
        self.assertEqual(1, ignored)
        self.assertEqual(1, duplicates)

    def test_normalize_zero_total_unavailable(self) -> None:
        self.assertIsNone(normalize({}))
        self.assertEqual({(0, 1): 1.0}, normalize({(0, 1): 5.0}))


class TestRuleInvariance(TempDirCase):
    def test_tracked_writes_invariant_e_t_accesses_but_writers_differ(self) -> None:
        # Under T, B writes Order (tracked). Under E, B only reads Order.
        # Access sets are identical, so G1_E == G1_T must hold; writers differ.
        b = FixtureBuilder()
        for symbol in ("A", "B"):
            b.add_class(symbol)
        b.add_call(class_id("A"), class_id("B"))
        b.access("A", "Order", "T"); b.access("B", "Order", "T")
        b.write("A", "Order", "T"); b.write("B", "Order", "T")
        b.accesses["E"] = set(b.accesses["T"])
        b.writers["E"] = {(class_id("A"), entity("Order"))}
        _in, out, summary = self.run_builder(b)

        p_t = read_edges(out / "P.csv")
        p_e = read_edges(out / "rule-E" / "P.csv")
        self.assertEqual(p_t, p_e)

        g1_t = read_edges(out / "G1.csv")
        g1_e = read_edges(out / "rule-E" / "G1.csv")
        self.assertEqual(set(g1_t), set(g1_e))
        for pair in g1_t:
            self.assertAlmostEqual(g1_t[pair], g1_e[pair], delta=1e-12)

        q_t = read_edges(out / "Q.csv")
        q_e = read_edges(out / "rule-E" / "Q.csv")
        self.assertEqual({(class_id("A"), class_id("B")): 1.0}, q_t)
        self.assertEqual({}, q_e)  # only one writer under E -> no write similarity

        invariant = [i for i in summary["invariants"] if i["name"] == "rule_e_t_g1_identical_when_access_equal"][0]
        self.assertTrue(invariant["passed"])

    def test_e_excludes_tracked_only_access(self) -> None:
        # A writes Order only via tracked modification: E has no access at all.
        b = FixtureBuilder()
        b.add_class("A")
        b.add_class("B")
        b.add_call(class_id("A"), class_id("B"))
        b.write("A", "Order", "T")
        b.access("B", "Order", "T")
        b.writers["E"] = set()
        b.accesses["E"] = {(class_id("B"), entity("Order"))}
        _in, out, summary = self.run_builder(b)
        # Rule E sees no accesses at all (A's tracked-only access is excluded).
        self.assertEqual({}, read_edges(out / "rule-E" / "P.csv"))
        self.assertEqual({}, read_edges(out / "rule-E" / "Q.csv"))
        self.assertFalse(summary["layers"]["P_E"]["available"])
        # Rule T sees both classes accessing Order, but only A writing it.
        self.assertEqual({(class_id("A"), class_id("B")): 1.0}, read_edges(out / "P.csv"))
        self.assertEqual({}, read_edges(out / "Q.csv"))


class TestErrorsAndProtection(TempDirCase):
    def test_missing_file_fails_fast(self) -> None:
        b = FixtureBuilder()
        b.add_class("A")
        b.finalize_rules()
        in_dir = b.write_to(self.root / "missing-in")
        (in_dir / "writers-T.csv").unlink()
        with self.assertRaises(GraphInputError):
            build_graphs(in_dir, self.root / "missing-out")

    def test_malformed_jsonl_fails_fast(self) -> None:
        b = FixtureBuilder()
        b.add_class("A")
        b.finalize_rules()
        in_dir = b.write_to(self.root / "bad-in")
        (in_dir / "classes.jsonl").write_text("{not json}\n", encoding="utf-8")
        with self.assertRaises(GraphInputError):
            build_graphs(in_dir, self.root / "bad-out")

    def test_writer_not_subset_fails(self) -> None:
        b = FixtureBuilder()
        b.add_class("A")
        b.add_class("B")
        b.write("A", "Order", "T")
        b.accesses["T"].discard((class_id("A"), entity("Order")))  # break Wi subset Ai
        b.finalize_rules()
        with self.assertRaises(GraphInputError):
            build_graphs(b.write_to(self.root / "sub-in"), self.root / "sub-out")

    def test_unknown_class_in_access_fails(self) -> None:
        b = FixtureBuilder()
        b.add_class("A")
        b.finalize_rules()
        in_dir = b.write_to(self.root / "unk-in")
        text = (in_dir / "accesses-T.csv").read_text(encoding="utf-8")
        text += f"T,App|Ns.Ghost,{CTX},{entity('Order')}\n"
        (in_dir / "accesses-T.csv").write_text(text, encoding="utf-8")
        with self.assertRaises(GraphInputError):
            build_graphs(in_dir, self.root / "unk-out")

    def test_nonempty_output_refused(self) -> None:
        b = FixtureBuilder()
        b.add_class("A")
        b.finalize_rules()
        in_dir = b.write_to(self.root / "prot-in")
        out_dir = self.root / "prot-out"
        out_dir.mkdir()
        (out_dir / "existing.txt").write_text("evidence", encoding="utf-8")
        with self.assertRaises(GraphInputError):
            build_graphs(in_dir, out_dir)
        self.assertEqual("evidence", (out_dir / "existing.txt").read_text(encoding="utf-8"))

    def test_rerun_is_deterministic(self) -> None:
        b = FixtureBuilder()
        for symbol in ("A", "B", "C"):
            b.add_class(symbol)
            b.write(symbol, "Order", "T")
        b.add_call(class_id("A"), class_id("B"))
        b.finalize_rules()
        in_dir = b.write_to(self.root / "det-in")
        out1 = self.root / "det-out1"
        out2 = self.root / "det-out2"
        build_graphs(in_dir, out1)
        build_graphs(in_dir, out2)
        names1 = sorted(p.relative_to(out1) for p in out1.rglob("*") if p.is_file())
        names2 = sorted(p.relative_to(out2) for p in out2.rglob("*") if p.is_file())
        self.assertEqual(names1, names2)
        for relative in names1:
            self.assertEqual((out1 / relative).read_bytes(), (out2 / relative).read_bytes(), str(relative))

    def test_missing_manifest_rejected(self) -> None:
        b = FixtureBuilder()
        b.add_class("A")
        b.finalize_rules()
        in_dir = b.write_to(self.root / "nomanifest-in")
        (in_dir / "manifest.json").unlink()
        with self.assertRaises(GraphInputError):
            build_graphs(in_dir, self.root / "nomanifest-out")

    def test_incomplete_build_compile_errors_rejected(self) -> None:
        b = FixtureBuilder()
        b.add_class("A")
        b.finalize_rules()
        in_dir = b.write_to(self.root / "badbuild-in")
        manifest = json.loads((in_dir / "manifest.json").read_text(encoding="utf-8"))
        manifest["Counts"]["compileErrors"] = 2
        (in_dir / "manifest.json").write_text(json.dumps(manifest) + "\n", encoding="utf-8")
        with self.assertRaises(GraphInputError):
            build_graphs(in_dir, self.root / "badbuild-out")

    def test_incomplete_build_notes_rejected(self) -> None:
        b = FixtureBuilder()
        b.add_class("A")
        b.finalize_rules()
        in_dir = b.write_to(self.root / "incnotes-in")
        manifest = json.loads((in_dir / "manifest.json").read_text(encoding="utf-8"))
        manifest["Notes"] = "incompleteBuild"
        (in_dir / "manifest.json").write_text(json.dumps(manifest) + "\n", encoding="utf-8")
        with self.assertRaises(GraphInputError):
            build_graphs(in_dir, self.root / "incnotes-out")

    def test_manifest_class_count_mismatch_rejected(self) -> None:
        b = FixtureBuilder()
        b.add_class("A")
        b.add_class("B")
        b.finalize_rules()
        in_dir = b.write_to(self.root / "countmismatch-in")
        manifest = json.loads((in_dir / "manifest.json").read_text(encoding="utf-8"))
        manifest["Counts"]["productionClasses"] = 99
        (in_dir / "manifest.json").write_text(json.dumps(manifest) + "\n", encoding="utf-8")
        with self.assertRaises(GraphInputError):
            build_graphs(in_dir, self.root / "countmismatch-out")

    def test_manifest_records_hashes(self) -> None:
        b = FixtureBuilder()
        b.add_class("A")
        b.finalize_rules()
        _in, out, _summary = self.run_builder(b)
        manifest = json.loads((out / "graph-manifest.json").read_text(encoding="utf-8"))
        self.assertIn("classes.jsonl", manifest["inputFiles"])
        self.assertIn("manifest.json", manifest["inputFiles"])
        self.assertIn("G1.csv", manifest["outputs"])
        self.assertNotIn("graph-manifest.json", manifest["outputs"])


class TestEdgeDifferences(TempDirCase):
    def test_rows_and_classification(self) -> None:
        b = FixtureBuilder()
        for symbol in ("X", "Y", "Z"):
            b.add_class(symbol)
        b.add_call(class_id("X"), class_id("Z"))
        for symbol in ("X", "Y", "Z"):
            b.access(symbol, "Order", "T")
        for symbol in ("X", "Y"):
            b.write(symbol, "Order", "T")
        b.finalize_rules()
        _in, out, _summary = self.run_builder(b)
        with (out / "edge-differences.csv").open("r", encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        # 3 contrasts x 3 pairs x 3 tolerances = 27 rows.
        self.assertEqual(27, len(rows))
        g2g1 = [r for r in rows if r["Contrast"] == "G2-G1" and r["Tolerance"] == "1e-12"]
        by_pair = {(r["ClassA"], r["ClassB"]): r for r in g2g1}
        self.assertEqual("increased", by_pair[(class_id("X"), class_id("Y"))]["Classification"])
        self.assertEqual("decreased", by_pair[(class_id("X"), class_id("Z"))]["Classification"])
        self.assertEqual("decreased", by_pair[(class_id("Y"), class_id("Z"))]["Classification"])
        self.assertAlmostEqual(float(by_pair[(class_id("X"), class_id("Y"))]["Difference"]), 1.0 / 6.0, delta=1e-12)


if __name__ == "__main__":
    unittest.main()
