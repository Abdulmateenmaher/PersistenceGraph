"""D7 exact scoring and first-success projection over frozen evidence."""
from datetime import datetime
from dataclasses import asdict
import csv
import io
import math
import time
import traceback
from .formal_integrity import registered_revision

from . import accuracy, review_lock, stage7_evaluation as evaluation
from .experiment_plan import formal_run_id, generate_plan
from .formal_evidence import annotations, architecture, verify_originals
from .formal_integrity import digest, now, read, require, sha, write
from .layers import build_layers
from .leiden import partition_edges
from .connectivity_report import frozen_groups, build_connectivity_report
from .rescoring import CONFIGS, Partition
from .robustness import graph_checks
from .sampling_estimates import estimate
from .stage6_evidence import verified_episode_id, span_coordinates
from .stage8_ledger import ledger_csv_bytes, LEDGER_COLUMNS
from .writer_recovery import recovery


def predictions(frame):
    registered_revision(frame["revision"])
    for key, op in frame["operations"].items():
        if op["SupportStatus"] != "Supported":
            continue
        extra = {}
        if op["Category"] == "WriteB":
            event = frame["episodes"][op["TrackingEvidenceKey"]]
            verified_episode_id(op, event)
            extra = dict(local=event["LocalInstance"], lookup_span=event["RetrievalSite"].removeprefix(op["File"]+":"),
                         save_span=op["Span"], changes=tuple(
                             f'{v["StartLine"]}:{v["StartColumn"]}-{v["EndLine"]}:{v["EndColumn"]}'
                             for v in event["ModificationLocations"]))
        yield accuracy.Site(key, op["File"], op["Span"], op["ClassId"], op["ContextId"],
                            frame["entities"][op["EntityId"]]["EntityType"], op["Category"],
                            method=op["MethodId"], **extra)


def references(frame, mapping, rows, supplement):
    lookup = {r["reviewer_id"]: r["relative_path"] for r in mapping["mapping"]}
    require(len(lookup) == len(set(lookup.values())) == len(mapping["mapping"]), "duplicate mapping")
    indirect, negatives, refs = {}, [], []
    decisions = {}
    for r in rows:
        path = lookup[r["reviewer_id"]]
        key = r["reviewer_id"] + "/" + r["operation_index"]
        require(key not in decisions and r["annotator"] == "R01", "duplicate or unattributed response")
        decisions[key] = r
    for correction in supplement["adjudications"]:
        key = correction["id"]
        require(correction["reason"].strip() and correction["before_sha256"] == digest(decisions[key])
                and correction["reviewer"] == "R01" and correction["date"], "untraceable adjudication")
        revised = correction["after"]
        require(set(revised) == set(decisions[key]) and revised["annotator"] == "R01"
                and all(revised[k] == decisions[key][k] for k in
                        ("reviewer_id", "relative_path", "operation_index", "explicit_negative_file")),
                "adjudication changes original response identity")
        review_lock._decision(revised)
        decisions[key] = revised
    for key, r in decisions.items():
        path = lookup[r["reviewer_id"]]
        if r["explicit_negative_file"].lower() == "true":
            negatives.append(path)
            continue
        require(r["class_or_record"] in frame["files"][path]["classes"], "unresolved class binding")
        changes = tuple(x.strip() for x in r["assignment_spans"].split(";") if x.strip())
        site = accuracy.Site(key, path, r["source_span"], r["class_or_record"], r["context"],
                             r["mapped_entity"], r["operation_family"], r["unsupported_intent"],
                             r["method"], r["save_span"], changes, r["local_instance"], r["lookup_span"])
        if key in supplement["indirect_B"]:
            trace = supplement["indirect_B"][key]
            require(site.family == "Unsupported" and site.write and changes and
                    site.span == min(changes, key=span_coordinates) and trace["file"] in frame["files"]
                    and trace["evidence"].strip(), "unsupported indirect evidence")
            span_coordinates(trace["span"])
            indirect[key] = site
        refs.append(site)
    require(set(indirect) == set(supplement["indirect_B"]), "unlinked indirect episode")
    return refs, negatives, indirect


def audit(paths, refs, preds, negatives, universe, indirect, design=None):
    require(set(paths) == {s.file for s in refs} | set(negatives), "incomplete review")
    results = {}
    for rule in "ET":
        emitted = [s for s in preds if rule == "T" or s.family != "WriteB"]
        narrow = accuracy._match_sites(refs, emitted, paths, negatives, rule=rule, policy="D7-tracked-v1")
        broad = accuracy._match_sites(refs, emitted, paths, negatives, rule="T", policy="D7-tracked-v1")
        require(not any(x["reason"] == "ambiguous" for x in broad["audit"]), "adjudicate ambiguous key")
        def weighted(rows, group):
            return estimate(design, {p: v["sites"][group] for p, v in rows["files"].items()})
        broad_writers = recovery(broad, universe)
        # Indirect B is an unsupported write, never a direct prediction.
        b = broad["micro"]["WriteB"]
        by_file = {}
        for path in paths:
            counts = broad["files"][path]["sites"]["WriteB"]
            by_file[path] = accuracy.scores(counts["tp"], counts["fp"], counts["fn"] +
                                            sum(s.file == path for s in indirect.values()))
        results[rule] = dict(sites=narrow, recovery=recovery(narrow, universe),
                             design={k: weighted(narrow, k) for k in accuracy.GROUPS} if design else {},
                             overall_coverage=dict(sites=broad["micro"]["Writes"], audit=broad["audit"],
                                                   writers=broad_writers["writers"],
                                                   weighted=weighted(broad, "Writes") if design else None,
                                                   direct_B=b, indirect_omissions=sorted(indirect),
                                                   all_B=accuracy.micro(by_file.values()),
                                                   weighted_B=estimate(design, by_file) if design else None))
    return results


def reference_record(extraction, packet, originals, supplement):
    frame = read(extraction / "frame.json")
    revision = frame["revision"]
    require(supplement["revision"] == revision and supplement["exposure_clear"] is True
            and supplement["bulk_audit_sha256"] == sha(extraction / "bulk-audit.json")
            and supplement["bulk_review"].strip(), "exposure or unresolved bulk review")
    registered_revision(revision)
    verify_originals(originals, packet)
    locked = originals / "locked"
    plan = read(packet / "selection.json")
    mapping = read(packet / "mapping.json")
    labels = architecture(frame, supplement["modules"])
    refs, negatives, indirect = references(frame, mapping, annotations(locked), supplement)
    paths = plan["paths"]
    all_predictions = list(predictions(frame))
    preds = [s for s in all_predictions if s.file in paths]
    universe = dict.fromkeys(set(frame["entities"]) | {s.entity for s in refs if s.write})
    for entity, scope in supplement["possible_files"].items():
        require(entity in universe and scope["evidence"].strip() and scope["paths"]
                and all(frame["files"][p]["eligible"] for p in scope["paths"])
                and all(s.file in scope["paths"] for s in all_predictions if s.write and s.entity == entity),
                "invalid writer scope")
        universe[entity] = scope["paths"]
    results = audit(paths, refs, preds, negatives, universe, indirect, plan.get("design"))
    if "census" in plan:
        known = set(plan["census"]["known_examples"])
        groups = {"exposed": known, "unexposed": set(paths)-known}
        for name, examples in plan["census"].get("known_handlers", {}).items():
            groups["known_" + name] = set(examples)
        for name, group in groups.items():
            if group:
                results[name] = audit(sorted(group), [s for s in refs if s.file in group],
                                      [s for s in preds if s.file in group], sorted(group & set(negatives)),
                                      universe, {k: s for k, s in indirect.items() if s.file in group})
    return dict(supplement=supplement, coverage=labels.to_dict(), refs=[asdict(s) for s in refs],
                negatives=negatives, metrics=results, profiles_sha256=digest(frame["profiles"]))


def freeze_references(out, extraction, packet, originals, supplement):
    write(out / "references.json", reference_record(extraction, packet, originals, supplement))


def graphs_for(inputs):
    layers, cfg = build_layers(inputs)
    graphs = dict(zip(CONFIGS, (cfg.g0, cfg.g1_t, cfg.g2_t, cfg.g3_t, cfg.g4_t, cfg.g1_e, cfg.g2_e), strict=True))
    for graph in graphs.values():
        if graph is not None:
            require(math.isclose(math.fsum(graph.values()), 1, abs_tol=1e-12, rel_tol=0)
                    and all(i < j and w > 0 for (i, j), w in graph.items()), "graph invariant")
    return graphs, layers, graph_checks(inputs, layers, cfg)


def graph_record(nodes, graph):
    return dict(nodes=nodes, available=graph is not None,
                edges=[[nodes[i], nodes[j], w] for (i, j), w in sorted((graph or {}).items())])


def slots(code):
    return [x for x in generate_plan() if x["case_code"] == code]


def attempt(slot, revision, graph, extraction_hash, previous=None, correction=""):
    registered_revision(revision)
    started = time.monotonic_ns()
    row = dict(slot, case=slot["case_code"], revision=revision, started=now(),
               extraction_sha256=extraction_hash, graph_hash=digest(graph), edge_count=len(graph["edges"]),
               config=("E-" if slot["rule"] == "E" else "") + slot["graph"], metrics={},
               previous=None, correction=correction, reason="")
    if previous is not None:
        require(correction.strip() and previous["status"] == "failure", "invalid retry")
        row.update(previous=digest(previous), attempt=previous["attempt"]+1)
        row["run_id"] = formal_run_id(row["case"], row["seed"], row["rule"], row["graph"], row["attempt"])
    if not graph["available"]:
        row.update(status="unavailable", reason="required layer unavailable")
    else:
        try:
            vector, modularity, _ = partition_edges(graph["nodes"], graph["edges"], slot["seed"])
            part = partition(row, graph["nodes"], vector)
            row.update(status="success", membership=list(vector), membership_hash=part.fingerprint,
                       modularity=modularity, communities=len(set(vector)))
        except Exception:
            row.update(status="failure", reason=traceback.format_exc())
    row.update(finished=now(), duration_ns=time.monotonic_ns()-started)
    return row


def partition(row, nodes, vector):
    return Partition(row["case"], row["revision"], row["config"], row["rule"], row["seed"],
                     row["attempt"], tuple(nodes), tuple(vector))


def first_success(history, code, revision, records, extraction_hash, *, partial=False):
    registered_revision(revision)
    plan = {(x["seed"], x["rule"], x["graph"]): x for x in slots(code)}
    latest = {}
    order = list(plan)
    for row in history:
        key = row["seed"], row["rule"], row["graph"]
        require(key in plan, "unknown slot")
        prior = latest.get(key)
        require(key == order[len(latest)-1] if prior else key == order[len(latest)], "attempt order or gap")
        config = ("E-" if key[1] == "E" else "") + key[2]
        n = 1 if not prior else prior["attempt"]+1
        require(type(row["seed"]) is int and type(row["attempt"]) is int and row["attempt"] == n
                and row["run_id"] == formal_run_id(code, *key, n)
                and row["revision"] == revision and row["case"] == row["case_code"] == code
                and row["config"] == config and row["formula"] == plan[key]["formula"]
                and row["graph_hash"] == digest(records[config]) and row["extraction_sha256"] == extraction_hash
                and row["previous"] == (digest(prior) if prior else None)
                and row["edge_count"] == len(records[config]["edges"])
                and ((not prior and not row["correction"]) or
                     (prior and prior["status"] == "failure" and row["correction"].strip())), "invalid lineage")
        if "started" in row or "finished" in row or "duration_ns" in row:
            require(type(row["duration_ns"]) is int and row["duration_ns"] >= 0 and
                    all(datetime.fromisoformat(row[k]).utcoffset() is not None for k in ("started", "finished")),
                    "attempt timing")
        if row["status"] == "success":
            require(records[config]["available"] and not row["reason"] and math.isfinite(row["modularity"])
                    and row["communities"] == len(set(row["membership"])) and row["membership_hash"] ==
                    partition(row, records[config]["nodes"], row["membership"]).fingerprint, "membership")
        else:
            require(row["reason"] and row["status"] == ("failure" if records[config]["available"]
                    else "unavailable") and "membership" not in row, "invalid outcome")
        latest[key] = row
    require(partial or set(latest) == set(plan), "missing attempt")
    return list(latest.values())


def evaluate(inputs, reads, labels, refs, negatives, metrics, selected, identity):
    registered_revision(identity["revision"])
    nodes = inputs.class_ids
    graphs, layers, checks = graphs_for(inputs)
    writers = {r: evaluation.by_entity(inputs, r) for r in "ET"}
    profiles = {r: build_connectivity_report(nodes, graphs["G0"], inputs.writers[r], inputs.entity_context)
                for r in "ET"}
    groups = {r: frozen_groups(v) for r, v in profiles.items()}
    reviewed = {scope: {v["entity"]: sorted(v["reference"]) for v in metrics["T"]["recovery"]["entities"]
                        if v["status"] == scope} for scope in ("complete", "partial")}
    counts = {(nodes[i], nodes[j]): n for (i, j), n in layers.structural_raw.items()}
    successful = [partition(row, nodes, row["membership"]) for row in selected if row["status"] == "success"]
    data = dict(shuffle_index=identity["case"], interpolation="type-7", evidence=identity)
    result = evaluation._score_partitions(data, identity, nodes, graphs, counts, profiles, groups, writers,
                                         reviewed, reads, labels, selected, successful, metrics, checks, refs, negatives)
    result["agreement"] = {"status": "unavailable", "reason": "R01 only"}
    for row in selected:
        if row["status"] == "success":
            m = row["metrics"]
            row.update(split=m["split_rate"], calls=m["crossing_rate"], groups=row["communities"],
                       largest=m["largest_share"], modules=m["separation_rate"])
            reasons = row["diagnostics"]["unavailable_reasons"] | row["architecture"]["unavailable_reasons"]
            row["unavailable_reasons"] = {k: reasons.get(k, "no eligible denominator for " + k)
                                          for k, value in row["metrics"].items() if value is None}
    for item in result["randomized"]:
        control = item["control"]
        require(control["n_requested"] == 1000 and control["n_valid"] == (0 if control["observed"] is None else 1000)
                and control["n_valid"] + control["n_unavailable"] == 1000, "incomplete size control")
    return result


def export_ledger(rows):
    content = ledger_csv_bytes(rows)
    reader = csv.DictReader(io.StringIO(content.decode()))
    require(reader.fieldnames == LEDGER_COLUMNS, "ledger header mismatch")
    parsed = list(reader)
    for row, line in zip(rows, parsed, strict=True):
        m = row["metrics"]
        fields = {k: m.get(k) for k in ("split_rate", "crossing_rate", "largest_share",
                                        "separation_rate", "mixing_rate")}
        fields.update(graph_sha256=row["graph_hash"], writer_separation_rate=m.get("split_rate"))
        require(None not in line, "extra CSV field")
        for name in LEDGER_COLUMNS:
            v = fields.get(name, row.get(name))
            require(line[name] == ("" if v is None else str(v)), "CSV mismatch: "+name)
    return content
