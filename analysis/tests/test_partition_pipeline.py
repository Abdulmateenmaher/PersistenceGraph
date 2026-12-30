"""Stage 4 pipeline, CLI and integration tests.

Integration tests run the real Stage 3 builder (python -m analysis.build_graphs
code path) into Stage 4 partitioning. The dotnet end-to-end test runs only when a
.NET SDK 10 is present and is skipped otherwise. Fresh-process reproducibility runs
the CLI in two separate interpreter processes and compares the deterministic
result files byte by byte.

Run from the repository root: python -m unittest discover -s analysis/tests -v
"""

from __future__ import annotations

import csv
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from analysis.persistence_graph.errors import GraphInputError
from analysis.persistence_graph.graph_loader import resolve_configuration_ids
from analysis.persistence_graph.partition_pipeline import parse_seed_spec, run_partitioning

try:
    from analysis.tests.graph_fixture import two_group_edges, write_graph_dir
    from analysis.tests.test_graph_construction import FixtureBuilder, class_id as builder_class_id
    from analysis.tests.test_stage6_evidence import _dotnet10
except ImportError:  # imported as top-level test modules by unittest discovery
    from graph_fixture import two_group_edges, write_graph_dir
    from test_graph_construction import FixtureBuilder, class_id as builder_class_id
    from test_stage6_evidence import _dotnet10

try:
    import igraph  # noqa: F401

    HAS_IGRAPH = True
except ImportError:
    HAS_IGRAPH = False

REPO_ROOT = Path(__file__).resolve().parents[2]

GROUP_A = ["App|Ns.A1", "App|Ns.A2", "App|Ns.A3"]
GROUP_B = ["App|Ns.B1", "App|Ns.B2", "App|Ns.B3"]
CLASSES = GROUP_A + GROUP_B + ["App|Ns.Iso"]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


@unittest.skipUnless(HAS_IGRAPH, "python-igraph is not installed in this environment")
class PipelineCase(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="pg-stage4-test-"))
        self.addCleanup(lambda: shutil.rmtree(self.root, ignore_errors=True))

    def write_graphs(self, name: str = "graphs") -> Path:
        edges = two_group_edges()
        by_config = {config_id: edges for config_id in ("G0", "T-G1", "T-G2", "T-G4", "E-G1")}
        # T-G3 unavailable (header-only + summary false); E-G2 intentionally identical to T-G2.
        by_config["E-G2"] = edges
        return write_graph_dir(self.root / name, CLASSES, by_config, case="synthetic")

    def test_end_to_end_all_configurations(self) -> None:
        graphs = self.write_graphs()
        out = self.root / "partitions"
        summary = run_partitioning(graphs, out, case="synthetic", seeds=[1, 2])
        self.assertEqual(14, summary["runs"]["total"])
        self.assertEqual(12, summary["runs"]["success"])
        self.assertEqual(2, summary["runs"]["unavailable"])
        self.assertEqual(0, summary["runs"]["failure"])
        self.assertTrue(summary["reproducibilityPassed"])
        for name in (
            "memberships.csv", "communities.csv", "partition-summary.csv",
            "partition-manifest.json", "run-ledger.csv",
            "partition-diagnostics.jsonl", "reproducibility-checks.json",
        ):
            self.assertTrue((out / name).is_file(), name)

        memberships = read_csv(out / "memberships.csv")
        self.assertEqual(12 * len(CLASSES), len(memberships))
        run_ids = {row["RunId"] for row in memberships}
        self.assertEqual(12, len(run_ids))
        self.assertTrue(all(rid.startswith("dev-synthetic-") for rid in run_ids))
        for run_id in run_ids:
            rows = [r for r in memberships if r["RunId"] == run_id]
            self.assertEqual(sorted(CLASSES), sorted(r["ClassId"] for r in rows))
            self.assertEqual(len(CLASSES), len({r["ClassId"] for r in rows}))  # exactly once each

        communities = read_csv(out / "communities.csv")
        for run_id in run_ids:
            sizes = [int(r["Size"]) for r in communities if r["RunId"] == run_id]
            self.assertEqual(len(CLASSES), sum(sizes))

        ledger = read_csv(out / "run-ledger.csv")
        self.assertEqual(14, len(ledger))
        unavailable = [r for r in ledger if r["ConfigId"] == "T-G3"]
        self.assertEqual(2, len(unavailable))
        self.assertTrue(all(r["Status"] == "unavailable" for r in unavailable))
        self.assertFalse(any(r["RunId"] in run_ids for r in unavailable))

        summary_rows = read_csv(out / "partition-summary.csv")
        self.assertEqual(12, len(summary_rows))
        g0_seed1 = [r for r in summary_rows if r["ConfigId"] == "G0" and r["Seed"] == "1"][0]
        self.assertEqual("3", g0_seed1["Communities"])  # two groups + the isolated class
        self.assertEqual("1", g0_seed1["SingletonCount"])
        self.assertEqual("false", g0_seed1["Collapsed"])
        self.assertNotEqual("", g0_seed1["Modularity"])

        reproduction = json.loads((out / "reproducibility-checks.json").read_text(encoding="utf-8"))
        self.assertTrue(reproduction["passed"])
        self.assertEqual(12, len(reproduction["replayChecks"]))
        self.assertTrue(all(c["equivalent"] for c in reproduction["replayChecks"]))
        identical_pairs = {(tuple(c["configurations"]), c["seed"]) for c in reproduction["identicalGraphChecks"]}
        # All six available fixture graphs are identical, so each is checked against the
        # group reference (G0) under matched seeds; transitivity covers the other pairs.
        self.assertIn((("G0", "T-G2"), 1), identical_pairs)
        self.assertIn((("G0", "E-G1"), 2), identical_pairs)

        manifest = json.loads((out / "partition-manifest.json").read_text(encoding="utf-8"))
        for relative, expected in manifest["outputs"].items():
            actual = hashlib.sha256((out / relative).read_bytes()).hexdigest()
            self.assertEqual(expected, actual, relative)
        self.assertNotIn("partition-manifest.json", manifest["outputs"])
        self.assertEqual("modularity", manifest["leidenConfiguration"]["objectiveFunction"])

    def test_single_configuration_and_seed(self) -> None:
        graphs = self.write_graphs()
        out = self.root / "single"
        summary = run_partitioning(graphs, out, case="synthetic", seeds=[3], configurations=["T-G2"])
        self.assertEqual(["T-G2"], summary["selectedConfigurations"])
        ledger = read_csv(out / "run-ledger.csv")
        self.assertEqual(1, len(ledger))
        self.assertEqual("dev-synthetic-T-G2-s03-a01", ledger[0]["RunId"])

    def test_attempt_number_recorded(self) -> None:
        graphs = self.write_graphs()
        out = self.root / "attempt2"
        run_partitioning(graphs, out, case="synthetic", seeds=[1], configurations=["G0"], attempt=2)
        ledger = read_csv(out / "run-ledger.csv")
        self.assertTrue(ledger[0]["RunId"].endswith("-a02"))

    def test_nonempty_output_refused_and_preserved(self) -> None:
        graphs = self.write_graphs()
        out = self.root / "occupied"
        out.mkdir()
        (out / "evidence.txt").write_text("keep me", encoding="utf-8")
        with self.assertRaises(GraphInputError):
            run_partitioning(graphs, out, case="synthetic", seeds=[1])
        self.assertEqual("keep me", (out / "evidence.txt").read_text(encoding="utf-8"))

    def test_stage3_integration_math_fixture(self) -> None:
        from analysis.persistence_graph.pipeline import build_graphs

        builder = FixtureBuilder()
        for symbol in ("X", "Y", "Z"):
            builder.add_class(symbol)
        builder.add_call(builder_class_id("X"), builder_class_id("Z"))
        for symbol in ("X", "Y", "Z"):
            builder.access(symbol, "Order", "T")
        for symbol in ("X", "Y"):
            builder.write(symbol, "Order", "T")
        builder.finalize_rules()
        extraction = builder.write_to(self.root / "extraction")
        graphs = self.root / "graphs"
        build_graphs(extraction, graphs, case="math")
        out = self.root / "partitions"
        summary = run_partitioning(graphs, out, case="math", seeds=[1, 2])
        self.assertEqual(14, summary["runs"]["total"])
        self.assertEqual(14, summary["runs"]["success"])
        memberships = read_csv(out / "memberships.csv")
        self.assertEqual(14 * 3, len(memberships))

    def test_rerun_is_byte_identical_for_result_files(self) -> None:
        graphs = self.write_graphs()
        out1, out2 = self.root / "run1", self.root / "run2"
        run_partitioning(graphs, out1, case="synthetic", seeds=[1], configurations=["G0", "T-G2"])
        run_partitioning(graphs, out2, case="synthetic", seeds=[1], configurations=["G0", "T-G2"])
        for name in ("memberships.csv", "communities.csv", "partition-summary.csv", "reproducibility-checks.json", "partition-manifest.json"):
            self.assertEqual((out1 / name).read_bytes(), (out2 / name).read_bytes(), name)


@unittest.skipUnless(HAS_IGRAPH, "python-igraph is not installed in this environment")
class TestFreshProcessReproducibility(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="pg-fresh-test-"))
        self.addCleanup(lambda: shutil.rmtree(self.root, ignore_errors=True))

    def _cli(self, graphs: Path, out: Path) -> subprocess.CompletedProcess:
        return subprocess.run(
            [
                sys.executable, "-m", "analysis.partition_graphs",
                "--input", str(graphs), "--output", str(out),
                "--case", "synthetic", "--seeds", "1-2", "--graphs", "G0,T-G2,T-G3",
            ],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=180,
        )

    def test_fresh_processes_agree(self) -> None:
        edges = two_group_edges()
        graphs = write_graph_dir(
            self.root / "graphs", CLASSES,
            {"G0": edges, "T-G2": edges}, case="synthetic",
        )
        out1, out2 = self.root / "fresh1", self.root / "fresh2"
        first = self._cli(graphs, out1)
        self.assertEqual(0, first.returncode, first.stderr + first.stdout)
        second = self._cli(graphs, out2)
        self.assertEqual(0, second.returncode, second.stderr + second.stdout)
        for name in ("memberships.csv", "communities.csv", "partition-summary.csv", "reproducibility-checks.json"):
            self.assertEqual((out1 / name).read_bytes(), (out2 / name).read_bytes(), name)
        # Ledger agrees row for row once the variable DurationSeconds column is removed.
        ledger1 = [{k: v for k, v in row.items() if k != "DurationSeconds"} for row in read_csv(out1 / "run-ledger.csv")]
        ledger2 = [{k: v for k, v in row.items() if k != "DurationSeconds"} for row in read_csv(out2 / "run-ledger.csv")]
        self.assertEqual(ledger1, ledger2)


class TestSeedAndConfigParsing(unittest.TestCase):
    def test_seed_spec_forms(self) -> None:
        self.assertEqual(list(range(1, 11)), parse_seed_spec("1-10"))
        self.assertEqual([3], parse_seed_spec("3"))
        self.assertEqual([1, 4, 7], parse_seed_spec("1,4,7"))
        self.assertEqual([1, 2, 3, 7], parse_seed_spec("1-3,7"))
        self.assertEqual([0], parse_seed_spec("0"))

    def test_seed_spec_rejections(self) -> None:
        for bad in ("", " ", "a", "1-a", "5-2", "1,,2", "1,1", "1-3,2", "-1", "1-"):
            with self.subTest(spec=bad):
                with self.assertRaises(GraphInputError):
                    parse_seed_spec(bad)

    def test_configuration_aliases_and_canonical_order(self) -> None:
        self.assertEqual(["G0", "T-G1", "E-G2"], resolve_configuration_ids("G1,E-G2,g0"))
        self.assertEqual(["G0", "E-G2"], resolve_configuration_ids(["E-G2", "G0", "G2_E"]))
        self.assertEqual(7, len(resolve_configuration_ids(None)))

    def test_unknown_configuration_rejected(self) -> None:
        with self.assertRaises(GraphInputError):
            resolve_configuration_ids("G9")
        with self.assertRaises(GraphInputError):
            resolve_configuration_ids("")


@unittest.skipUnless(HAS_IGRAPH, "python-igraph is not installed in this environment")
class TestCli(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="pg-cli-test-"))
        self.addCleanup(lambda: shutil.rmtree(self.root, ignore_errors=True))
        from analysis.partition_graphs import main

        self.main = main

    def test_cli_success_and_validation_exit_codes(self) -> None:
        edges = two_group_edges()
        graphs = write_graph_dir(self.root / "graphs", CLASSES, {"G0": edges, "T-G2": edges}, case="synthetic")
        self.assertEqual(0, self.main([
            "--input", str(graphs), "--output", str(self.root / "out"),
            "--case", "synthetic", "--seeds", "1", "--graphs", "G0",
        ]))
        self.assertTrue((self.root / "out" / "memberships.csv").is_file())
        # Invalid seeds: exit 2 before any output directory is created.
        bad_out = self.root / "bad-out"
        self.assertEqual(2, self.main([
            "--input", str(graphs), "--output", str(bad_out), "--seeds", "5-2",
        ]))
        self.assertFalse(bad_out.exists())
        # Unknown configuration: exit 2.
        self.assertEqual(2, self.main([
            "--input", str(graphs), "--output", str(self.root / "bad2"), "--graphs", "G9",
        ]))
        # Non-empty output directory: exit 2, evidence preserved.
        occupied = self.root / "occupied"
        occupied.mkdir()
        (occupied / "keep.txt").write_text("evidence", encoding="utf-8")
        self.assertEqual(2, self.main([
            "--input", str(graphs), "--output", str(occupied), "--seeds", "1",
        ]))
        self.assertEqual("evidence", (occupied / "keep.txt").read_text(encoding="utf-8"))

    def test_cli_help_exits_zero(self) -> None:
        with self.assertRaises(SystemExit) as caught:
            self.main(["--help"])
        self.assertEqual(0, caught.exception.code)


@unittest.skipUnless(HAS_IGRAPH, "python-igraph is not installed in this environment")
class TestDotnetEndToEnd(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="pg-e2e-test-"))
        self.addCleanup(lambda: shutil.rmtree(self.root, ignore_errors=True))

    def test_extraction_to_partition_when_dotnet_available(self) -> None:
        dotnet = _dotnet10()
        if dotnet is None:
            self.skipTest("no .NET SDK 10 in this environment (extraction-to-partition is verified on the researcher machine)")
        project = REPO_ROOT / "tests" / "Fixtures" / "EfCore" / "EfCore.App" / "EfCore.App.csproj"
        # A clean checkout has no restored fixture assets; without restore the
        # extractor's workspace reports dozens of compile errors (seen in CI,
        # where obj/ from a developer machine does not exist).
        restore = subprocess.run(
            [dotnet, "restore", str(project)],
            cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=600,
        )
        self.assertEqual(0, restore.returncode, restore.stdout[-2000:] + restore.stderr[-2000:])
        extraction = self.root / "extraction"
        result = subprocess.run(
            [dotnet, "run", "--project", str(REPO_ROOT / "src" / "PersistenceGraph.Cli"),
             "-c", "Release", "--", "extract", "--project", str(project),
             "--case", "efcore", "--out", str(extraction)],
            cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=600,
        )
        self.assertEqual(0, result.returncode, result.stdout[-3000:] + result.stderr[-3000:])
        from analysis.persistence_graph.pipeline import build_graphs

        graphs = self.root / "graphs"
        build_graphs(extraction, graphs, case="efcore")
        out = self.root / "partitions"
        summary = run_partitioning(graphs, out, case="efcore", seeds=[1], configurations=["G0", "T-G2"])
        self.assertEqual(2, summary["runs"]["success"])


if __name__ == "__main__":
    unittest.main()
