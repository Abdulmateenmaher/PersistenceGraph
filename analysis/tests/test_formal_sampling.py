"""Stage 6 independent sampling tests: Jellyfin four-cell design + Todo census.

Frame (hand-built): C1={a,b} C2={c} C3={d} C4={e,f,g}; known example h excluded.
"""

import random
import unittest

from analysis.persistence_graph.formal_sampling import (
    CensusRecord, FrameRecord, build_todo_census, classify_cells,
    draw_jellyfin_sample, keyword_hit,
)

P = "src/App/{}"


def frame():
    return [
        FrameRecord(P.format("a.cs"), True, source_text="class A { DbContext ctx; }"),
        FrameRecord(P.format("b.cs"), True, source_text="DbSet<Thing> Things"),
        FrameRecord(P.format("c.cs"), False, source_text="void Save() => ctx.SaveChanges();"),
        FrameRecord(P.format("d.cs"), True, source_text="class D { void M() {} }"),
        FrameRecord(P.format("e.cs"), False, source_text="class E {}"),
        FrameRecord(P.format("f.cs"), False, source_text="class F {}"),
        FrameRecord(P.format("g.cs"), False, source_text="plain helper"),
        FrameRecord(P.format("h.cs"), True, source_text="DbContext known", known_example=True),
    ]


class TestKeywordHit(unittest.TestCase):
    def test_case_insensitive_base_keywords(self):
        self.assertTrue(keyword_hit("using dbcontext here"))
        self.assertTrue(keyword_hit("SAVACHANGES()".replace("AVA", "AVE")))
        self.assertTrue(keyword_hit("Microsoft.EntityFrameworkCore"))
        self.assertFalse(keyword_hit("class Plain {}"))

    def test_mapped_set_names(self):
        self.assertTrue(keyword_hit("var x = context.Users;", ("Users",)))
        self.assertFalse(keyword_hit("var x = context.Orders;", ("Users",)))


class TestClassification(unittest.TestCase):
    def test_four_cells_and_k(self):
        result = classify_cells(frame())
        self.assertEqual(result["cells"]["C1"], [P.format("a.cs"), P.format("b.cs")])
        self.assertEqual(result["cells"]["C2"], [P.format("c.cs")])
        self.assertEqual(result["cells"]["C3"], [P.format("d.cs")])
        self.assertEqual(result["cells"]["C4"], [P.format("e.cs"), P.format("f.cs"), P.format("g.cs")])
        self.assertEqual(result["nonempty_cells"], 4)
        self.assertEqual(result["known_examples_excluded"], [P.format("h.cs")])
        self.assertEqual(result["frame_size"], 7)

    def test_duplicate_and_ineligible_rejected(self):
        with self.assertRaises(ValueError):
            classify_cells(frame() + [frame()[0]])
        with self.assertRaises(ValueError):
            classify_cells([FrameRecord("src/App/X.g.cs", True, keyword_hit=True)])
        with self.assertRaises(ValueError):  # neither text nor keyword flag
            classify_cells([FrameRecord(P.format("z.cs"), True)])


class TestDraw(unittest.TestCase):
    def test_explicit_cap_draw_without_replacement(self):
        result = draw_jellyfin_sample(frame(), cap_per_cell=1)
        drawn = result.drawn_paths()
        self.assertEqual(result.total_drawn, 4)  # one per nonempty cell
        self.assertEqual(len(set(drawn)), 4)
        self.assertNotIn(P.format("h.cs"), drawn)  # known example outside frame
        self.assertAlmostEqual(result.cells["C1"]["inclusion_probability"], 1 / 2)
        self.assertAlmostEqual(result.cells["C4"]["inclusion_probability"], 1 / 3)
        manifest = result.to_manifest()
        self.assertEqual(manifest["seed"], 13013)
        self.assertEqual(manifest["nonempty_cells_k"], 4)

    def test_shuffle_order_matches_stdlib_fisher_yates_reference(self):
        # Independent reference: one Random(13013) shuffling sorted cells C1..C4 in order.
        result = draw_jellyfin_sample(frame(), cap_per_cell=2)
        rng = random.Random(13013)
        reference = {}
        for cell, paths in (("C1", ["a.cs", "b.cs"]), ("C2", ["c.cs"]),
                            ("C3", ["d.cs"]), ("C4", ["e.cs", "f.cs", "g.cs"])):
            ordered = sorted(P.format(p) for p in paths)
            rng.shuffle(ordered)
            reference[cell] = ordered
        for cell in ("C1", "C2", "C3", "C4"):
            self.assertEqual(result.cells[cell]["shuffled_order"], reference[cell], cell)

    def test_deterministic_rerun(self):
        one = draw_jellyfin_sample(frame(), cap_per_cell=2).to_manifest()
        two = draw_jellyfin_sample(frame(), cap_per_cell=2).to_manifest()
        self.assertEqual(one, two)

    def test_pending_without_cap_inputs_never_invents_median(self):
        result = draw_jellyfin_sample(frame())
        self.assertEqual(result.status, "PENDING_CAP_INPUTS")
        self.assertIsNone(result.cap_per_cell)
        self.assertEqual(result.total_drawn, 0)
        self.assertEqual(result.nonempty_cells, 4)  # k still computed from the frame

    def test_table_c9_cap_from_supplied_median(self):
        # Hand check (proposal worked estimate): B=900, k=4, m=20 ->
        # cap = min(15, floor(900/(4*20))) = min(15, 11) = 11.
        result = draw_jellyfin_sample(frame(), median_minutes=20.0, budget_minutes=900)
        self.assertEqual(result.cap_per_cell, 11)
        self.assertEqual(result.workload["median_minutes"], 20.0)
        self.assertEqual(result.total_drawn, 7)  # frame smaller than cap

    def test_invalid_median_and_cap_rejected(self):
        with self.assertRaises(ValueError):
            draw_jellyfin_sample(frame(), median_minutes=0)
        with self.assertRaises(ValueError):
            draw_jellyfin_sample(frame(), cap_per_cell=16)
        with self.assertRaises(ValueError):
            draw_jellyfin_sample(frame(), cap_per_cell=1, median_minutes=20)

    def test_empty_frame_reports_no_cells(self):
        result = draw_jellyfin_sample([], median_minutes=20.0)
        self.assertEqual(result.nonempty_cells, 0)
        self.assertEqual(result.cap_per_cell, 0)
        for cell in ("C1", "C2", "C3", "C4"):
            self.assertIsNone(result.cells[cell]["inclusion_probability"])


class TestTodoCensus(unittest.TestCase):
    def test_census_all_handlers_known_separate(self):
        census = build_todo_census([
            CensusRecord("src/App/UpdateTodoItem.cs", True, True),
            CensusRecord("src/App/CreateTodoItem.cs", True, False),
            CensusRecord("src/App/GetTodos.cs", True, False),
        ])
        self.assertEqual([h["relative_path"] for h in census["handlers"]],
                         ["src/App/CreateTodoItem.cs", "src/App/GetTodos.cs",
                          "src/App/UpdateTodoItem.cs"])  # ordinal order
        self.assertEqual(census["known_examples"], ["src/App/UpdateTodoItem.cs"])
        self.assertEqual(census["handler_count"], 3)
        self.assertEqual(census["independent_subset_count"], 2)

    def test_non_handler_rejected(self):
        with self.assertRaises(ValueError):
            build_todo_census([CensusRecord("src/App/Program.cs", False, False)])


if __name__ == "__main__":
    unittest.main()
