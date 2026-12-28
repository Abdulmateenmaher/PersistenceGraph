"""Stage 5C pilot inventory generation tests (Table C9).

Fixtures are deterministic synthetic MyMeetings-shaped checkouts plus minimal
Stage 1+2 extraction artifacts. Git provenance validation is skipped for the
synthetic fixtures (``skip_git_validation=True``); commit-mismatch and
dirty-checkout behavior is exercised against a real temporary git repository.
"""

import csv
import hashlib
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from analysis.persistence_graph.pilot_inventory import (
    INVENTORY_FILENAME,
    INVENTORY_MANIFEST_FILENAME,
    PilotInventoryError,
    build_pilot_inventory,
    load_inventory_records,
    normalize_inventory_path,
    strip_comments_and_strings,
    validate_inventory_data,
)
from analysis.persistence_graph.pilot_review import (
    classify_and_select,
    write_pilot_review_package,
)

EXPECTED_COMMIT = "91c8ef24b4cb6ef558c95d8267fa07d68c7059f8"


def _cleanup_tree(root: Path) -> None:
    shutil.rmtree(root, ignore_errors=True)


def _git(root: Path, *args: str) -> str:
    proc = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    return proc.stdout


def _git_init_and_commit(root: Path) -> None:
    _git(root, "init")
    _git(root, "config", "user.email", "test@example.com")
    _git(root, "config", "user.name", "Test")
    _git(root, "add", ".")
    _git(root, "commit", "-m", "fixture")


def _git_head(root: Path) -> str:
    return _git(root, "rev-parse", "HEAD").strip()


def _git_commit_fixture(root: Path, fixture: "SyntheticPilotFixture") -> str:
    """Commit the fixture checkout (extraction dir ignored), return HEAD.

    The extraction artifacts are deliberately not tracked: they are inputs
    supplied to the inventory generator, and rewriting them for the test must
    not make the source checkout dirty.
    """
    (root / ".gitignore").write_text("extraction/\nout/\n", encoding="utf-8")
    _git_init_and_commit(root)
    head = _git_head(root)
    fixture._write_extraction(commit=head)
    return head


def _write(root: Path, relative_path: str, text: str) -> None:
    path = root / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class SyntheticPilotFixture:
    """Deterministic synthetic checkout.

    16 eligible production files (7 context-referencing, 4 repository/service,
    5 negative), 3 excluded files (interface-only, migration, Startup.cs).
    """

    def __init__(self, root: Path, commit: str = EXPECTED_COMMIT) -> None:
        self.source_root = root / "src"
        self.extraction_dir = root / "extraction"
        self.contexts = ["MeetingsContext", "AdministrationContext"]
        self.g1 = [
            "src/Meetings/Infrastructure/MeetingsContext.cs",
            "src/Meetings/Infrastructure/EntityConfigurations.cs",
            "src/Administration/Infrastructure/AdministrationContext.cs",
            "src/Administration/Infrastructure/AdministrationEntityConfigurations.cs",
            "src/Meetings/Application/Repositories/MeetingsUnitOfWork.cs",
            "src/Meetings/Domain/Meetings/Meeting.cs",
            "src/Meetings/Infrastructure/Processing/MeetingsExecutionProcessor.cs",
        ]
        self.g2 = [
            "src/API/Application/UsersRepository.cs",
            "src/API/Domain/Users/UserService.cs",
            "src/Meetings/Application/Comments/CommentRepository.cs",
            "src/API/Infrastructure/SettingsService.cs",
        ]
        self.g3 = [
            "src/Meetings/Application/Comments/CommentReceiver.cs",
            "src/Meetings/Infrastructure/MeetingsModule.cs",
            "src/API/Infrastructure/SettingsProvider.cs",
            "src/Meetings/Domain/Meetings/MeetingGroup.cs",
            "src/API/Infrastructure/AppConfiguration.cs",
        ]
        excluded = {
            "src/Meetings/Domain/Meetings/IMeetingRepository.cs": "public interface IMeetingRepository { }\n",
            "src/Meetings/Infrastructure/Migrations/20261228_Init.cs": "public class Init : Migration\n{\n}\n",
            "src/API/Startup.cs": "public class Startup\n{\n    public void Configure() { }\n}\n",
        }
        self.declarations: dict[str, str] = {}
        for file_path in self.g1 + self.g2 + self.g3:
            class_name = Path(file_path).stem
            self.declarations[file_path] = f"TestProject.{class_name}"
        for file_path, class_name in self.declarations.items():
            uses_context = file_path in self.g1
            text = (
                "using Microsoft.EntityFrameworkCore;\n"
                f"public class {class_name}\n{{\n"
                + (
                    f"    public {class_name}(MeetingsContext context) {{ _context = context; }}\n"
                    "    private readonly MeetingsContext _context;\n"
                    "    public void M() => _context.Meetings.ToList();\n"
                    if uses_context
                    else "    public int Id { get; set; }\n"
                )
                + "}\n"
            )
            _write(self.source_root, file_path, text)
        for file_path, text in excluded.items():
            _write(self.source_root, file_path, text)
        self._write_extraction(commit=commit)

    def _write_extraction(self, commit: str) -> None:
        classes = [
            {
                "ClassId": f"TestProject|{symbol.rsplit('.', 1)[-1]}",
                "Symbol": symbol,
                "Project": "TestProject",
                "Declarations": [{"File": file_path, "Start": 1, "End": 10}],
            }
            for file_path, symbol in self.declarations.items()
        ]
        self.extraction_dir.mkdir(parents=True, exist_ok=True)
        (self.extraction_dir / "classes.jsonl").write_text(
            "".join(json.dumps(c) + "\n" for c in classes), encoding="utf-8"
        )
        (self.extraction_dir / "contexts.jsonl").write_text(
            "".join(json.dumps({"ContextId": f"TestProject|{c}", "Symbol": c}) + "\n" for c in self.contexts),
            encoding="utf-8",
        )
        manifest = {
            "GeneratedAtUtc": "2026-12-28T10:08:16.0000000Z",
            "Commit": commit,
            "Tool": "persistence-graph",
            "Notes": "",
            "Counts": {"classes": len(classes), "contexts": len(self.contexts), "compileErrors": 0},
            "RootProject": "TestProject.csproj",
        }
        (self.extraction_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    def declare(self, relative_path: str, symbol: str) -> None:
        """Append one Roslyn declaration record to classes.jsonl."""
        self.declarations[relative_path] = symbol
        self._write_extraction(commit=EXPECTED_COMMIT)


class PilotInventoryTestCase(unittest.TestCase):
    def _fixture(self, commit: str = EXPECTED_COMMIT) -> SyntheticPilotFixture:
        root = Path(tempfile.mkdtemp(prefix="pilot-inv-"))
        self.addCleanup(_cleanup_tree, root)
        return SyntheticPilotFixture(root, commit=commit)

    def _build(self, fixture: SyntheticPilotFixture, output_dir: Path | None = None, **kwargs) -> dict:
        output_dir = output_dir or fixture.source_root.parent / "out" / "inventory"
        return build_pilot_inventory(
            fixture.source_root,
            fixture.extraction_dir,
            output_dir,
            skip_git_validation=True,
            **kwargs,
        )

    def _records(self, output_dir: Path) -> list[dict]:
        return json.loads((output_dir / INVENTORY_FILENAME).read_text(encoding="utf-8"))

    def assertHasRecord(self, records: list[dict], relative_path: str, **flags) -> None:
        matches = [r for r in records if r["relative_path"] == relative_path]
        self.assertEqual(len(matches), 1, f"expected exactly one record for {relative_path}")
        for flag, value in flags.items():
            self.assertEqual(matches[0][flag], value, f"{relative_path}: {flag}")


class InventoryGenerationTests(PilotInventoryTestCase):
    def test_valid_generation_writes_inventory_and_manifest(self) -> None:
        fixture = self._fixture()
        output_dir = fixture.source_root.parent / "out" / "inventory"
        manifest = self._build(fixture, output_dir)
        self.assertTrue((output_dir / INVENTORY_FILENAME).is_file())
        self.assertTrue((output_dir / INVENTORY_MANIFEST_FILENAME).is_file())
        records = self._records(output_dir)
        self.assertEqual(len(records), 16)
        self.assertEqual(manifest["total_eligible_source_files"], 16)
        self.assertEqual(
            manifest["exclusion_counts"],
            {"migrations": 1, "noProductionClass": 1, "startupSeeding": 1},
        )
        self.assertEqual(manifest["verified_source_commit"], EXPECTED_COMMIT)
        self.assertEqual(manifest["expected_source_commit"], EXPECTED_COMMIT)
        self.assertTrue(manifest["extraction_commit_verified"])
        self.assertIn("git_validation", manifest)

    def test_records_use_genuine_json_booleans_and_fixed_key_order(self) -> None:
        fixture = self._fixture()
        output_dir = fixture.source_root.parent / "out" / "inventory"
        self._build(fixture, output_dir)
        text = (output_dir / INVENTORY_FILENAME).read_text(encoding="utf-8")
        self.assertIn('"has_context_reference": true', text)
        self.assertNotIn('"true"', text)
        self.assertNotIn('"false"', text)
        records = self._records(output_dir)
        for record in records:
            self.assertEqual(
                list(record.keys()),
                ["relative_path", "has_context_reference", "is_repository_or_service"],
            )
            self.assertIsInstance(record["has_context_reference"], bool)
            self.assertIsInstance(record["is_repository_or_service"], bool)

    def test_missing_source_root_rejected(self) -> None:
        fixture = self._fixture()
        with self.assertRaisesRegex(PilotInventoryError, "Pilot source root does not exist"):
            build_pilot_inventory(
                fixture.source_root.parent / "does-not-exist",
                fixture.extraction_dir,
                fixture.source_root.parent / "out",
                skip_git_validation=True,
            )

    def test_missing_extraction_directory_rejected(self) -> None:
        fixture = self._fixture()
        with self.assertRaisesRegex(PilotInventoryError, "Extraction directory does not exist"):
            build_pilot_inventory(
                fixture.source_root,
                fixture.source_root.parent / "no-such-dir",
                fixture.source_root.parent / "out",
                skip_git_validation=True,
            )

    def test_missing_extraction_artifacts_rejected(self) -> None:
        fixture = self._fixture()
        empty = fixture.source_root.parent / "empty-extraction"
        empty.mkdir()
        with self.assertRaisesRegex(PilotInventoryError, "Missing required extraction artifact 'manifest.json'"):
            build_pilot_inventory(fixture.source_root, empty, fixture.source_root.parent / "out", skip_git_validation=True)
        (empty / "manifest.json").write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(PilotInventoryError, "Missing required extraction artifact 'classes.jsonl'"):
            build_pilot_inventory(fixture.source_root, empty, fixture.source_root.parent / "out", skip_git_validation=True)

    def test_source_commit_mismatch_rejected(self) -> None:
        fixture = self._fixture()
        _git_init_and_commit(fixture.source_root.parent)
        with self.assertRaisesRegex(PilotInventoryError, "Source commit mismatch"):
            build_pilot_inventory(
                fixture.source_root,
                fixture.extraction_dir,
                fixture.source_root.parent / "out" / "inventory",
                expected_commit="9" * 40,
            )

    def test_dirty_checkout_rejected(self) -> None:
        fixture = self._fixture()
        root = fixture.source_root.parent
        head = _git_commit_fixture(root, fixture)
        # A modified tracked file makes the checkout dirty.
        _write(fixture.source_root, "src/Meetings/Domain/Meetings/Meeting.cs", "tampered\n")
        with self.assertRaisesRegex(PilotInventoryError, "local modifications"):
            build_pilot_inventory(
                fixture.source_root,
                fixture.extraction_dir,
                root / "out" / "inventory",
                expected_commit=head,
            )

    def test_git_validated_generation_succeeds(self) -> None:
        fixture = self._fixture()
        root = fixture.source_root.parent
        head = _git_commit_fixture(root, fixture)
        manifest = build_pilot_inventory(
            fixture.source_root,
            fixture.extraction_dir,
            root / "out" / "inventory",
            expected_commit=head,
        )
        self.assertEqual(manifest["git_validation"], "verified")
        self.assertEqual(manifest["verified_source_commit"], head)

    def test_extraction_commit_mismatch_rejected(self) -> None:
        fixture = self._fixture()
        fixture._write_extraction(commit="1" * 40)
        with self.assertRaisesRegex(PilotInventoryError, "Extraction manifest Commit"):
            self._build(fixture)

    def test_compile_error_extraction_rejected(self) -> None:
        fixture = self._fixture()
        manifest_path = fixture.extraction_dir / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["Counts"]["compileErrors"] = 3
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(PilotInventoryError, "compileErrors=3"):
            self._build(fixture)

    def test_incomplete_build_extraction_rejected(self) -> None:
        fixture = self._fixture()
        manifest_path = fixture.extraction_dir / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["Notes"] = "incompleteBuild: missing projects"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(PilotInventoryError, "incompleteBuild"):
            self._build(fixture)

    def test_nonempty_output_directory_rejected(self) -> None:
        fixture = self._fixture()
        output_dir = fixture.source_root.parent / "out" / "inventory"
        output_dir.mkdir(parents=True)
        (output_dir / "human-annotation.csv").write_text("keep", encoding="utf-8")
        with self.assertRaisesRegex(PilotInventoryError, "Output directory is not empty"):
            self._build(fixture, output_dir)
        self.assertEqual((output_dir / "human-annotation.csv").read_text(encoding="utf-8"), "keep")

    def test_extraction_manifest_sha256_recorded(self) -> None:
        fixture = self._fixture()
        manifest = self._build(fixture)
        actual = hashlib.sha256((fixture.extraction_dir / "manifest.json").read_bytes()).hexdigest()
        self.assertEqual(manifest["extraction_manifest_sha256"], actual)

    def test_declaration_outside_source_root_rejected(self) -> None:
        fixture = self._fixture()
        classes_path = fixture.extraction_dir / "classes.jsonl"
        lines = classes_path.read_text(encoding="utf-8").splitlines()
        record = json.loads(lines[0])
        record["Declarations"][0]["File"] = "../outside/Escape.cs"
        lines[0] = json.dumps(record)
        classes_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        with self.assertRaisesRegex(PilotInventoryError, "outside the source root"):
            self._build(fixture)

    def test_declaration_missing_from_checkout_rejected(self) -> None:
        fixture = self._fixture()
        classes_path = fixture.extraction_dir / "classes.jsonl"
        lines = classes_path.read_text(encoding="utf-8").splitlines()
        record = json.loads(lines[0])
        record["Declarations"][0]["File"] = "src/Ghost/Phantom.cs"
        lines[0] = json.dumps(record)
        classes_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        with self.assertRaisesRegex(PilotInventoryError, "does not exist under the"):
            self._build(fixture)

    def test_production_class_in_excluded_file_rejected(self) -> None:
        """Stale-artifact guard: ProductionClassScanner now enforces
        startupSeeding itself (researcher-approved 2026-12-28), so a genuine
        extraction never declares a class in Startup.cs/Program.cs. This test
        simulates a stale (pre-fix) or foreign artifact that does; the
        inventory must still refuse rather than silently accept an extraction
        that is inconsistent with the approved exclusions."""
        fixture = self._fixture()
        fixture.declare("src/API/Startup.cs", "TestProject.Startup")
        with self.assertRaisesRegex(PilotInventoryError, "startupSeeding"):
            self._build(fixture)


class GitProvenanceTests(unittest.TestCase):
    """git commit/cleanliness validation against a real temporary repository."""

    def setUp(self) -> None:
        root = Path(tempfile.mkdtemp(prefix="pilot-git-"))
        self.addCleanup(_cleanup_tree, root)
        self.repo = root / "repo"
        self.repo.mkdir()
        self._git("init")
        self._git("config", "user.email", "test@example.com")
        self._git("config", "user.name", "Test")
        (self.repo / "Readme.md").write_text("sample\n", encoding="utf-8")
        self._git("add", ".")
        self._git("commit", "-m", "init")
        self.head = self._git("rev-parse", "HEAD").strip()

    def _git(self, *args: str) -> str:
        proc = subprocess.run(["git", "-C", str(self.repo), *args], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return proc.stdout

    def test_matching_clean_commit_accepted(self) -> None:
        from analysis.persistence_graph.pilot_inventory import validate_source_checkout

        self.assertEqual(validate_source_checkout(self.repo, self.head), self.head)

    def test_commit_mismatch_rejected(self) -> None:
        from analysis.persistence_graph.pilot_inventory import validate_source_checkout

        with self.assertRaisesRegex(PilotInventoryError, "Source commit mismatch"):
            validate_source_checkout(self.repo, "9" * 40)

    def test_dirty_checkout_rejected(self) -> None:
        from analysis.persistence_graph.pilot_inventory import validate_source_checkout

        (self.repo / "Readme.md").write_text("modified\n", encoding="utf-8")
        with self.assertRaisesRegex(PilotInventoryError, "local modifications"):
            validate_source_checkout(self.repo, self.head)
        (self.repo / "Readme.md").write_text("sample\n", encoding="utf-8")
        (self.repo / "Untracked.cs").write_text("class Untracked { }\n", encoding="utf-8")
        with self.assertRaisesRegex(PilotInventoryError, "local modifications"):
            validate_source_checkout(self.repo, self.head)


class EligibilityTests(PilotInventoryTestCase):
    def test_interface_only_file_excluded_as_no_production_class(self) -> None:
        fixture = self._fixture()
        output_dir = fixture.source_root.parent / "out" / "inventory"
        self._build(fixture, output_dir)
        manifest = json.loads((output_dir / INVENTORY_MANIFEST_FILENAME).read_text(encoding="utf-8"))
        self.assertEqual(manifest["exclusion_counts"]["noProductionClass"], 1)
        eligibles = {r["relative_path"] for r in self._records(output_dir)}
        self.assertNotIn("src/Meetings/Domain/Meetings/IMeetingRepository.cs", eligibles)

    def test_startup_and_migrations_excluded(self) -> None:
        fixture = self._fixture()
        output_dir = fixture.source_root.parent / "out" / "inventory"
        manifest = self._build(fixture, output_dir)
        self.assertEqual(manifest["exclusion_counts"]["startupSeeding"], 1)
        self.assertEqual(manifest["exclusion_counts"]["migrations"], 1)
        eligibles = {r["relative_path"] for r in self._records(output_dir)}
        self.assertNotIn("src/API/Startup.cs", eligibles)
        self.assertNotIn("src/Meetings/Infrastructure/Migrations/20261228_Init.cs", eligibles)
        self.assertIn("src/Meetings/Domain/Meetings/MeetingGroup.cs", eligibles)

    def test_test_project_and_generated_files_excluded(self) -> None:
        fixture = self._fixture()
        _write(fixture.source_root, "tests/Meetings.Tests/Unit/MeetingTests.cs", "public class MeetingTests { }\n")
        _write(fixture.source_root, "tests/Meetings.Tests/Meetings.Tests.csproj", "<Project Sdk=\"Microsoft.NET.Sdk\"></Project>")
        _write(fixture.source_root, "src/API/Views/Generated.g.cs", "public class Generated { }\n")
        _write(fixture.source_root, "src/API/Views/View.Designer.cs", "public class ViewDesigner { }\n")
        _write(fixture.source_root, "src/API/Properties/AssemblyInfo.cs", "public class AssemblyInfo { }\n")
        output_dir = fixture.source_root.parent / "out" / "inventory"
        manifest = self._build(fixture, output_dir)
        self.assertEqual(manifest["exclusion_counts"]["testProject"], 1)
        self.assertEqual(manifest["exclusion_counts"]["generated"], 3)
        eligibles = {r["relative_path"] for r in self._records(output_dir)}
        self.assertNotIn("tests/Meetings.Tests/Unit/MeetingTests.cs", eligibles)
        self.assertNotIn("src/API/Views/Generated.g.cs", eligibles)
        self.assertNotIn("src/API/Views/View.Designer.cs", eligibles)
        self.assertNotIn("src/API/Properties/AssemblyInfo.cs", eligibles)

    def test_production_and_negative_files_both_eligible(self) -> None:
        fixture = self._fixture()
        output_dir = fixture.source_root.parent / "out" / "inventory"
        self._build(fixture, output_dir)
        records = self._records(output_dir)
        # A DbContext-referencing file and a plain negative file are both eligible.
        self.assertHasRecord(records, "src/Meetings/Infrastructure/MeetingsContext.cs", has_context_reference=True)
        self.assertHasRecord(records, "src/API/Infrastructure/AppConfiguration.cs", has_context_reference=False, is_repository_or_service=False)


class ClassificationTests(PilotInventoryTestCase):
    def test_context_reference_classification(self) -> None:
        fixture = self._fixture()
        output_dir = fixture.source_root.parent / "out" / "inventory"
        self._build(fixture, output_dir)
        records = self._records(output_dir)
        self.assertHasRecord(records, "src/Meetings/Infrastructure/MeetingsContext.cs", has_context_reference=True, is_repository_or_service=False)
        self.assertHasRecord(records, "src/Meetings/Domain/Meetings/Meeting.cs", has_context_reference=True)
        self.assertHasRecord(records, "src/API/Domain/Users/UserService.cs", has_context_reference=False, is_repository_or_service=True)

    def test_comments_and_strings_do_not_establish_context_reference(self) -> None:
        fixture = self._fixture()
        fixture.declare("src/Meetings/Domain/Meetings/Comment.cs", "TestProject.Comment")
        _write(
            fixture.source_root,
            "src/Meetings/Domain/Meetings/Comment.cs",
            "// MeetingsContext is discussed here\n"
            "/* and MeetingsContext here too */\n"
            "public class Comment\n{\n"
            '    private const string Hint = "MeetingsContext";\n'
            "    public int Id { get; set; }\n"
            "}\n",
        )
        output_dir = fixture.source_root.parent / "out" / "inventory"
        self._build(fixture, output_dir)
        self.assertHasRecord(
            self._records(output_dir), "src/Meetings/Domain/Meetings/Comment.cs", has_context_reference=False
        )

    def test_bare_ef_usings_do_not_establish_context_reference(self) -> None:
        fixture = self._fixture()
        fixture.declare("src/Meetings/Application/Search/MeetingSearch.cs", "TestProject.MeetingSearch")
        _write(
            fixture.source_root,
            "src/Meetings/Application/Search/MeetingSearch.cs",
            "using Microsoft.EntityFrameworkCore;\n"
            "public class MeetingSearch\n{\n"
            "    private readonly DbSet<Meeting> _meetings;\n"
            "    public int Count() => _meetings.Count();\n"
            "}\n",
        )
        output_dir = fixture.source_root.parent / "out" / "inventory"
        self._build(fixture, output_dir)
        self.assertHasRecord(
            self._records(output_dir), "src/Meetings/Application/Search/MeetingSearch.cs", has_context_reference=False
        )

    def test_using_alias_to_context_counts(self) -> None:
        fixture = self._fixture()
        fixture.declare("src/Meetings/Application/Repositories/Queries.cs", "TestProject.Queries")
        _write(
            fixture.source_root,
            "src/Meetings/Application/Repositories/Queries.cs",
            "using Ctx = Meetings.Infrastructure.MeetingsContext;\n"
            "public class Queries\n{\n"
            "    public int Count(Ctx context) => context.Meetings.Count();\n"
            "}\n",
        )
        output_dir = fixture.source_root.parent / "out" / "inventory"
        self._build(fixture, output_dir)
        self.assertHasRecord(
            self._records(output_dir), "src/Meetings/Application/Repositories/Queries.cs", has_context_reference=True
        )

    def test_qualified_and_global_context_names_count(self) -> None:
        fixture = self._fixture()
        fixture.declare("src/Meetings/Infrastructure/Processors/Processor.cs", "TestProject.Processor")
        _write(
            fixture.source_root,
            "src/Meetings/Infrastructure/Processors/Processor.cs",
            "public class Processor\n{\n"
            "    public int Load(Meetings.Infrastructure.MeetingsContext context) => 0;\n"
            "    public int Load2(global::Meetings.Infrastructure.AdministrationContext context) => 0;\n"
            "}\n",
        )
        output_dir = fixture.source_root.parent / "out" / "inventory"
        self._build(fixture, output_dir)
        self.assertHasRecord(
            self._records(output_dir), "src/Meetings/Infrastructure/Processors/Processor.cs", has_context_reference=True
        )

    def test_substring_names_do_not_count_as_whole_word(self) -> None:
        fixture = self._fixture()
        fixture.declare("src/Meetings/Domain/Meetings/MeetingsContextualPolicy.cs", "TestProject.MeetingsContextualPolicy")
        _write(
            fixture.source_root,
            "src/Meetings/Domain/Meetings/MeetingsContextualPolicy.cs",
            "public class MeetingsContextualPolicy\n{\n    public int Id { get; set; }\n}\n",
        )
        output_dir = fixture.source_root.parent / "out" / "inventory"
        self._build(fixture, output_dir)
        self.assertHasRecord(
            self._records(output_dir),
            "src/Meetings/Domain/Meetings/MeetingsContextualPolicy.cs",
            has_context_reference=False,
            is_repository_or_service=False,
        )

    def test_repository_and_service_classification(self) -> None:
        fixture = self._fixture()
        output_dir = fixture.source_root.parent / "out" / "inventory"
        self._build(fixture, output_dir)
        records = self._records(output_dir)
        self.assertHasRecord(records, "src/API/Application/UsersRepository.cs", is_repository_or_service=True)
        self.assertHasRecord(records, "src/API/Domain/Users/UserService.cs", is_repository_or_service=True)
        self.assertHasRecord(records, "src/Meetings/Application/Comments/CommentRepository.cs", is_repository_or_service=True)
        self.assertHasRecord(records, "src/API/Infrastructure/SettingsService.cs", is_repository_or_service=True)
        self.assertHasRecord(records, "src/Meetings/Domain/Meetings/MeetingGroup.cs", is_repository_or_service=False)

    def test_base_list_interface_reference_counts(self) -> None:
        fixture = self._fixture()
        fixture.declare("src/API/Application/UserQueryRepository.cs", "TestProject.UserQueryRepository")
        _write(
            fixture.source_root,
            "src/API/Application/UserQueryRepository.cs",
            "public class UserQueryRepository : IUsersRepository, IUserService\n{\n    public int Id { get; set; }\n}\n",
        )
        output_dir = fixture.source_root.parent / "out" / "inventory"
        self._build(fixture, output_dir)
        self.assertHasRecord(
            self._records(output_dir), "src/API/Application/UserQueryRepository.cs", is_repository_or_service=True
        )

    def test_multiple_classes_and_partial_classes_one_row_per_file(self) -> None:
        fixture = self._fixture()
        fixture.declare("src/API/Application/MultiHolder.cs", "TestProject.MultiHolder")
        _write(fixture.source_root, "src/API/Application/MultiHolder.cs", "public class UsersRepository { }\npublic class PlainHelper { }\n")
        fixture.declare("src/API/Application/OrderRepoPart1.cs", "TestProject.OrderRepoPart1")
        fixture.declare("src/API/Application/OrderRepoPart2.cs", "TestProject.OrderRepoPart2")
        _write(fixture.source_root, "src/API/Application/OrderRepoPart1.cs", "public partial class OrderRepository { }\n")
        _write(fixture.source_root, "src/API/Application/OrderRepoPart2.cs", "public partial class OrderRepository { }\n")
        output_dir = fixture.source_root.parent / "out" / "inventory"
        self._build(fixture, output_dir)
        records = self._records(output_dir)
        self.assertHasRecord(records, "src/API/Application/MultiHolder.cs", is_repository_or_service=True)
        self.assertHasRecord(records, "src/API/Application/OrderRepoPart1.cs", is_repository_or_service=True)
        self.assertHasRecord(records, "src/API/Application/OrderRepoPart2.cs", is_repository_or_service=True)

    def test_nested_class_inherits_file_row(self) -> None:
        fixture = self._fixture()
        fixture.declare("src/API/Application/Holder.cs", "TestProject.Holder")
        _write(fixture.source_root, "src/API/Application/Holder.cs", "public class Holder\n{\n    public class UserService { }\n}\n")
        output_dir = fixture.source_root.parent / "out" / "inventory"
        self._build(fixture, output_dir)
        self.assertHasRecord(self._records(output_dir), "src/API/Application/Holder.cs", is_repository_or_service=True)


class GroupSelectionTests(PilotInventoryTestCase):
    def _groups(self, records: list[dict]) -> dict[int, list[str]]:
        validated = validate_inventory_data(records)
        rows, selected = classify_and_select(validated)
        groups: dict[int, list[str]] = {1: [], 2: [], 3: []}
        for row in rows:
            groups[row["group"]].append(row["relative_path"])
        return groups

    def test_group_precedence_and_mutual_exclusivity(self) -> None:
        fixture = self._fixture()
        output_dir = fixture.source_root.parent / "out" / "inventory"
        self._build(fixture, output_dir)
        groups = self._groups(self._records(output_dir))
        expected_g1 = {
            "src/Administration/Infrastructure/AdministrationContext.cs",
            "src/Administration/Infrastructure/AdministrationEntityConfigurations.cs",
            "src/Meetings/Application/Repositories/MeetingsUnitOfWork.cs",
            "src/Meetings/Domain/Meetings/Meeting.cs",
            "src/Meetings/Infrastructure/EntityConfigurations.cs",
            "src/Meetings/Infrastructure/MeetingsContext.cs",
            "src/Meetings/Infrastructure/Processing/MeetingsExecutionProcessor.cs",
        }
        self.assertEqual(set(groups[1]), expected_g1)
        g1, g2, g3 = set(groups[1]), set(groups[2]), set(groups[3])
        self.assertFalse(g1 & g2)
        self.assertFalse(g1 & g3)
        self.assertFalse(g2 & g3)
        for paths in groups.values():
            self.assertEqual(paths, sorted(paths))

    def test_group2_is_other_repository_or_service_not_in_group1(self) -> None:
        fixture = self._fixture()
        output_dir = fixture.source_root.parent / "out" / "inventory"
        self._build(fixture, output_dir)
        groups = self._groups(self._records(output_dir))
        self.assertEqual(
            set(groups[2]),
            {
                "src/API/Application/UsersRepository.cs",
                "src/API/Domain/Users/UserService.cs",
                "src/Meetings/Application/Comments/CommentRepository.cs",
                "src/API/Infrastructure/SettingsService.cs",
            },
        )
        self.assertNotIn("src/Meetings/Infrastructure/MeetingsContext.cs", groups[2])

    def test_group3_contains_genuinely_negative_files(self) -> None:
        fixture = self._fixture()
        output_dir = fixture.source_root.parent / "out" / "inventory"
        self._build(fixture, output_dir)
        records = self._records(output_dir)
        groups = self._groups(records)
        expected_g3 = {
            "src/API/Infrastructure/AppConfiguration.cs",
            "src/API/Infrastructure/SettingsProvider.cs",
            "src/Meetings/Application/Comments/CommentReceiver.cs",
            "src/Meetings/Domain/Meetings/MeetingGroup.cs",
            "src/Meetings/Infrastructure/MeetingsModule.cs",
        }
        self.assertEqual(set(groups[3]), expected_g3)
        for path in groups[3]:
            record = next(r for r in records if r["relative_path"] == path)
            self.assertFalse(record["has_context_reference"], path)
            self.assertFalse(record["is_repository_or_service"], path)

    def test_group_counts_in_manifest(self) -> None:
        fixture = self._fixture()
        output_dir = fixture.source_root.parent / "out" / "inventory"
        manifest = self._build(fixture, output_dir)
        self.assertEqual(manifest["group_counts_available"], {"1": 7, "2": 4, "3": 5})
        self.assertEqual(manifest["group_counts_selected"], {"1": 4, "2": 4, "3": 4})
        self.assertEqual(sum(manifest["group_counts_selected"].values()), 12)
        self.assertEqual(manifest["max_selected_files"], 12)
        self.assertEqual(manifest["per_group_limit"], 4)

    def test_fewer_than_four_files_per_group_reported(self) -> None:
        root = Path(tempfile.mkdtemp(prefix="pilot-inv-small-"))
        self.addCleanup(_cleanup_tree, root)
        fixture = SyntheticPilotFixture(root)
        # Keep only two negative files eligible: drop all G1/G2 files and the
        # remaining negatives beyond two, so every group has fewer than four.
        keep = {"src/Meetings/Domain/Meetings/MeetingGroup.cs", "src/API/Infrastructure/AppConfiguration.cs"}
        for file_path in fixture.g1 + fixture.g2 + [p for p in fixture.g3 if p not in keep]:
            (fixture.source_root / file_path).unlink()
        fixture.declarations = {p: s for p, s in fixture.declarations.items() if p in keep}
        fixture._write_extraction(commit=EXPECTED_COMMIT)
        output_dir = fixture.source_root.parent / "out" / "inventory"
        manifest = build_pilot_inventory(
            fixture.source_root, fixture.extraction_dir, output_dir, skip_git_validation=True
        )
        self.assertEqual(manifest["group_counts_available"], {"1": 0, "2": 0, "3": 2})
        self.assertEqual(manifest["group_counts_selected"], {"1": 0, "2": 0, "3": 2})
        # No silent backfill: empty groups stay empty and no file is duplicated.
        rows, selected = classify_and_select(load_inventory_records(output_dir / INVENTORY_FILENAME))
        self.assertEqual(len(rows), 2)
        self.assertEqual(len(selected), 2)
        self.assertEqual({row["relative_path"] for row in selected}, keep)
        self.assertEqual(sum(1 for row in rows if row["group"] == 1), 0)
        self.assertEqual(sum(1 for row in rows if row["group"] == 2), 0)

    def test_maximum_twelve_selected_files(self) -> None:
        fixture = self._fixture()
        # Push Group 1 far beyond the per-group cap.
        extra_declarations = []
        for i in range(1, 6):
            relative_path = f"src/Meetings/Infrastructure/Extra{i}.cs"
            fixture.declare(relative_path, f"TestProject.Extra{i}")
            _write(
                fixture.source_root,
                relative_path,
                f"public class Extra{i}\n{{\n    public MeetingsContext _context;\n}}\n",
            )
        output_dir = fixture.source_root.parent / "out" / "inventory"
        manifest = self._build(fixture, output_dir)
        self.assertEqual(manifest["group_counts_available"]["1"], 12)
        self.assertEqual(manifest["group_counts_selected"], {"1": 4, "2": 4, "3": 4})
        rows, selected = classify_and_select(load_inventory_records(output_dir / INVENTORY_FILENAME))
        self.assertEqual(len(selected), 12)
        groups = [row["group"] for row in selected]
        self.assertEqual(groups.count(1), 4)
        self.assertEqual(groups.count(2), 4)
        self.assertEqual(groups.count(3), 4)


class InventorySchemaTests(unittest.TestCase):
    def _record(self, **overrides) -> dict:
        record = {
            "relative_path": "src/Example/ExampleRepository.cs",
            "has_context_reference": True,
            "is_repository_or_service": True,
        }
        record.update(overrides)
        return record

    def test_valid_record_accepted(self) -> None:
        records = validate_inventory_data([self._record()])
        self.assertEqual(records[0].relative_path, "src/Example/ExampleRepository.cs")
        self.assertIs(records[0].has_context_reference, True)

    def test_missing_field_rejected(self) -> None:
        record = self._record()
        del record["has_context_reference"]
        with self.assertRaisesRegex(PilotInventoryError, "missing required field"):
            validate_inventory_data([record])

    def test_unknown_field_rejected(self) -> None:
        with self.assertRaisesRegex(PilotInventoryError, "unknown field"):
            validate_inventory_data([self._record(extra="x")])

    def test_string_boolean_rejected(self) -> None:
        with self.assertRaisesRegex(PilotInventoryError, "must be a JSON boolean"):
            validate_inventory_data([self._record(has_context_reference="true")])
        with self.assertRaisesRegex(PilotInventoryError, "must be a JSON boolean"):
            validate_inventory_data([self._record(is_repository_or_service=1)])
        with self.assertRaisesRegex(PilotInventoryError, "must be a JSON boolean"):
            validate_inventory_data([self._record(has_context_reference=None)])

    def test_non_object_and_non_list_payloads_rejected(self) -> None:
        with self.assertRaisesRegex(PilotInventoryError, "must be a list"):
            validate_inventory_data({"relative_path": "a.cs"})
        with self.assertRaisesRegex(PilotInventoryError, "must be a JSON object"):
            validate_inventory_data(["src/a.cs"])

    def test_duplicate_normalized_paths_rejected(self) -> None:
        with self.assertRaisesRegex(PilotInventoryError, "duplicate normalized"):
            validate_inventory_data(
                [self._record(relative_path="src/a/b.cs"), self._record(relative_path="src\\a\\b.cs")]
            )

    def test_unsafe_paths_rejected(self) -> None:
        for bad in ("../escape.cs", "src/../../escape.cs", "/abs/path.cs", "C:\\abs\\path.cs", "", "src//a.cs", "./a.cs", "src/a\x00.cs"):
            with self.assertRaisesRegex(PilotInventoryError, "relative_path"):
                validate_inventory_data([self._record(relative_path=bad)])

    def test_non_cs_path_rejected(self) -> None:
        with self.assertRaisesRegex(PilotInventoryError, r"\*\.cs"):
            validate_inventory_data([self._record(relative_path="src/a.txt")])

    def test_load_inventory_records_reads_file(self) -> None:
        root = Path(tempfile.mkdtemp(prefix="pilot-schema-"))
        self.addCleanup(_cleanup_tree, root)
        path = root / "inv.json"
        path.write_text(json.dumps([self._record()]), encoding="utf-8")
        self.assertEqual(len(load_inventory_records(path)), 1)

    def test_load_inventory_records_missing_file_rejected(self) -> None:
        with self.assertRaisesRegex(PilotInventoryError, "Inventory JSON not found"):
            load_inventory_records(Path("no-such-file.json"))

    def test_load_inventory_records_invalid_json_rejected(self) -> None:
        root = Path(tempfile.mkdtemp(prefix="pilot-schema-"))
        self.addCleanup(_cleanup_tree, root)
        path = root / "bad.json"
        path.write_text("{not json", encoding="utf-8")
        with self.assertRaisesRegex(PilotInventoryError, "not valid JSON"):
            load_inventory_records(path)

    def test_normalize_inventory_path_backslash_normalization(self) -> None:
        self.assertEqual(normalize_inventory_path("src\\a\\B.cs"), "src/a/B.cs")


class DeterminismTests(PilotInventoryTestCase):
    def test_repeated_execution_produces_identical_deterministic_content(self) -> None:
        fixture = self._fixture()
        out1 = fixture.source_root.parent / "out" / "inv1"
        out2 = fixture.source_root.parent / "out" / "inv2"
        manifest1 = self._build(fixture, out1)
        manifest2 = self._build(fixture, out2)
        self.assertEqual((out1 / INVENTORY_FILENAME).read_bytes(), (out2 / INVENTORY_FILENAME).read_bytes())
        self.assertEqual(manifest1["inventory_sha256"], manifest2["inventory_sha256"])
        self.assertEqual(
            manifest1["manifest_deterministic_sha256"], manifest2["manifest_deterministic_sha256"]
        )
        m1 = json.loads((out1 / INVENTORY_MANIFEST_FILENAME).read_text(encoding="utf-8"))
        m2 = json.loads((out2 / INVENTORY_MANIFEST_FILENAME).read_text(encoding="utf-8"))
        self.assertIn("generated_at_utc", m1)
        m1.pop("generated_at_utc")
        m2.pop("generated_at_utc")
        self.assertEqual(m1, m2)

    def test_records_sorted_in_ordinal_order(self) -> None:
        fixture = self._fixture()
        output_dir = fixture.source_root.parent / "out" / "inventory"
        self._build(fixture, output_dir)
        paths = [r["relative_path"] for r in self._records(output_dir)]
        self.assertEqual(paths, sorted(paths))


class EndToEndInventoryToReviewTests(PilotInventoryTestCase):
    def test_inventory_feeds_prepare_pilot_review(self) -> None:
        fixture = self._fixture()
        inventory_dir = fixture.source_root.parent / "out" / "inventory"
        manifest = self._build(fixture, inventory_dir)
        inventory_path = inventory_dir / INVENTORY_FILENAME
        records = load_inventory_records(inventory_path)
        review_dir = fixture.source_root.parent / "out" / "manual-review"
        review_manifest = write_pilot_review_package(records, review_dir, source_commit=manifest["verified_source_commit"])
        expected_files = {
            "pilot-file-inventory.csv",
            "pilot-selected-files.csv",
            "pilot-review-form.csv",
            "pilot-timing-form.csv",
            "pilot-annotation-guide.md",
            "pilot-review-instructions.md",
            "pilot-sampling-manifest.json",
        }
        self.assertEqual({p.name for p in review_dir.iterdir()}, expected_files)
        # Group counts flowed through unchanged.
        sampling = json.loads((review_dir / "pilot-sampling-manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(sampling["selected_group_counts"], manifest["group_counts_selected"])

    def test_review_form_human_fields_strictly_blank(self) -> None:
        fixture = self._fixture()
        inventory_dir = fixture.source_root.parent / "out" / "inventory"
        self._build(fixture, inventory_dir)
        review_dir = fixture.source_root.parent / "out" / "manual-review"
        write_pilot_review_package(load_inventory_records(inventory_dir / INVENTORY_FILENAME), review_dir)
        with (review_dir / "pilot-review-form.csv").open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        self.assertTrue(rows)
        for row in rows:
            self.assertTrue(row["file_id"])
            self.assertTrue(row["relative_path"])
            for field in (
                "class_or_record",
                "method",
                "source_line",
                "source_span",
                "context",
                "mapped_entity",
                "operation_family",
                "read_evidence",
                "explicit_write_evidence",
                "tracked_modification_evidence",
                "unsupported_operation_evidence",
                "unresolved_evidence",
                "explicit_negative_file",
                "reviewer_notes",
                "review_date",
            ):
                self.assertEqual(row[field], "", f"{row['relative_path']}: {field} must be blank")

    def test_timing_form_human_fields_strictly_blank(self) -> None:
        fixture = self._fixture()
        inventory_dir = fixture.source_root.parent / "out" / "inventory"
        self._build(fixture, inventory_dir)
        review_dir = fixture.source_root.parent / "out" / "manual-review"
        write_pilot_review_package(load_inventory_records(inventory_dir / INVENTORY_FILENAME), review_dir)
        with (review_dir / "pilot-timing-form.csv").open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        self.assertTrue(rows)
        for row in rows:
            self.assertTrue(row["file_id"])
            for field in (
                "start_time",
                "finish_time",
                "paused_minutes",
                "active_review_minutes",
                "identified_operations",
                "negative_file_indicator",
                "reviewer_notes",
            ):
                self.assertEqual(row[field], "", f"{row['file_id']}: {field} must be blank")

    def test_review_package_refuses_overwrite(self) -> None:
        fixture = self._fixture()
        inventory_dir = fixture.source_root.parent / "out" / "inventory"
        self._build(fixture, inventory_dir)
        records = load_inventory_records(inventory_dir / INVENTORY_FILENAME)
        review_dir = fixture.source_root.parent / "out" / "manual-review"
        write_pilot_review_package(records, review_dir)
        annotated = review_dir / "pilot-review-form.csv"
        annotated.write_text(annotated.read_text(encoding="utf-8") + "\n# human work\n", encoding="utf-8")
        with self.assertRaisesRegex(FileExistsError, "Refusing to overwrite existing files"):
            write_pilot_review_package(records, review_dir)
        self.assertIn("# human work", annotated.read_text(encoding="utf-8"))


class AttachDocumentationConsistencyTests(unittest.TestCase):
    """Attach/AttachRange must never be listed as explicit writes (Table C6)."""

    def test_protocol_json_lists_no_attach_signatures(self) -> None:
        payload = json.loads(Path("protocol/extraction-signatures.json").read_text(encoding="utf-8"))
        self.assertIn("attach_note", payload)
        self.assertIn("no write", payload["attach_note"])
        joined = " ".join(payload["explicit_writes"] + payload["explicit_state"]).lower()
        self.assertNotIn("attach", joined)

    def test_annotation_documentation_corrected(self) -> None:
        text = Path("docs/how-to-complete-pilot-review.md").read_text(encoding="utf-8")
        self.assertIn("supplies no write", text)
        # The old erroneous signature list must be gone.
        self.assertNotIn("`Attach`, `AttachRange`", text)
        self.assertNotIn("`AttachRange`,", text)

    def test_generated_annotation_guide_carries_correction(self) -> None:
        text = Path("analysis/persistence_graph/pilot_review.py").read_text(encoding="utf-8")
        self.assertIn("Attach`/`AttachRange` alone supplies", text)

    def test_extractor_fixture_agrees_attach_is_not_a_write(self) -> None:
        text = Path("tests/Fixtures/EfCore/EfCore.App/OrderWriter.cs").read_text(encoding="utf-8")
        self.assertIn(".Attach(", text)


class StripCommentsAndStringsTests(unittest.TestCase):
    def test_line_and_block_comments_removed(self) -> None:
        stripped = strip_comments_and_strings("// MeetingsContext\nint a; /* MeetingsContext */\nint b;\n")
        self.assertNotIn("MeetingsContext", stripped)
        self.assertIn("int a;", stripped)
        self.assertIn("int b;", stripped)

    def test_string_and_char_literals_removed(self) -> None:
        stripped = strip_comments_and_strings('var s = "MeetingsContext";\nvar c = \'x\';\n')
        self.assertNotIn("MeetingsContext", stripped)
        self.assertIn("var s =", stripped)

    def test_verbatim_and_interpolated_literals_removed(self) -> None:
        stripped = strip_comments_and_strings('var v = @"MeetingsContext ""x""";\nvar i = $"MeetingsContext {y}";\n')
        self.assertNotIn("MeetingsContext", stripped)

    def test_code_and_newlines_preserved(self) -> None:
        stripped = strip_comments_and_strings("int a; // note\nint b;\n")
        lines = stripped.splitlines()
        self.assertEqual(lines[0].strip(), "int a;")
        self.assertEqual(lines[1].strip(), "int b;")


if __name__ == "__main__":
    unittest.main()
