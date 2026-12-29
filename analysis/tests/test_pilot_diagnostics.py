"""Unit tests for Stage 5B/5C pilot scientific diagnostics.

CSV fixtures use the *actual* C# exporter schemas:
  accesses-{E,T}.csv   Rule,ClassId,ContextId,EntityId
  writers-{E,T}.csv    Rule,ContextId,EntityId,WriterClassId,SupportingOperationIds
"""

from __future__ import annotations

import csv
import io
import json
import tempfile
import unittest
from pathlib import Path

from analysis.persistence_graph.pilot_diagnostics import (
    ACCESS_COLUMNS,
    WRITER_COLUMNS,
    analyze_extraction_dir,
    reconstruct_writer_inventory,
    verify_repository_example,
    verify_writer_inventory,
    write_diagnostic_reports,
)

ACCESS_HEADER = ["Rule", "ClassId", "ContextId", "EntityId"]
WRITER_HEADER = ["Rule", "ContextId", "EntityId", "WriterClassId", "SupportingOperationIds"]


def _render_csv(header: list[str], rows: list[list], newline: str = "\n") -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator=newline)
    writer.writerow(header)
    for row in rows:
        writer.writerow(row)
    return buf.getvalue()


def _write_csv(
    path: Path,
    header: list[str],
    rows: list[list],
    *,
    bom: bool = False,
    newline: str = "\n",
) -> None:
    prefix = "\ufeff" if bom else ""
    path.write_bytes((prefix + _render_csv(header, rows, newline)).encode("utf-8"))


def _access_rows(rule: str, pairs: list[tuple[str, str, str]]) -> list[list]:
    return [[rule, cls, ctx, ent] for (cls, ctx, ent) in pairs]


def _writer_rows(rule: str, rows: list[tuple[str, str, str, list[str]]] | list[tuple[str, str, str]]) -> list[list]:
    out: list[list] = []
    for row in rows:
        cls, ctx, ent = row[0], row[1], row[2]
        op_ids = row[3] if len(row) > 3 else []
        out.append([rule, ctx, ent, cls, ";".join(op_ids)])
    return out


def _write_jsonl(path: Path, records: list[dict]) -> None:
    path.write_text(
        "".join(json.dumps(r) + "\n" for r in records),
        encoding="utf-8",
    )


def _create_extraction_fixture(
    root: Path,
    *,
    entities: list[dict],
    operations: list[dict],
    accesses_e: list[tuple[str, str, str]],
    accesses_t: list[tuple[str, str, str]],
    writers_e: list[tuple],
    writers_t: list[tuple],
) -> None:
    root.mkdir(parents=True, exist_ok=True)
    _write_jsonl(root / "entities.jsonl", entities)
    _write_jsonl(root / "operations.jsonl", operations)
    _write_csv(root / "accesses-E.csv", ACCESS_HEADER, _access_rows("E", accesses_e))
    _write_csv(root / "accesses-T.csv", ACCESS_HEADER, _access_rows("T", accesses_t))
    _write_csv(root / "writers-E.csv", WRITER_HEADER, _writer_rows("E", writers_e))
    _write_csv(root / "writers-T.csv", WRITER_HEADER, _writer_rows("T", writers_t))


def _simple_entities(*entity_ids: str) -> list[dict]:
    return [{"ContextId": eid.split("|", 1)[0], "EntityId": eid} for eid in entity_ids]


class TestPilotDiagnosticsSchema(unittest.TestCase):
    def test_valid_rule_e_writer_csv(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ext = Path(tmp) / "extraction"
            _create_extraction_fixture(
                ext,
                entities=_simple_entities("CtxA|Entity1"),
                operations=[
                    {"OperationId": "op-0001", "ClassId": "Repo1", "EntityId": "CtxA|Entity1", "Category": "WriteA", "SupportStatus": "Supported"},
                ],
                accesses_e=[("Repo1", "CtxA", "CtxA|Entity1")],
                accesses_t=[("Repo1", "CtxA", "CtxA|Entity1")],
                writers_e=[("Repo1", "CtxA", "CtxA|Entity1", ["op-0001"])],
                writers_t=[("Repo1", "CtxA", "CtxA|Entity1", ["op-0001"])],
            )
            summary = analyze_extraction_dir(ext)
            self.assertEqual(summary["writers_e_count"], 1)
            self.assertEqual(summary["total_write_a_sites"], 1)

    def test_valid_rule_t_writer_csv_with_tracked_write(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ext = Path(tmp) / "extraction"
            _create_extraction_fixture(
                ext,
                entities=_simple_entities("CtxA|Entity1"),
                operations=[
                    {"OperationId": "op-0001", "ClassId": "Repo1", "EntityId": "CtxA|Entity1", "Category": "WriteA", "SupportStatus": "Supported"},
                    {"OperationId": "op-0002", "ClassId": "Repo1", "EntityId": "CtxA|Entity1", "Category": "WriteB", "SupportStatus": "Supported"},
                ],
                accesses_e=[("Repo1", "CtxA", "CtxA|Entity1")],
                accesses_t=[("Repo1", "CtxA", "CtxA|Entity1")],
                writers_e=[("Repo1", "CtxA", "CtxA|Entity1", ["op-0001"])],
                writers_t=[("Repo1", "CtxA", "CtxA|Entity1", ["op-0001", "op-0002"])],
            )
            summary = analyze_extraction_dir(ext)
            self.assertEqual(summary["writers_e_count"], 1)
            self.assertEqual(summary["writers_t_count"], 1)
            self.assertEqual(summary["total_write_b_sites"], 1)
            inv = summary["writer_inventory_verification"]
            self.assertTrue(inv["csv_and_reconstruction_match_e"])
            self.assertTrue(inv["csv_and_reconstruction_match_t"])

    def test_valid_access_inventories(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ext = Path(tmp) / "extraction"
            _create_extraction_fixture(
                ext,
                entities=_simple_entities("CtxA|E1", "CtxA|E2"),
                operations=[],
                accesses_e=[("R1", "CtxA", "CtxA|E1"), ("R2", "CtxA", "CtxA|E1")],
                accesses_t=[("R1", "CtxA", "CtxA|E1"), ("R2", "CtxA", "CtxA|E1"), ("R1", "CtxA", "CtxA|E2")],
                writers_e=[],
                writers_t=[],
            )
            summary = analyze_extraction_dir(ext)
            self.assertEqual(summary["shared_access_pairs"], 1)
            self.assertEqual(summary["total_mapped_entities"], 2)

    def test_five_column_writer_relationships(self) -> None:
        """The writer CSV must be read by header, tolerating a reordered 5-column shape."""
        with tempfile.TemporaryDirectory() as tmp:
            ext = Path(tmp) / "extraction"
            ext.mkdir(parents=True)
            _write_jsonl(ext / "entities.jsonl", _simple_entities("CtxA|Entity1"))
            _write_jsonl(ext / "operations.jsonl", [
                {"OperationId": "op-1", "ClassId": "Repo1", "EntityId": "CtxA|Entity1", "Category": "WriteA", "SupportStatus": "Supported"},
            ])
            _write_csv(ext / "accesses-E.csv", ACCESS_HEADER, _access_rows("E", [("Repo1", "CtxA", "CtxA|Entity1")]))
            _write_csv(ext / "accesses-T.csv", ACCESS_HEADER, _access_rows("T", [("Repo1", "CtxA", "CtxA|Entity1")]))
            # Reordered writer columns, still all five present.
            reordered = ["SupportingOperationIds", "Rule", "WriterClassId", "EntityId", "ContextId"]
            _write_csv(ext / "writers-E.csv", reordered, [["op-1", "E", "Repo1", "CtxA|Entity1", "CtxA"]])
            _write_csv(ext / "writers-T.csv", reordered, [["op-1", "T", "Repo1", "CtxA|Entity1", "CtxA"]])
            summary = analyze_extraction_dir(ext)
            self.assertEqual(summary["writers_e_count"], 1)
            self.assertEqual(summary["writers_t_count"], 1)

    def test_multiple_supporting_operation_ids(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ext = Path(tmp) / "extraction"
            _create_extraction_fixture(
                ext,
                entities=_simple_entities("CtxA|Entity1"),
                operations=[
                    {"OperationId": "op-1", "ClassId": "Repo1", "EntityId": "CtxA|Entity1", "Category": "WriteA", "SupportStatus": "Supported"},
                    {"OperationId": "op-2", "ClassId": "Repo1", "EntityId": "CtxA|Entity1", "Category": "WriteA", "SupportStatus": "Supported"},
                ],
                accesses_e=[("Repo1", "CtxA", "CtxA|Entity1")],
                accesses_t=[("Repo1", "CtxA", "CtxA|Entity1")],
                writers_e=[("Repo1", "CtxA", "CtxA|Entity1", ["op-1", "op-2"])],
                writers_t=[("Repo1", "CtxA", "CtxA|Entity1", ["op-1", "op-2"])],
            )
            summary = analyze_extraction_dir(ext)
            rows = {r["entity_id"]: r for r in summary["entity_rows"]}
            self.assertEqual(rows["CtxA|Entity1"]["writer_operation_ids_t"], "op-1;op-2")

    def test_duplicate_writer_relationships_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ext = Path(tmp) / "extraction"
            _create_extraction_fixture(
                ext,
                entities=_simple_entities("CtxA|Entity1"),
                operations=[],
                accesses_e=[("Repo1", "CtxA", "CtxA|Entity1")],
                accesses_t=[("Repo1", "CtxA", "CtxA|Entity1")],
                writers_e=[("Repo1", "CtxA", "CtxA|Entity1", []), ("Repo1", "CtxA", "CtxA|Entity1", [])],
                writers_t=[],
            )
            with self.assertRaises(Exception):
                analyze_extraction_dir(ext)

    def test_identical_entity_names_in_different_contexts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ext = Path(tmp) / "extraction"
            _create_extraction_fixture(
                ext,
                entities=_simple_entities("CtxA|Order", "CtxB|Order"),
                operations=[],
                accesses_e=[("R1", "CtxA", "CtxA|Order"), ("R2", "CtxB", "CtxB|Order")],
                accesses_t=[("R1", "CtxA", "CtxA|Order"), ("R2", "CtxB", "CtxB|Order")],
                writers_e=[("W1", "CtxA", "CtxA|Order", []), ("W2", "CtxB", "CtxB|Order", [])],
                writers_t=[("W1", "CtxA", "CtxA|Order", []), ("W2", "CtxB", "CtxB|Order", [])],
            )
            summary = analyze_extraction_dir(ext)
            self.assertEqual(summary["total_mapped_entities"], 2)
            # Same entity type in two contexts must not collapse into a shared write.
            self.assertEqual(summary["shared_write_pairs_t"], 0)
            self.assertTrue(summary["q_layer_empty"])

    def test_reordered_csv_columns_access(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ext = Path(tmp) / "extraction"
            ext.mkdir(parents=True)
            _write_jsonl(ext / "entities.jsonl", _simple_entities("CtxA|E1"))
            _write_jsonl(ext / "operations.jsonl", [])
            _write_csv(ext / "accesses-E.csv", ["EntityId", "Rule", "ContextId", "ClassId"],
                       [["CtxA|E1", "E", "CtxA", "R1"]])
            _write_csv(ext / "accesses-T.csv", ["EntityId", "Rule", "ContextId", "ClassId"],
                       [["CtxA|E1", "T", "CtxA", "R1"]])
            _write_csv(ext / "writers-E.csv", WRITER_HEADER, [])
            _write_csv(ext / "writers-T.csv", WRITER_HEADER, [])
            summary = analyze_extraction_dir(ext)
            self.assertEqual(summary["shared_access_pairs"], 0)

    def test_utf8_bom(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ext = Path(tmp) / "extraction"
            ext.mkdir(parents=True)
            _write_jsonl(ext / "entities.jsonl", _simple_entities("CtxA|E1"))
            _write_jsonl(ext / "operations.jsonl", [])
            _write_csv(ext / "accesses-E.csv", ACCESS_HEADER, _access_rows("E", [("R1", "CtxA", "CtxA|E1")]), bom=True)
            _write_csv(ext / "accesses-T.csv", ACCESS_HEADER, _access_rows("T", [("R1", "CtxA", "CtxA|E1")]), bom=True)
            _write_csv(ext / "writers-E.csv", WRITER_HEADER, [], bom=True)
            _write_csv(ext / "writers-T.csv", WRITER_HEADER, [], bom=True)
            summary = analyze_extraction_dir(ext)
            self.assertEqual(summary["total_mapped_entities"], 1)

    def test_crlf_line_endings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ext = Path(tmp) / "extraction"
            ext.mkdir(parents=True)
            _write_jsonl(ext / "entities.jsonl", _simple_entities("CtxA|E1"))
            _write_jsonl(ext / "operations.jsonl", [])
            _write_csv(ext / "accesses-E.csv", ACCESS_HEADER, _access_rows("E", [("R1", "CtxA", "CtxA|E1")]), newline="\r\n")
            _write_csv(ext / "accesses-T.csv", ACCESS_HEADER, _access_rows("T", [("R1", "CtxA", "CtxA|E1")]), newline="\r\n")
            _write_csv(ext / "writers-E.csv", WRITER_HEADER, [], newline="\r\n")
            _write_csv(ext / "writers-T.csv", WRITER_HEADER, [], newline="\r\n")
            summary = analyze_extraction_dir(ext)
            self.assertEqual(summary["total_mapped_entities"], 1)

    def test_empty_valid_inventories(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ext = Path(tmp) / "extraction"
            _create_extraction_fixture(
                ext,
                entities=_simple_entities("CtxA|E1"),
                operations=[],
                accesses_e=[],
                accesses_t=[],
                writers_e=[],
                writers_t=[],
            )
            summary = analyze_extraction_dir(ext)
            self.assertEqual(summary["writers_e_count"], 0)
            self.assertEqual(summary["writers_t_count"], 0)
            self.assertEqual(summary["shared_write_pairs_t"], 0)
            self.assertTrue(summary["q_layer_empty"])

    def test_missing_required_headers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ext = Path(tmp) / "extraction"
            ext.mkdir(parents=True)
            _write_jsonl(ext / "entities.jsonl", _simple_entities("CtxA|E1"))
            _write_jsonl(ext / "operations.jsonl", [])
            # Writer file missing the SupportingOperationIds column.
            _write_csv(ext / "accesses-E.csv", ACCESS_HEADER, [])
            _write_csv(ext / "accesses-T.csv", ACCESS_HEADER, [])
            _write_csv(ext / "writers-E.csv", ["Rule", "ContextId", "EntityId", "WriterClassId"], [])
            _write_csv(ext / "writers-T.csv", WRITER_HEADER, [])
            with self.assertRaises(Exception):
                analyze_extraction_dir(ext)

    def test_empty_class_identifiers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ext = Path(tmp) / "extraction"
            ext.mkdir(parents=True)
            _write_jsonl(ext / "entities.jsonl", _simple_entities("CtxA|E1"))
            _write_jsonl(ext / "operations.jsonl", [])
            _write_csv(ext / "accesses-E.csv", ACCESS_HEADER, _access_rows("E", [("", "CtxA", "CtxA|E1")]))
            _write_csv(ext / "accesses-T.csv", ACCESS_HEADER, [])
            _write_csv(ext / "writers-E.csv", WRITER_HEADER, [])
            _write_csv(ext / "writers-T.csv", WRITER_HEADER, [])
            with self.assertRaises(Exception) as ctx:
                analyze_extraction_dir(ext)
            self.assertIn("ClassId", str(ctx.exception))

    def test_empty_entity_identifiers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ext = Path(tmp) / "extraction"
            ext.mkdir(parents=True)
            _write_jsonl(ext / "entities.jsonl", _simple_entities("CtxA|E1"))
            _write_jsonl(ext / "operations.jsonl", [])
            _write_csv(ext / "accesses-E.csv", ACCESS_HEADER, _access_rows("E", [("R1", "CtxA", "")]))
            _write_csv(ext / "accesses-T.csv", ACCESS_HEADER, [])
            _write_csv(ext / "writers-E.csv", WRITER_HEADER, [])
            _write_csv(ext / "writers-T.csv", WRITER_HEADER, [])
            with self.assertRaises(Exception) as ctx:
                analyze_extraction_dir(ext)
            self.assertIn("EntityId", str(ctx.exception))

    def test_incorrect_rule_values(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ext = Path(tmp) / "extraction"
            ext.mkdir(parents=True)
            _write_jsonl(ext / "entities.jsonl", _simple_entities("CtxA|E1"))
            _write_jsonl(ext / "operations.jsonl", [])
            _write_csv(ext / "accesses-E.csv", ACCESS_HEADER, _access_rows("X", [("R1", "CtxA", "CtxA|E1")]))
            _write_csv(ext / "accesses-T.csv", ACCESS_HEADER, [])
            _write_csv(ext / "writers-E.csv", WRITER_HEADER, [])
            _write_csv(ext / "writers-T.csv", WRITER_HEADER, [])
            with self.assertRaises(Exception) as ctx:
                analyze_extraction_dir(ext)
            self.assertIn("rule", str(ctx.exception))

    def test_malformed_rows_extra_fields(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ext = Path(tmp) / "extraction"
            ext.mkdir(parents=True)
            _write_jsonl(ext / "entities.jsonl", _simple_entities("CtxA|E1"))
            _write_jsonl(ext / "operations.jsonl", [])
            _write_csv(ext / "accesses-E.csv", ACCESS_HEADER, [["E", "R1", "CtxA", "CtxA|E1", "EXTRA"]])
            _write_csv(ext / "accesses-T.csv", ACCESS_HEADER, [])
            _write_csv(ext / "writers-E.csv", WRITER_HEADER, [])
            _write_csv(ext / "writers-T.csv", WRITER_HEADER, [])
            with self.assertRaises(Exception) as ctx:
                analyze_extraction_dir(ext)
            self.assertIn("malformed", str(ctx.exception).lower())

    def test_unknown_context_references(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ext = Path(tmp) / "extraction"
            ext.mkdir(parents=True)
            # Entity declared without a ContextId field, so its context is unknown.
            _write_jsonl(ext / "entities.jsonl", [{"EntityId": "CtxZ|E9"}])
            _write_jsonl(ext / "operations.jsonl", [])
            _write_csv(ext / "accesses-E.csv", ACCESS_HEADER, _access_rows("E", [("R1", "CtxZ", "CtxZ|E9")]))
            _write_csv(ext / "accesses-T.csv", ACCESS_HEADER, [])
            _write_csv(ext / "writers-E.csv", WRITER_HEADER, [])
            _write_csv(ext / "writers-T.csv", WRITER_HEADER, [])
            with self.assertRaises(Exception) as ctx:
                analyze_extraction_dir(ext)
            self.assertIn("ContextId", str(ctx.exception))

    def test_quoted_field_values(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ext = Path(tmp) / "extraction"
            ext.mkdir(parents=True)
            _write_jsonl(ext / "entities.jsonl", _simple_entities("CtxA|E1"))
            _write_jsonl(ext / "operations.jsonl", [
                {"OperationId": "op-1", "ClassId": "Repo1", "EntityId": "CtxA|E1", "Category": "WriteA", "SupportStatus": "Supported"},
            ])
            # Quoted values with an embedded comma must be parsed as one field.
            _write_csv(ext / "accesses-E.csv", ACCESS_HEADER, _access_rows("E", [("Repo1", "CtxA", "CtxA|E1")]))
            _write_csv(ext / "accesses-T.csv", ACCESS_HEADER, _access_rows("T", [("Repo1", "CtxA", "CtxA|E1")]))
            _write_csv(ext / "writers-E.csv", WRITER_HEADER, [["E", "CtxA", "CtxA|E1", "Repo,1", "op-1"]])
            _write_csv(ext / "writers-T.csv", WRITER_HEADER, [["T", "CtxA", "CtxA|E1", "Repo,1", "op-1"]])
            summary = analyze_extraction_dir(ext)
            self.assertEqual(summary["writers_e_count"], 1)
            rows = {r["entity_id"]: r for r in summary["entity_rows"]}
            self.assertEqual(rows["CtxA|E1"]["writers_t"], "Repo,1")

    def test_invalid_operation_references(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ext = Path(tmp) / "extraction"
            ext.mkdir(parents=True)
            _write_jsonl(ext / "entities.jsonl", _simple_entities("CtxA|E1"))
            _write_jsonl(ext / "operations.jsonl", [])
            _write_csv(ext / "accesses-E.csv", ACCESS_HEADER, [])
            _write_csv(ext / "accesses-T.csv", ACCESS_HEADER, [])
            _write_csv(ext / "writers-E.csv", WRITER_HEADER, [["E", "CtxA", "CtxA|E1", "Repo1", "op-does-not-exist"]])
            _write_csv(ext / "writers-T.csv", WRITER_HEADER, [])
            with self.assertRaises(Exception) as ctx:
                analyze_extraction_dir(ext)
            self.assertIn("OperationId", str(ctx.exception))

    def test_duplicate_headers_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ext = Path(tmp) / "extraction"
            ext.mkdir(parents=True)
            _write_jsonl(ext / "entities.jsonl", _simple_entities("CtxA|E1"))
            _write_jsonl(ext / "operations.jsonl", [])
            _write_csv(ext / "accesses-E.csv", ACCESS_HEADER, [])
            _write_csv(ext / "accesses-T.csv", ACCESS_HEADER, [])
            _write_csv(ext / "writers-E.csv", ["Rule", "ContextId", "EntityId", "WriterClassId", "EntityId"], [])
            _write_csv(ext / "writers-T.csv", WRITER_HEADER, [])
            with self.assertRaises(Exception) as ctx:
                analyze_extraction_dir(ext)
            self.assertIn("duplicate", str(ctx.exception).lower())

    def test_inconsistent_entity_to_context_mapping(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ext = Path(tmp) / "extraction"
            ext.mkdir(parents=True)
            _write_jsonl(ext / "entities.jsonl", _simple_entities("CtxA|E1"))
            _write_jsonl(ext / "operations.jsonl", [])
            # accesses-E says CtxA|E1 belongs to CtxA, accesses-T says CtxB (prefix mismatch).
            _write_csv(ext / "accesses-E.csv", ACCESS_HEADER, _access_rows("E", [("R1", "CtxA", "CtxA|E1")]))
            _write_csv(ext / "accesses-T.csv", ACCESS_HEADER, _access_rows("T", [("R1", "CtxB", "CtxB|E1")]))
            _write_csv(ext / "writers-E.csv", WRITER_HEADER, [])
            _write_csv(ext / "writers-T.csv", WRITER_HEADER, [])
            with self.assertRaises(Exception) as ctx:
                analyze_extraction_dir(ext)
            self.assertIn("ContextId", str(ctx.exception))

    def test_compatibility_with_existing_extraction_outputs(self) -> None:
        """End-to-end: generated persistence exports feed straight into the diagnostics module."""
        with tempfile.TemporaryDirectory() as tmp:
            ext = Path(tmp) / "extraction"
            _create_extraction_fixture(
                ext,
                entities=_simple_entities("CtxA|Entity1", "CtxA|Entity2"),
                operations=[
                    {"OperationId": "op-0001", "ClassId": "Repo1", "EntityId": "CtxA|Entity1", "Category": "WriteA", "SupportStatus": "Supported"},
                    {"OperationId": "op-0002", "ClassId": "Repo1", "EntityId": "CtxA|Entity1", "Category": "WriteA", "SupportStatus": "Supported"},
                    {"OperationId": "op-0003", "ClassId": "Reader1", "EntityId": "CtxA|Entity1", "Category": "Read", "SupportStatus": "Supported"},
                    {"OperationId": "op-0004", "ClassId": "Reader2", "EntityId": "CtxA|Entity2", "Category": "Read", "SupportStatus": "Supported"},
                ],
                accesses_e=[("Repo1", "CtxA", "CtxA|Entity1"), ("Reader1", "CtxA", "CtxA|Entity1")],
                accesses_t=[("Repo1", "CtxA", "CtxA|Entity1"), ("Reader1", "CtxA", "CtxA|Entity1"), ("Reader2", "CtxA", "CtxA|Entity2")],
                writers_e=[("Repo1", "CtxA", "CtxA|Entity1", ["op-0001", "op-0002"])],
                writers_t=[("Repo1", "CtxA", "CtxA|Entity1", ["op-0001", "op-0002"])],
            )
            out = Path(tmp) / "diagnostics"
            write_diagnostic_reports(ext, out, run_id="schema-compat-test", protocol_dir=Path("protocol"))
            for name in [
                "entity-writer-inventory.csv",
                "entity-access-summary.csv",
                "shared-write-diagnostics.json",
                "pilot-scientific-diagnostics.md",
                "pilot-execution-summary.md",
                "tracked-write-diagnostics.md",
                "repository-example-verification.md",
                "protocol-readiness-checklist.md",
                "diagnostic-manifest.json",
            ]:
                self.assertTrue((out / name).is_file(), f"Missing {name}")
            # The writer inventory CSV preserves supporting operation ids.
            with (out / "entity-writer-inventory.csv").open(encoding="utf-8", newline="") as f:
                rows = {r["entity_id"]: r for r in csv.DictReader(f)}
            self.assertEqual(rows["CtxA|Entity1"]["writer_operation_ids_t"], "op-0001;op-0002")


class TestWriterInventoryReconstruction(unittest.TestCase):
    def test_reconstruct_writer_inventory_from_operations(self) -> None:
        ops = [
            {"OperationId": "op-1", "ClassId": "W1", "EntityId": "CtxA|E1", "Category": "WriteA", "SupportStatus": "Supported"},
            {"OperationId": "op-2", "ClassId": "W1", "EntityId": "CtxA|E1", "Category": "WriteA", "SupportStatus": "Supported"},
            {"OperationId": "op-3", "ClassId": "W2", "EntityId": "CtxA|E1", "Category": "WriteB", "SupportStatus": "Supported"},
            {"OperationId": "op-4", "ClassId": "W2", "EntityId": "CtxA|E1", "Category": "Read", "SupportStatus": "Supported"},
            {"OperationId": "op-5", "ClassId": "W3", "EntityId": "CtxA|E2", "Category": "WriteA", "SupportStatus": "Unsupported"},
        ]
        reconstructed = reconstruct_writer_inventory(ops)
        e = {(r.writer_class_id, r.entity_id) for r in reconstructed if r.rule == "E"}
        t = {(r.writer_class_id, r.entity_id) for r in reconstructed if r.rule == "T"}
        self.assertIn(("W1", "CtxA|E1"), e)
        self.assertIn(("W2", "CtxA|E1"), t)
        # Unsupported writes and reads are excluded; Rule E excludes WriteB.
        self.assertNotIn(("W2", "CtxA|E1"), e)
        self.assertNotIn(("W3", "CtxA|E2"), t)
        self.assertNotIn(("W2", "CtxA|E1"), {(r.writer_class_id, r.entity_id) for r in reconstructed if r.rule == "E"})

    def test_verify_writer_inventory_metrics_and_q_layer(self) -> None:
        ops = [
            {"OperationId": "op-1", "ClassId": "W1", "EntityId": "CtxA|E1", "Category": "WriteA", "SupportStatus": "Supported"},
            {"OperationId": "op-2", "ClassId": "W2", "EntityId": "CtxA|E1", "Category": "WriteA", "SupportStatus": "Supported"},
        ]
        writers_e = [
            type("R", (), {"rule": "E", "writer_class_id": "W1", "entity_id": "CtxA|E1", "line_no": 2})(),
            type("R", (), {"rule": "E", "writer_class_id": "W2", "entity_id": "CtxA|E1", "line_no": 3})(),
        ]
        writers_t = list(writers_e)
        inv = verify_writer_inventory(writers_e, writers_t, ops)
        self.assertEqual(inv["distinct_mapped_entities"], 1)
        self.assertEqual(inv["distinct_writer_classes"], 2)
        self.assertEqual(inv["distinct_writer_relationships"], 2)
        self.assertEqual(inv["entities_with_multiple_writers"], 1)
        self.assertEqual(inv["shared_write_class_pairs"], 1)
        self.assertEqual(inv["raw_q_layer_total_weight"], 1.0)
        self.assertFalse(inv["raw_q_layer_empty"])
        self.assertTrue(inv["csv_and_reconstruction_match_e"])

    def test_verify_writer_inventory_empty_q(self) -> None:
        ops = [
            {"OperationId": "op-1", "ClassId": "W1", "EntityId": "CtxA|E1", "Category": "WriteA", "SupportStatus": "Supported"},
            {"OperationId": "op-2", "ClassId": "W2", "EntityId": "CtxA|E2", "Category": "WriteA", "SupportStatus": "Supported"},
        ]
        writers_e = [
            type("R", (), {"rule": "E", "writer_class_id": "W1", "entity_id": "CtxA|E1", "line_no": 2})(),
            type("R", (), {"rule": "E", "writer_class_id": "W2", "entity_id": "CtxA|E2", "line_no": 3})(),
        ]
        inv = verify_writer_inventory(writers_e, list(writers_e), ops)
        self.assertEqual(inv["shared_write_class_pairs"], 0)
        self.assertTrue(inv["raw_q_layer_empty"])
        self.assertEqual(inv["raw_q_layer_total_weight"], 0.0)


class TestPilotDiagnosticsBehaviour(unittest.TestCase):
    def test_empty_shared_write_layer_and_single_writers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ext = Path(tmp) / "extraction"
            _create_extraction_fixture(
                ext,
                entities=_simple_entities("CtxA|Entity1", "CtxA|Entity2"),
                operations=[
                    {"OperationId": "op-1", "ClassId": "Repo1", "EntityId": "CtxA|Entity1", "Category": "Read", "SupportStatus": "Supported"},
                    {"OperationId": "op-2", "ClassId": "Repo1", "EntityId": "CtxA|Entity1", "Category": "WriteA", "SupportStatus": "Supported"},
                    {"OperationId": "op-3", "ClassId": "Repo1", "EntityId": "CtxA|Entity1", "Category": "WriteA", "SupportStatus": "Supported"},
                ],
                accesses_e=[("Reader1", "CtxA", "CtxA|Entity1"), ("Repo1", "CtxA", "CtxA|Entity1")],
                accesses_t=[("Reader1", "CtxA", "CtxA|Entity1"), ("Repo1", "CtxA", "CtxA|Entity1")],
                writers_e=[("Repo1", "CtxA", "CtxA|Entity1", ["op-2"])],
                writers_t=[("Repo1", "CtxA", "CtxA|Entity1", ["op-2", "op-3"])],
            )
            summary = analyze_extraction_dir(ext)
            self.assertEqual(summary["total_mapped_entities"], 2)
            self.assertEqual(summary["entities_no_identified_access"], 1)
            self.assertEqual(summary["entities_single_writer"], 1)
            self.assertEqual(summary["entities_multiple_writers"], 0)
            self.assertEqual(summary["total_write_a_sites"], 2)
            self.assertEqual(summary["total_write_b_sites"], 0)
            self.assertEqual(summary["rule_e_vs_t_writer_diff"], 0)
            self.assertEqual(summary["shared_write_pairs_t"], 0)
            self.assertTrue(summary["q_layer_empty"])

    def test_multiple_writers_produce_shared_write_pairs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ext = Path(tmp) / "extraction"
            _create_extraction_fixture(
                ext,
                entities=_simple_entities("CtxA|Order"),
                operations=[
                    {"OperationId": "op-1", "ClassId": "WriterA", "EntityId": "CtxA|Order", "Category": "WriteA", "SupportStatus": "Supported"},
                    {"OperationId": "op-2", "ClassId": "WriterB", "EntityId": "CtxA|Order", "Category": "WriteA", "SupportStatus": "Supported"},
                ],
                accesses_e=[("WriterA", "CtxA", "CtxA|Order"), ("WriterB", "CtxA", "CtxA|Order")],
                accesses_t=[("WriterA", "CtxA", "CtxA|Order"), ("WriterB", "CtxA", "CtxA|Order")],
                writers_e=[("WriterA", "CtxA", "CtxA|Order", ["op-1"]), ("WriterB", "CtxA", "CtxA|Order", ["op-2"])],
                writers_t=[("WriterA", "CtxA", "CtxA|Order", ["op-1"]), ("WriterB", "CtxA", "CtxA|Order", ["op-2"])],
            )
            summary = analyze_extraction_dir(ext)
            self.assertEqual(summary["entities_multiple_writers"], 1)
            self.assertEqual(summary["shared_write_pairs_t"], 1)
            self.assertFalse(summary["q_layer_empty"])

    def test_missing_artifacts_and_malformed_jsonl_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                analyze_extraction_dir(Path(tmp) / "missing")

            ext = Path(tmp) / "bad"
            _create_extraction_fixture(
                ext,
                entities=[],
                operations=[],
                accesses_e=[],
                accesses_t=[],
                writers_e=[],
                writers_t=[],
            )
            (ext / "entities.jsonl").write_text("{not valid json\n", encoding="utf-8")
            with self.assertRaises(Exception):
                analyze_extraction_dir(ext)

    def test_duplicate_entity_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ext = Path(tmp) / "dup"
            _create_extraction_fixture(
                ext,
                entities=[{"ContextId": "Ctx", "EntityId": "Ctx|E"}, {"ContextId": "Ctx", "EntityId": "Ctx|E"}],
                operations=[],
                accesses_e=[],
                accesses_t=[],
                writers_e=[],
                writers_t=[],
            )
            with self.assertRaises(Exception):
                analyze_extraction_dir(ext)

    def test_verify_repository_example_dedup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ext = Path(tmp) / "extraction"
            _create_extraction_fixture(
                ext,
                entities=_simple_entities("CtxA|Entity1"),
                operations=[
                    {"OperationId": "op-0018", "ClassId": "Repo1", "EntityId": "CtxA|Entity1", "Category": "WriteA", "SupportStatus": "Supported", "File": "MeetingMemberCommentLikeRepository.cs", "Line": 23},
                    {"OperationId": "op-0020", "ClassId": "Repo1", "EntityId": "CtxA|Entity1", "Category": "WriteA", "SupportStatus": "Supported", "File": "MeetingMemberCommentLikeRepository.cs", "Line": 54},
                ],
                accesses_e=[("Repo1", "CtxA", "CtxA|Entity1")],
                accesses_t=[("Repo1", "CtxA", "CtxA|Entity1")],
                writers_e=[("Repo1", "CtxA", "CtxA|Entity1", ["op-0018", "op-0020"])],
                writers_t=[("Repo1", "CtxA", "CtxA|Entity1", ["op-0018", "op-0020"])],
            )
            example = verify_repository_example(ext)
            self.assertTrue(example["found"])
            self.assertEqual(example["operation_site_count"], 2)
            with (ext / "operations.jsonl").open("a", encoding="utf-8") as handle:
                handle.write(json.dumps({"OperationId": "op-0019", "ClassId": "Repo1",
                                         "Category": "Read", "File": "MeetingMemberCommentLikeRepository.cs"}) + "\n")
            example = verify_repository_example(ext)
            self.assertEqual(example["operation_site_count"], 3)
            self.assertEqual(example["explicit_write_site_count"], 2)
            self.assertEqual(example["writer_relationships_e"], 1)
            self.assertTrue(example["deduplicated_to_single_writer"])

    def test_write_diagnostic_reports_and_refuse_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ext = Path(tmp) / "extraction"
            out = Path(tmp) / "diagnostics"
            _create_extraction_fixture(
                ext,
                entities=_simple_entities("CtxA|E1"),
                operations=[{"OperationId": "op-1", "ClassId": "R", "EntityId": "CtxA|E1", "Category": "Read", "SupportStatus": "Supported"}],
                accesses_e=[("R", "CtxA", "CtxA|E1")],
                accesses_t=[("R", "CtxA", "CtxA|E1")],
                writers_e=[],
                writers_t=[],
            )
            write_diagnostic_reports(ext, out, run_id="test-run")
            for name in [
                "entity-writer-inventory.csv",
                "entity-access-summary.csv",
                "shared-write-diagnostics.json",
                "pilot-scientific-diagnostics.md",
                "pilot-execution-summary.md",
                "tracked-write-diagnostics.md",
                "repository-example-verification.md",
                "protocol-readiness-checklist.md",
                "diagnostic-manifest.json",
            ]:
                self.assertTrue((out / name).is_file(), f"Missing {name}")

            with self.assertRaises(FileExistsError):
                write_diagnostic_reports(ext, out, run_id="test-run")


if __name__ == "__main__":
    unittest.main()
