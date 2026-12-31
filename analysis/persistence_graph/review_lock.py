"""Validate and seal separate analyst and reviewer records. Never adjudicate or score them."""
from __future__ import annotations

import csv
from datetime import date, datetime
import hashlib
import json
import math
import time
from pathlib import Path
import re

from .pilot_review_validation import ACTIVE_DURATION_ROUNDING_TOLERANCE_MINUTES
from .review_packet import reviewer_index
from .reviewer_package import ANNOTATION_COLUMNS, TIMING_COLUMNS, scan_for_leakage
from .stage6_cases import fingerprint_file, guard_revision
from .stage6_evidence import span_coordinates, write_new
from .stage6_reporting import hash_tree

EVIDENCE = dict(Read="read_evidence", WriteA="explicit_write_evidence", WriteB="tracked_modification_evidence",
                Unsupported="unsupported_operation_evidence", Unresolved="unresolved_evidence")
FORMS = {"review-form.csv", "timing-form.csv"}


def _check(condition, message):
    if not condition:
        raise ValueError(message)


def _rows(path, columns, identities):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, strict=True)
        _check(reader.fieldnames == columns, "unexpected reviewer CSV schema")
        for row in reader:
            _check(None not in row and None not in row.values(), "malformed CSV row")
            rid = row["reviewer_id"]
            _check(rid in identities and identities[rid] == row["relative_path"], "invalid review identity")
            yield {k: v.strip() for k, v in row.items()}


def _decision(row):
    _check(all(row[k] for k in ("annotator", "confidence", "rationale", "review_date")), "missing reviewer evidence")
    date.fromisoformat(row["review_date"])
    negative = row["explicit_negative_file"].lower()
    if negative == "true":
        allowed = {"reviewer_id", "relative_path", "annotator", "confidence", "rationale",
                   "review_date", "reviewer_notes", "explicit_negative_file"}
        _check(not any(v for k, v in row.items() if k not in allowed), "contradictory negative")
        return None
    family = row["operation_family"]
    _check(negative == "false" and family in EVIDENCE and row[EVIDENCE[family]], "missing decision or evidence")
    if family == "Unsupported":
        _check(row["unsupported_intent"] in {"Read", "Write"}, "missing unsupported read/write intent")
    else:
        _check(not row["unsupported_intent"], "unexpected unsupported intent")
    required = ["class_or_record", "method"]
    if family != "Unresolved":
        required.extend(["context", "mapped_entity"])
    _check(all(row[k] for k in required), "missing site identity")
    coordinates = span_coordinates(row["source_span"])
    _check(str(coordinates[0]) == row["source_line"], "line and span disagree")
    if family == "WriteB":
        _check(row["local_instance"] and row["guard_evidence"], "missing tracked episode")
        _check(row["source_span"] == row["save_span"], "direct episode must use closing save span")
        lookup, save = span_coordinates(row["lookup_span"]), span_coordinates(row["save_span"])
        for span in row["assignment_spans"].split(";"):
            change = span_coordinates(span.strip())
            _check(lookup[2:] <= change[:2] and change[2:] <= save[:2], "invalid tracked episode order")
    key = tuple(row[k] for k in ("source_span", "class_or_record", "context", "mapped_entity", "operation_family"))
    if family == "WriteB":
        key += (row["method"], row["local_instance"], row["lookup_span"])
    return key


def validate_package(root: Path, mapping: dict, *, completed=False, disputed_ids=None) -> dict:
    """The analyst retains the original mapping hash. No prediction input is needed here."""
    _check(not root.is_symlink() and not getattr(root, "is_junction", lambda: False)() and not scan_for_leakage(root), "unsafe package or disclosure")
    records = mapping["mapping"]
    reviewer_index([r["relative_path"] for r in records])
    ids = [f"REV-{i:03}" for i in range(1, len(records)+1)]
    _check([r["reviewer_id"] for r in records] == ids, "mapping order mismatch")
    identities = {rid: f"files/{rid}/source.cs" for rid in ids}
    hashes = hash_tree(root)
    expected = set(identities.values()) | FORMS | {"package-manifest.json", "index.csv", "reviewer-instructions.md"}
    dirs = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_dir()}
    _check(dirs == {"files", *(f"files/{rid}" for rid in ids)}, "unexpected package directory")
    _check(set(hashes) == expected == set(mapping["blank_hashes"]), "incomplete package or unexpected file")
    for name in expected - (FORMS if completed else set()):
        _check(hashes[name] == mapping["blank_hashes"][name], f"package changed: {name}")
    _check((root / "index.csv").read_bytes() == reviewer_index(list(identities.values())), "invalid index")
    if not completed:
        return {"status": "BLANK", "files": len(ids), "hashes": hashes}
    if disputed_ids is not None:
        scope = set(ids[4::5]) | set(disputed_ids)
        _check(scope and scope.issubset(ids), "invalid second review scope")
        ids = [rid for rid in ids if rid in scope]
    decisions = {rid: [] for rid in ids}
    annotators = set()
    for row in _rows(root / "review-form.csv", ANNOTATION_COLUMNS, identities):
        if row["reviewer_id"] not in decisions:
            _check(not any(v for k, v in row.items() if k not in {"reviewer_id", "relative_path"}),
                   "unexpected annotation outside second review")
            continue
        sites = decisions[row["reviewer_id"]]
        annotators.add(row["annotator"])
        key = _decision(row)
        _check(key not in sites and None not in sites and (key or not sites), "duplicate or contradictory decision")
        if key:
            _check(row["operation_index"] == str(len(sites)+1), "non-sequential operation index")
        sites.append(key)
    _check(all(decisions.values()) and len(annotators) == 1, "one independent reviewer and all decisions required")
    timed = []
    for row in _rows(root / "timing-form.csv", TIMING_COLUMNS, identities):
        rid = row["reviewer_id"]
        if rid not in decisions:
            _check(not any(v for k, v in row.items() if k not in {"reviewer_id", "relative_path"}),
                   "unexpected timing outside second review")
            continue
        timed.append(rid)
        start, end = (datetime.fromisoformat(row[k]) for k in ("start_time", "finish_time"))
        elapsed = (end-start).total_seconds()/60
        paused, active = float(row["paused_minutes"]), float(row["active_review_minutes"])
        _check(math.isfinite(active) and 0 <= paused <= elapsed and active >= 0 and
               abs(elapsed-paused-active) <= ACTIVE_DURATION_ROUNDING_TOLERANCE_MINUTES, "invalid active duration")
        negative = decisions[rid] == [None]
        _check(row["identified_operations"] == str(0 if negative else len(decisions[rid]))
               and row["negative_file_indicator"].lower() == str(negative).lower(), "timing/annotation disagreement")
    _check(timed == ids, "timing rows missing, reordered or duplicated")
    return {"status": "COMPLETED", "annotator": next(iter(annotators)), "scope": ids, "files": len(ids), "hashes": hashes}


def seal(out: Path, revision: str, kind: str, files: dict[str, bytes]) -> str:
    """Create-only snapshot. Keep the returned digest separately as the trust anchor."""
    _check(re.fullmatch("[0-9a-f]{40}", revision) and files, "invalid revision or empty lock")
    _check(all(re.fullmatch(r"[a-zA-Z0-9_-]+\.(json|jsonl|csv|log)", name) and name != "lock.json"
               for name in files), "invalid snapshot filename")
    out.mkdir(parents=True, exist_ok=False)
    hashes = {}
    for name, content in files.items():
        with (out / name).open("xb") as stream:
            stream.write(content)
        hashes[name] = hashlib.sha256(content).hexdigest()
    return write_new(out / "lock.json", dict(revision=revision, kind=kind, hashes=hashes))


def verify_lock(root: Path, digest: str, revision: str, kind: str) -> dict:
    manifest = root / "lock.json"
    _check(fingerprint_file(manifest) == digest, "lock manifest changed")
    lock = json.loads(manifest.read_text(encoding="utf8"))
    _check(lock["revision"] == revision and lock["kind"] == kind, "wrong lock identity")
    _check(hash_tree(root) == {**lock["hashes"], "lock.json": digest}, "locked evidence changed")
    return lock


def lock_review(root: Path, mapping_path: Path, expected_mapping_hash: str, out: Path, *, disputed_ids=None) -> str:
    _check(fingerprint_file(mapping_path) == expected_mapping_hash, "mapping changed")
    mapping = json.loads(mapping_path.read_text(encoding="utf8"))
    validated = validate_package(root, mapping, completed=True, disputed_ids=disputed_ids)
    payload = {name: (root / name).read_bytes() for name in FORMS}
    _check(all(hashlib.sha256(b).hexdigest() == validated["hashes"][name] for name, b in payload.items()),
           "forms changed during archival")
    payload["validation.json"] = json.dumps(dict(validated, mapping_sha256=expected_mapping_hash),
                                             sort_keys=True).encode()
    return seal(out, mapping["revision"], "review", payload)


def prepare_handoff(out: Path, revision: str, locks: dict[str, tuple[Path, str]], *, omissions: list[str]) -> str:
    """Verify archived prerequisites and record caveats. No matching, adjudication or score."""
    required = {"build", "predictions", "selection", "review", "modules"}
    _check(required <= locks.keys(), "missing required evidence lock")
    for kind, (root, digest) in locks.items():
        verify_lock(root, digest, revision, "review" if kind == "second_review" else kind)
    if "resolution" in locks:
        record = json.loads((locks["resolution"][0] / "resolution.json").read_text(encoding="utf8"))
        _check("second_review" in locks and record["originals"] == [locks["review"][1], locks["second_review"][1]],
               "resolution requires both original reviews")
    frame = json.loads((locks["predictions"][0] / "frame.json").read_text(encoding="utf8"))
    coverage = json.loads((locks["modules"][0] / "coverage.json").read_text(encoding="utf8"))
    _check(set(coverage["labelled"]) | set(coverage["ambiguous"]) | set(coverage["unassigned"])
           == set(frame["class_ids"]), "module lock belongs to a different class population")
    selection = locks["selection"][0]
    mapping = selection / "mapping.json"
    validation = json.loads((locks["review"][0] / "validation.json").read_text(encoding="utf8"))
    presentation = json.loads(mapping.read_text(encoding="utf8"))
    _check(validation["scope"] == [entry["reviewer_id"] for entry in presentation["mapping"]],
           "partial review cannot replace first reviewer")
    _check(validation["mapping_sha256"] == fingerprint_file(mapping), "review belongs to another selection")
    record = json.loads((selection / "selection.json").read_text(encoding="utf8"))
    _check(record["prediction_lock"] == locks["predictions"][1], "selection belongs to another prediction archive")
    metadata = json.loads((locks["predictions"][0] / "metadata.json").read_text(encoding="utf8"))
    _check(metadata["build_lock"] == locks["build"][1], "mismatched build")
    if "second_review" in locks:
        second = json.loads((locks["second_review"][0] / "validation.json").read_text(encoding="utf8"))
        _check(second["mapping_sha256"] == validation["mapping_sha256"]
               and validation["annotator"] != second["annotator"], "invalid second review")
    return write_new(out, {"revision": revision, "protocol_fingerprint": metadata["protocol_fingerprint"],
                           "eligibility": frame["eligibility"], "module_coverage": coverage["coverage"],
                           "locks": {k: d for k, (_, d) in locks.items()},
                           "omissions": omissions, "formal_execution_authorized": False})


def archive_inputs(root: Path, build: Path, extraction: Path, sidecar: Path, frame: dict, out: Path,
                   protocol_fingerprint: str) -> dict:
    """Seal the build transcript and predictions before presentation."""
    from .stage6_evidence import EXPORTS, verify_replay
    revision = frame["revision"]
    transcript = verify_replay(build, frame["root_project"], revision)
    _check(re.fullmatch("[0-9a-f]{64}", protocol_fingerprint), "missing protocol fingerprint")
    _check(all((root / n).resolve().is_relative_to(root.resolve()) and fingerprint_file(root / n) == h
               for n, h in transcript["dependency_hashes"].items()),
           "dependency change")
    _check(frame["document_hash"] == fingerprint_file(sidecar), "document change")
    _check(set(frame["hashes"]) == set(EXPORTS), "invalid export list")
    _check(all(fingerprint_file(extraction / n) == h for n, h in frame["hashes"].items()), "prediction change")
    out.mkdir(parents=True, exist_ok=False)
    build_digest = seal(out / "build", revision, "build", {
        "build.json": (build / "build.json").read_bytes(),
        **{c["log"]: (build / c["log"]).read_bytes() for c in transcript["commands"]}})
    metadata = dict(build_lock=build_digest, protocol_fingerprint=protocol_fingerprint)
    digest = seal(out / "predictions", revision, "predictions", {
        "frame.json": json.dumps(frame, sort_keys=True).encode(),
        "metadata.json": json.dumps(metadata, sort_keys=True).encode(),
        "documents.json": sidecar.read_bytes(),
        **{n: (extraction / n).read_bytes() for n in frame["hashes"]}})
    return {k: (out / k, v) for k, v in (("build", build_digest), ("predictions", digest))}


def prepare_selection(lock: tuple[Path, str], revision: str, source: Path, out: Path, *,
                      presentation_seed: int, median_minutes: float | None, budget_minutes: float | None) -> dict:
    """Analyst workflow. Consume a sealed population, never caller-selected paths."""
    from .formal_sampling import draw_jellyfin_sample
    from .stage6_evidence import sampling_records
    from .reviewer_package import write_reviewer_package
    guard_revision(revision)
    root, digest = lock
    verify_lock(root, digest, revision, "predictions")
    frame = json.loads((root / "frame.json").read_text(encoding="utf8"))
    _check(frame["revision"] == revision and type(presentation_seed) is int, "invalid presentation inputs")
    start = time.perf_counter()
    if frame["census"] is not None:
        selection = frame["census"]
        paths = [r["relative_path"] for r in selection["handlers"]]
        cells = None
    else:
        if budget_minutes is None:
            return {"status": "PENDING_BUDGET"}
        draw = draw_jellyfin_sample(sampling_records(frame), median_minutes=median_minutes,
                                    budget_minutes=budget_minutes)
        selection = draw.to_manifest()
        paths = draw.drawn_paths()
        cells = {p: c for c, cell in draw.cells.items() for p in cell["drawn"]}
    if not paths:
        return {"status": selection.get("status", "NO_HANDLERS"), "selection": selection}
    metadata = dict(selection=selection, prediction_lock=digest, revision=revision,
                    presentation_method="ordinal pooled paths, independent Python Random(seed).shuffle",
                    runtime_seconds=time.perf_counter()-start, presentation_seed=presentation_seed)
    out.mkdir(parents=True, exist_ok=False)
    analyst = out / "private"
    mapping = write_reviewer_package(paths, out / "review", analyst_mapping_path=analyst / "mapping.json",
                                     presentation_seed=presentation_seed, cell_of_path=cells, source_root=source,
                                     expected_hashes={p: frame["files"][p]["sha256"] for p in paths}, revision=revision)
    validate_package(out / "review", mapping)
    selection_digest = seal(analyst / "selection", revision, "selection",
                            {"selection.json": json.dumps(metadata, sort_keys=True).encode(),
                             "mapping.json": (analyst / "mapping.json").read_bytes()})
    return {"status": "BLANK", "lock": (analyst / "selection", selection_digest),
            "mapping_sha256": fingerprint_file(analyst / "mapping.json")}


def lock_resolution(out: Path, revision: str, first: tuple[Path, str], second: tuple[Path, str],
                    decisions: list[dict]) -> str:
    """Preserve both originals. The researcher supplies all resolutions."""
    labels = []
    for root, digest in (first, second):
        verify_lock(root, digest, revision, "review")
        labels.append(json.loads((root / "validation.json").read_text(encoding="utf8")))
    _check(labels[0]["annotator"] != labels[1]["annotator"], "independent second reviewer required")
    _check(labels[0]["mapping_sha256"] == labels[1]["mapping_sha256"], "different presentation mappings")
    _check(decisions and all(all(d.get(k) for k in ("site", "disagreement", "judgement", "reason"))
                             for d in decisions), "resolution evidence missing")
    return seal(out, revision, "resolution", {"resolution.json": json.dumps({
        "originals": [first[1], second[1]], "decisions": decisions}, sort_keys=True).encode()})
