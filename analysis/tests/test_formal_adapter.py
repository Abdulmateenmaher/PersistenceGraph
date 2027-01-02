"""No registration, case checkout or human inputs. Only isolated fictional fixtures."""
import copy
import csv
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from analysis.persistence_graph import (
    formal_adapter as adapter, formal_evidence as ev, formal_integrity as lock,
    formal_scoring as score, stage7_inputs as fx,
)
from analysis.persistence_graph.stage6_cases import DEFAULT_FORMAL_CASES, FormalExecutionBlocked


def synthetic_results(code):
    data = fx.fixture({})
    inputs, reads, labels, refs, preds, paths, negatives = fx.load_fixture(data, {})
    metrics = score.audit(paths, refs, preds, negatives, data["possible_files"], {}, data["selection"]["selection"])
    graphs, _, _ = score.graphs_for(inputs)
    records = {k: score.graph_record(inputs.class_ids, v) for k, v in graphs.items()}
    history = []
    for slot in score.slots(code):
        row = score.attempt(slot, fx.REVISION, records[adapter._config(slot)], "fixture")
        for k in ("started", "finished", "duration_ns"):
            row.pop(k)
        history.append(row)
    selected = score.first_success(history, code, fx.REVISION, records, "fixture")
    result = score.evaluate(inputs, reads, labels, refs, negatives, metrics, selected,
                            {"case": code, "revision": fx.REVISION, "synthetic": True, "framework": "fixture"})
    result["history"] = history
    return result, records


class AdapterTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_closed_registration_and_case_guards(self):
        self.assertFalse(lock.TRUSTED_ADAPTERS)
        for case in DEFAULT_FORMAL_CASES.values():
            with self.assertRaises(FormalExecutionBlocked):
                score.attempt({}, case["expected_commit"], {}, "")
        with self.assertRaises((ValueError, FileNotFoundError)):
            lock.verify_authority(self.root, self.root / "none")
        with patch.object(lock, "verify_authority", return_value=({}, {"A": {}})):
            with self.assertRaises(FormalExecutionBlocked):
                lock.admission(self.root, None, self.root / "unsigned", "A")
            with self.assertRaises(ValueError):
                lock.admission(self.root, None, self.root / "unsigned", "X")

    def test_evidence_integrity(self):
        out = self.root / "chain"
        with lock.publish(out, "build", {"fixture": True}, None):
            lock.write(out / "data", {"k": 1})
        tip = lock.sha(out / "stage.json")
        def check():
            lock.verify_chain([out], {"fixture": True}, tip)
        check()
        for name in ("../alias", "a//b", "x:stream", "CON", "a\\b"):
            with self.assertRaises(ValueError):
                lock.child(out, name)
        with self.assertRaises(FileExistsError):
            with lock.publish(out, "build", {}, None):
                pass
        with self.assertRaises(ValueError):
            lock.verify_chain([out], {"fixture": True}, "wrong")
        original = out / "data"
        os.link(original, out / "alias")
        with self.assertRaises(ValueError):
            check()
        (out / "alias").unlink()
        lock.write(out / "extra", b'{"a":1,"a":2}')
        with self.assertRaises(ValueError):
            lock.read(out / "extra")
        with self.assertRaises(ValueError):
            check()
        (out / "extra").unlink()
        original.write_bytes(b'{}')
        with self.assertRaises(ValueError):
            check()

    def test_failed_phase_retained(self):
        folder = self.root / "interrupted"
        with self.assertRaises(RuntimeError):
            with lock.publish(folder, "build", {}, None):
                lock.write(folder / "log", b"failure")
                raise RuntimeError("fixture")
        self.assertEqual(lock.read(folder / "stage.json")["status"], "failure")
        with self.assertRaises(ValueError):
            lock.verify_chain([folder], {}, lock.sha(folder / "stage.json"))

    def test_frame_locks_and_precedence(self):
        files = {f"App/Class{i}.cs": dict(eligible=True, predicted_positive=bool(i % 2),
                 keyword_hit=bool((i//2) % 2), known_example=i == 0, sha256=str(i),
                 predictions={"T": [str(i)]} if i % 2 else {}) for i in range(86)}
        frame = dict(files=files, hashes={}, revision=fx.REVISION)
        locks = ev.prediction_locks(frame)
        result = ev.selection(frame, locks, "B")
        self.assertEqual(result, ev.selection(frame, locks, "B"))
        self.assertEqual(len(result["paths"]), 60)
        self.assertEqual(result["design"]["nonempty_cells_k"], 4)
        self.assertNotIn("App/Class0.cs", result["population"])
        self.assertEqual(result["planned_minute_ratio"], [353843*60, 120000])
        with self.assertRaises(ValueError):
            ev.selection(frame, {}, "B")
        for r in files.values():
            r["known_example"] = True
        with self.assertRaisesRegex(ValueError, "zero cells"):
            ev.selection(frame, locks, "B")

    def test_indirect_negative_and_uncertainty(self):
        site = score.accuracy.Site("ref", "a.cs", "1:1-1:5", "Owner", "Context", "Entity",
                                  "Unsupported", "Write")
        data = score.audit(["a.cs", "b.cs"], [site], [], ["b.cs"], {site.entity: None}, {"ref": site})
        for rule in "ET":
            stats = data[rule]["overall_coverage"]
            self.assertEqual(stats["all_B"]["fn"], 1)
            self.assertIsNone(stats["direct_B"]["recall"]["value"])
            self.assertEqual(stats["sites"]["fn"], 1)
        with self.assertRaises(ValueError):
            score.audit(["a.cs", "b.cs"], [site], [], [], {site.entity: None}, {})
        with self.assertRaises(ValueError):
            ev.architecture({"revision": fx.REVISION, "class_ids": ["X"]}, [])

    def test_unavailable_no_leiden(self):
        with patch.object(score, "partition_edges", side_effect=AssertionError):
            row = score.attempt(score.slots("A")[0], fx.REVISION,
                                score.graph_record(["a"], None), "fixture")
            self.assertEqual(row["status"], "unavailable")

    def test_interruption_failure_retry_and_replay(self):
        from dataclasses import asdict
        data = fx.fixture({})
        inputs, _, _, refs, preds, paths, negatives = fx.load_fixture(data, {})
        identity = dict(case="A", revision=fx.REVISION, synthetic=True, framework="fixture")
        frame = dict(data["frame"], resolved_sites=len(inputs.calls), distinct_patterns=2)
        modules = [dict(class_id=c, revision=fx.REVISION, module=None, status="undocumented",
                        reason="no fixture documentation") for c in inputs.class_ids]
        labels = ev.architecture(frame, modules)
        self.assertEqual(len(labels.unassigned), len(inputs.class_ids))
        prior = [self.root / phase for phase in lock.PHASES[:6]]
        for folder in prior[:5]:
            folder.mkdir()
        extract = prior[1]
        lock.write(extract / "frame.json", frame)
        lock.write(extract / "stage.json", {"fixture": True})
        lock.write(prior[2] / "selection.json", {"paths": paths})
        metrics = score.audit(paths, refs, preds, negatives, data["possible_files"], {})
        lock.write(prior[4] / "references.json", dict(
            coverage=labels.to_dict(), supplement={"modules": modules}, refs=[asdict(r) for r in refs],
            negatives=negatives, metrics=metrics))
        partial = self.root / "interrupted"
        real = score.partition_edges
        events = iter(["fail", "success", "interrupt"])
        def interrupt(*args):
            event = next(events)
            if event == "fail":
                raise RuntimeError("fixture failure")
            if event == "interrupt":
                raise KeyboardInterrupt()
            return real(*args)
        with patch.object(adapter, "load_inputs", return_value=inputs), patch.object(score, "predictions", return_value=preds):
            with self.assertRaises(KeyboardInterrupt), patch.object(score, "partition_edges", side_effect=interrupt):
                with lock.publish(partial, "attempts", identity, "parent"):
                    adapter._attempts(partial, extract, identity)
            seal = lock.sha(partial / "stage.json")
            resume = dict(path=str(partial), digest=seal, parent="parent", corrections={"A01-SG0-01": "restored"})
            with lock.publish(prior[5], "attempts", identity, "parent"):
                adapter._attempts(prior[5], extract, identity, resume)
            self.assertEqual(seal, lock.sha(partial / "stage.json"))
            result = adapter._score(prior, identity)
            self.assertEqual(len(result["history"]), 71)
            self.assertEqual(result["ledger"][0]["attempt"], 2)
            self.assertEqual(result["history"][0]["status"], "failure")
            self.assertEqual(lock.digest(result), lock.digest(adapter._score(prior, identity, replay=True)))
            with patch.object(score, "partition_edges", side_effect=RuntimeError("replay outage")):
                with self.assertRaisesRegex(ValueError, "replay mismatch"):
                    adapter._score(prior, identity, replay=True)
            (prior[5] / "A01-SG0-01.attempt.json").unlink()
            with self.assertRaises(ValueError):
                adapter._score(prior, identity)

    def test_zero_and_unavailable_projections(self):
        row = score.attempt(score.slots("B")[0], fx.REVISION, score.graph_record(["a"], None), "fixture")
        zero = dict(row, metrics={"split_rate": 0.0, "crossing_rate": 0, "mixing_rate": None})
        fields = list(csv.DictReader(io.StringIO(score.export_ledger([row, zero]).decode())))
        self.assertEqual(fields[0]["split_rate"], "")
        self.assertEqual(fields[1]["writer_separation_rate"], "0.0")
        self.assertEqual(fields[1]["crossing_rate"], "0")
        self.assertEqual(fields[1]["mixing_rate"], "")
        self.assertEqual(fields[1]["graph_sha256"], zero["graph_hash"])
        bad = score.export_ledger([zero]).replace(b"0.0", b"0.2")
        with patch.object(score, "ledger_csv_bytes", return_value=bad), self.assertRaises(ValueError):
            score.export_ledger([zero])

    def test_retry_and_fresh_process(self):
        result, records = synthetic_results("A")
        ledger = result["ledger"]
        self.assertEqual(len(ledger), 70)
        self.assertTrue(all(x["status"] == "success" for x in ledger))
        self.assertEqual(len(result["randomized"]), 120)
        self.assertTrue(all(x["control"]["interpolation"] == "type-7" for x in result["randomized"]))
        cmd = "from analysis.tests.test_formal_adapter import synthetic_results,lock;print(lock.digest(synthetic_results('A')[0]))"
        replay = subprocess.check_output([sys.executable, "-B", "-c", cmd], cwd=lock.BASE, text=True)
        self.assertEqual(replay.strip(), lock.digest(result))
        slot = score.slots("A")[0]
        with patch.object(score, "partition_edges", side_effect=RuntimeError("test outage")):
            failed = score.attempt(slot, fx.REVISION, records["G0"], "fixture")
        retry = score.attempt(slot, fx.REVISION, records["G0"], "fixture", failed, "fixture restored")
        history = [failed, retry, *ledger[1:]]
        def project():
            return score.first_success(history, "A", fx.REVISION, records, "fixture")
        self.assertEqual(project()[0]["attempt"], 2)
        history.reverse()
        with self.assertRaises(ValueError):
            project()
        history.reverse()
        history.append(retry)
        with self.assertRaises(ValueError):
            project()
        history.pop()
        retry["membership_hash"] = "tampered"
        with self.assertRaises(ValueError):
            project()

    def test_second_case_and_release_parity(self):
        result, records = synthetic_results("B")
        score_dir, replay, out = [self.root / n for n in ("score", "replay", "release")]
        for folder in (score_dir, replay, out):
            folder.mkdir()
        for row in result["history"]:
            row.update(started="fixture", duration_ns=0)
        lock.write(score_dir / "results.json", result)
        lock.write(replay / "comparison.json", dict(identical=True, replay=lock.digest(result),
                                                     sha256=lock.sha(score_dir / "results.json")))
        adapter._release(out, score_dir, replay)
        self.assertEqual(lock.read(out / "results.json")["identity"]["case"], "B")
        self.assertEqual(len(list(csv.DictReader(io.StringIO((out / "attempts.csv").read_text())))), 70)
        with patch.object(score, "ledger_csv_bytes", return_value=b"run_id\nbad\n"):
            with self.assertRaises((KeyError, ValueError)):
                score.export_ledger(result["history"])
        (score_dir / "results.json").write_bytes(b"{}")
        with self.assertRaises(ValueError):
            adapter._release(out, score_dir, replay)
