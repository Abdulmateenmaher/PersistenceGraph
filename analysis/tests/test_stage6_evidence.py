"""Temporary, clean synthetic Git repositories only."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from analysis.persistence_graph.stage6_evidence import private_frame, record_replay, verify_replay, sampling_records
from analysis.persistence_graph.formal_sampling import draw_jellyfin_sample, classify_cells
from analysis.persistence_graph.stage6_cases import formal_execution_gate

ROOT = Path(__file__).resolve().parents[2]


def _sdk10_present(listing: str) -> bool:
    """True when `dotnet --list-sdks` output contains an SDK 10 entry."""
    return any(line.startswith("10.") for line in listing.splitlines())


def _dotnet10() -> str | None:
    """Path to dotnet only when an SDK 10 is installed (projects target net10.0).

    A presence-only check breaks on machines/CI images whose default SDK is
    older: `dotnet run` then fails building net10.0 projects instead of
    skipping the end-to-end tests. Version-aware gating keeps them skipped.
    """
    dotnet = shutil.which("dotnet")
    if dotnet is None:
        return None
    try:
        out = subprocess.run([dotnet, "--list-sdks"], capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return None
    return dotnet if _sdk10_present(out.stdout) else None


class Sdk10GateTests(unittest.TestCase):
    """The SDK-10 gate must recognise aged/CI-default SDK listings."""

    def test_sdk10_recognised(self):
        self.assertTrue(_sdk10_present("8.0.410 [/usr/share/dotnet/sdk]\n10.0.402 [/usr/share/dotnet/sdk]\n"))

    def test_older_sdks_only_rejected(self):
        self.assertFalse(_sdk10_present("8.0.410 [/usr/share/dotnet/sdk]\n9.0.100 [/usr/share/dotnet/sdk]\n"))

    def test_empty_listing_rejected(self):
        self.assertFalse(_sdk10_present(""))


class FrameTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="stage6 synthetic ")
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.root = self.tmp / "checkout"
        self.project = "EfCore.App/EfCore.App.csproj"
        shutil.copytree(ROOT / "tests/Fixtures/EfCore", self.root, ignore=shutil.ignore_patterns("bin", "obj"))
        (self.root / ".gitignore").write_text("bin/\nobj/\n")
        (self.root / "Loose.cs").write_text("class Loose {}")
        (self.root / "Shared.cs").write_text("internal class Shared {}")
        for proj in self.root.glob("*/*.csproj"):
            proj.write_text(proj.read_text().replace("</Project>", '''
            <ItemGroup><Compile Include="../Shared.cs" Link="Shared.cs"/></ItemGroup></Project>'''))
        app = self.root / "EfCore.App"
        (app / "First.cs").write_text("partial class Both : MediatR.IRequestHandler<int> {}")
        (app / "Second.cs").write_text("partial class Both {}")
        (app / "Interface.cs").write_text("namespace MediatR { public interface IRequestHandler<T> {} }")
        (app / "Startup.cs").write_text("class Seed {}")
        (app / "Example.g.cs").write_text("class Generated {}")
        (app / "Migration.cs").write_text("abstract class MyMigration : Microsoft.EntityFrameworkCore.Migrations.Migration {}")
        for args in (["init", "-q"], ["add", "."], ["-c", "user.name=Fixture", "-c", "user.email=t@example.org",
                                                    "commit", "-qm", "fixture"]):
            subprocess.run(["git", *args], cwd=self.root, check=True)
        self.rev = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=self.root, text=True).strip()

    @unittest.skipUnless(_dotnet10(), "requires .NET SDK 10")
    def test_adapter_compiles_and_seals_blinded_fixture(self):
        from unittest.mock import patch
        from analysis.persistence_graph import formal_adapter as adapter, formal_integrity as lock
        from analysis.persistence_graph import formal_evidence as evidence
        repo = "https://example.invalid/fixture/isolated"
        lock.git("remote", "add", "origin", repo, cwd=self.root)
        (self.root / "LICENSE").write_text("Fictional test input")
        (self.root / "EfCore.App/SecondPattern.cs").write_text(
            "using PersistenceGraph.Fixtures.EfCore.Domain;\n" +
            "".join(f"class W{i} {{ public void Add(SalesDbContext c, Customer x) "
                    "{ c.Customers.Add(x); c.SaveChanges(); } }\n" for i in (1, 2)))
        lock.git("add", ".", cwd=self.root)
        lock.git("-c", "user.name=Fixture", "-c", "user.email=t@example.org", "commit", "-qm", "pattern", cwd=self.root)
        rev = lock.git("rev-parse", "HEAD", cwd=self.root)
        lock.git("checkout", "--detach", "-q", rev, cwd=self.root)
        case = dict(code="B", repository=repo, expected_commit=rev, name="fictional", build_project=self.project)
        identity = dict(case="B", revision=rev, repository=repo, name=case["name"],
                        project=self.project, adapter="isolated-fixture")
        provenance = self.tmp / "provenance.json"
        lock.write(provenance, dict(owner="fixture", licence_path="LICENSE", licence="fixture",
                                    redistribution="fixture", licence_sha256=lock.sha(self.root / "LICENSE"),
                                    workflow_evidence="fixture"))
        screening = self.tmp / "screening.json"
        lock.write(screening, dict(revision=rev, reviewer="R01", appendix_c_accounted=True,
                                   exposures=[], date="2000-01-01"))
        prior, tip = [], None
        with patch.object(adapter, "admission", return_value=(identity, case)):
            for phase, extra in [("build", dict(provenance=str(provenance))),
                                 ("extract", dict(screening=str(screening))), ("draw", {})]:
                dest = self.tmp / phase
                request = self.tmp / (phase + ".json")
                lock.write(request, dict(bundle="fixture", review="fixture", permission="fixture",
                                         checkout=str(self.root), phase=phase, case="B", destination=str(dest),
                                         predecessors=prior, tip=tip, **extra))
                tip = adapter.run(request)
                prior.append(str(dest))
        lock.verify_chain(list(map(Path, prior)), identity, tip)
        packet = self.tmp / "draw"
        evidence.verify_packet(packet, self.tmp / "extract", "B")
        with self.assertRaises(ValueError):
            evidence.originals(self.tmp, packet, packet / "R01")
        (packet / "R01/predictions.json").write_text("{}")
        with self.assertRaises(ValueError):
            evidence.verify_packet(packet, self.tmp / "extract", "B")

    def test_failed_replay_stops_and_preserves_logs(self):
        out = self.tmp / "replay"
        data = record_replay(self.root, self.project, self.rev, out,
                             run=lambda *a, **kw: subprocess.CompletedProcess(a, 1, b"expected failure"))
        self.assertEqual(len(data["commands"]), 1)
        self.assertEqual(data["status"], "failure")
        with self.assertRaises(ValueError):
            verify_replay(out, self.project, self.rev)
        with self.assertRaises(FileExistsError):
            record_replay(self.root, self.project, self.rev, out, run=subprocess.run)
        (self.root / "dirty").touch()
        with self.assertRaises(ValueError):
            record_replay(self.root, self.project, self.rev, out, run=subprocess.run)

    @unittest.skipUnless(_dotnet10(), "requires .NET SDK 10")
    def test_compiled_frame_and_replay(self):
        out = self.tmp / "replay"
        data = record_replay(self.root, self.project, self.rev, out, run=subprocess.run)
        self.assertEqual(data["status"], "success", [p.read_text(errors="replace")[-500:] for p in out.glob("*.log")])
        self.assertEqual(len(verify_replay(out, self.project, self.rev)["commands"]), 5)
        saved = (out / "04.log").read_bytes()
        (out / "04.log").write_text("changed")
        with self.assertRaises(ValueError):
            verify_replay(out, self.project, self.rev)
        (out / "04.log").write_bytes(saved)
        folder, sidecar = self.tmp / "extraction", self.tmp / "compiled.json"
        cmd = ["dotnet", "run", "--project", str(ROOT / "src/PersistenceGraph.Cli"), "-c", "Release",
               "--", "extract", "--project", str(self.root / self.project), "--case", "synthetic",
               "--out", str(folder), "--documents", str(sidecar)]
        proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=300)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(len(list(folder.iterdir())), 14)
        prior = dict(path="EfCore.App/First.cs", who="fixture", when="2000-01-01", reason="fixture")

        def frame():
            return private_frame(self.root, folder, sidecar, revision=self.rev, exposures=[prior, prior],
                                 workflow_evidence=None, application_projects={"EfCore.App"},
                                 repository=dict(url="https://example.invalid/synthetic", owner="fixture",
                                                 licence="fixture", redistribution="fixture"))

        result = frame()
        self.assertEqual(result["provenance_status"], "RECORDED")
        from analysis.persistence_graph import formal_evidence, formal_scoring
        self.assertTrue(list(formal_scoring.predictions(result)))
        locks = formal_evidence.prediction_locks(result)
        census = formal_evidence.selection(result, locks, "A")
        self.assertEqual(len(census["paths"]), 2)
        plan = formal_evidence.selection(result, locks, "B")
        self.assertNotIn(prior["path"], plan["paths"])
        files = result["files"]
        self.assertEqual(len(files["Shared.cs"]["projects"]), 2)
        self.assertEqual(files["EfCore.App/First.cs"]["classes"], files["EfCore.App/Second.cs"]["classes"])
        for name, reason in [("Startup.cs", "startupSeeding"), ("Example.g.cs", "generated"),
                             ("Interface.cs", "interface"), ("Migration.cs", "migrations")]:
            self.assertIn(reason, files["EfCore.App/" + name]["exclusions"])
        self.assertEqual(files["Loose.cs"]["exclusions"], ["notCompiled"])
        self.assertEqual(result["census"]["handler_count"], 2)
        self.assertEqual(result["census"]["independent_subset_count"], 1)
        self.assertEqual(result["eligibility"], "PENDING_WORKFLOW_EVIDENCE")
        self.assertIn("Orders", result["mapped_names"])
        self.assertEqual(len(result["operations"]), 68)
        self.assertTrue(result["episodes"])
        self.assertTrue(files["EfCore.App/OrderWriter.cs"]["predicted_positive"])
        self.assertEqual(classify_cells(sampling_records(result))["known_examples_excluded"], [prior["path"]])
        from analysis.persistence_graph.review_lock import archive_inputs, prepare_selection, verify_lock
        from analysis.persistence_graph.protocol import compute_protocol_fingerprint
        sealed = archive_inputs(self.root, out, folder, sidecar, result, self.tmp / "locked",
                                compute_protocol_fingerprint(ROOT / "protocol"))
        package = prepare_selection(sealed["predictions"], self.rev, self.root, self.tmp / "packet",
                                    presentation_seed=23, median_minutes=None, budget_minutes=None)
        self.assertEqual(package["status"], "BLANK")
        verify_lock(*package["lock"], self.rev, "selection")
        original = sidecar.read_bytes()
        docs = json.loads(original)
        docs["Documents"].append(docs["Documents"][0])
        sidecar.write_text(json.dumps(docs))
        with self.assertRaises(ValueError):
            frame()
        docs["Documents"].pop()
        docs["Documents"][0]["Sha256"] = "0" * 64
        sidecar.write_text(json.dumps(docs))
        with self.assertRaises(ValueError):
            frame()
        sidecar.write_bytes(original)
        ops = folder / "operations.jsonl"
        ops.write_text(ops.read_text() + ops.read_text().splitlines()[0] + "\n")
        with self.assertRaises(ValueError):
            frame()

    def test_missing_and_malformed_protocol_fail_closed(self):
        for content in ("[]", "{", '{"status":"ready","researcher_approval":{"approved":"false"}}'):
            (self.tmp / "research-protocol.json").write_text(content)
            self.assertFalse(formal_execution_gate(self.tmp)["formal_execution_allowed"])

    def test_pinned_revisions_blocked_before_source_access(self):
        from analysis.persistence_graph.stage6_cases import DEFAULT_FORMAL_CASES, FormalExecutionBlocked
        for case in DEFAULT_FORMAL_CASES.values():
            with self.assertRaises(FormalExecutionBlocked):
                record_replay(self.root, self.project, case["expected_commit"], self.tmp / "new", run=subprocess.run)
        self.assertFalse((self.tmp / "new").exists())

    def test_maximum_without_backfill_or_global_rng_dependency(self):
        import random
        from analysis.persistence_graph.formal_sampling import FrameRecord
        records = [FrameRecord(f"src/File{i:03}.cs", i % 2 == 0, i % 4 < 2) for i in range(80)]
        state = random.getstate()
        draw = draw_jellyfin_sample(records, median_minutes=1)
        self.assertEqual(random.getstate(), state)
        self.assertEqual(len(set(draw.drawn_paths())), 60)
        self.assertEqual(draw.to_manifest()["forecast_minutes"], 60)
        self.assertTrue(all(c["inclusion_probability"] == .75 for c in draw.cells.values()))
        self.assertNotIn("total_timing_rows", draw.workload)
        with self.assertRaises(ValueError):
            draw_jellyfin_sample(records, median_minutes=1, budget_minutes=True)

    def test_zero_budget_cap_and_pending(self):
        from analysis.persistence_graph.formal_sampling import FrameRecord
        frame = [FrameRecord("A.cs", False, False)]
        self.assertIsNone(draw_jellyfin_sample(frame).cells["C4"]["inclusion_probability"])
        self.assertEqual(draw_jellyfin_sample(frame, median_minutes=901).total_drawn, 0)
        with self.assertRaises(ValueError):
            classify_cells([FrameRecord("A.cs", "false", False)])
