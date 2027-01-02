"""One guarded stage per invocation. No implicit case access, approval or synthetic mode."""
import argparse
import copy
import csv
import io
import os
from pathlib import Path
import subprocess
import sys

from . import formal_evidence as evidence, formal_scoring as scoring
from .formal_integrity import (
    BASE, PHASES, SCHEMA, _active, admission, digest, encode, inventory, publish, read,
    registered_revision, require, safe, sha, verify_chain, write,
)
from .inputs import load_inputs
from .leiden import igraph_versions
from .accuracy import Site
from .membership import partitions_equivalent
from .experiment_plan import PLAN_COLUMNS
from .stage8_export import csv_bytes


def _graphs(extraction):
    inputs = load_inputs(extraction / "raw")
    graphs, _, _ = scoring.graphs_for(inputs)
    return inputs, {k: scoring.graph_record(inputs.class_ids, v) for k, v in graphs.items()}


def _config(slot):
    return ("E-" if slot["rule"] == "E" else "") + slot["graph"]


def _verify_history(folder, identity, graphs, inputs_hash, *, partial=False):
    by_id = {}
    for file in folder.glob("*.attempt.json"):
        row = read(file)
        require(file.name == row["run_id"] + ".attempt.json" and row["run_id"] not in by_id
                and all(k in row for k in ("started", "finished", "duration_ns")) and row["metrics"] == {},
                "unexpected attempt file")
        by_id[row["run_id"]] = row
    ordered = sorted(by_id.values(), key=lambda r: (r["seed"], list(scoring.CONFIGS).index(r["config"]), r["attempt"]))
    scoring.first_success(ordered, identity["case"], identity["revision"], graphs, inputs_hash, partial=partial)
    if not partial or (folder / "history.json").exists():
        require(ordered == read(folder / "history.json"), "ledger inconsistent with attempts")
    return ordered


def _attempts(out, extraction, identity, resume=None):
    registered_revision(identity["revision"])
    _, graphs = _graphs(extraction)
    write(out / "graphs.json", graphs)
    write(out / "runtime.json", igraph_versions())
    original, corrections = {}, {}
    inputs_hash = sha(extraction / "stage.json")
    if resume:
        prior = Path(resume["path"])
        meta = read(prior / "stage.json")
        require(sha(prior / "stage.json") == resume["digest"] and meta["identity"] == identity
                and meta["schema"] == SCHEMA and meta["status"] in ("failure", "complete")
                and meta["python"] == sys.version and read(prior / "runtime.json") == list(igraph_versions())
                and meta["parent"] == resume["parent"] and meta["phase"] == "attempts"
                and meta["files"] == inventory(prior) and read(prior / "graphs.json") == graphs,
                "unverified previous attempts")
        corrections = resume["corrections"].copy()
        for row in _verify_history(prior, identity, graphs, inputs_hash, partial=meta["status"] == "failure"):
            original.setdefault((row["seed"], row["rule"], row["graph"]), []).append(row)
        retryable = {v[-1]["run_id"] for v in original.values() if v[-1]["status"] == "failure"}
        require(set(corrections) <= retryable and all(v.strip() for v in corrections.values()), "invalid correction")
        write(out / "lineage.json", resume)
    history = []
    for slot in scoring.slots(identity["case"]):
        key = slot["seed"], slot["rule"], slot["graph"]
        sequence = original.pop(key, [])
        for old in sequence:
            write(out / (old["run_id"]+".attempt.json"), old)
        if not sequence or sequence[-1]["run_id"] in corrections:
            last = sequence[-1] if sequence else None
            reason = corrections.pop(last["run_id"]) if last else ""
            row = scoring.attempt(slot, identity["revision"], graphs[_config(slot)], inputs_hash, last, reason)
            write(out / (row["run_id"]+".attempt.json"), row)
            sequence.append(row)
        history.extend(sequence)
    require(not original and not corrections, "unknown attempt or correction")
    scoring.first_success(history, identity["case"], identity["revision"], graphs, inputs_hash)
    write(out / "history.json", history)
    _verify_history(out, identity, graphs, inputs_hash)


def _score(stages, identity, replay=False):
    registered_revision(identity["revision"])
    extraction, packet, original, ref, attempts = stages[1:6]
    inputs, graphs = _graphs(extraction)
    require(read(attempts / "graphs.json") == graphs, "changed graphs")
    history = _verify_history(attempts, identity, graphs, sha(extraction / "stage.json"))
    selected = scoring.first_success(copy.deepcopy(history), identity["case"], identity["revision"],
                                     graphs, sha(extraction / "stage.json"))
    if replay:
        for slot, previous in zip(scoring.slots(identity["case"]), selected, strict=True):
            if previous["status"] != "success":
                continue
            check = scoring.attempt(slot, identity["revision"], graphs[_config(slot)], previous["extraction_sha256"])
            require(check["status"] == "success" and partitions_equivalent(
                    inputs.class_ids, check["membership"], previous["membership"])
                    and check["modularity"] == previous["modularity"], "Leiden replay mismatch")
    frame = read(extraction / "frame.json")
    frozen = read(ref / "references.json")
    labels = evidence.architecture(frame, frozen["supplement"]["modules"])
    require(labels.to_dict() == frozen["coverage"], "changed reference lock")
    reads = {}
    for s in scoring.predictions(frame):
        if s.family == "Read":
            reads.setdefault(s.entity, set()).add(s.owner)
    reads = {k: sorted(v) for k, v in reads.items()}
    refs = [Site(**r) for r in frozen["refs"]]
    result = scoring.evaluate(inputs, reads, labels, refs, frozen["negatives"], frozen["metrics"],
                              selected, dict(identity, evidence_tip=sha(attempts / "stage.json")))
    winners = {row["run_id"]: row for row in selected}
    result["history"] = [winners.get(r["run_id"], r) for r in history]
    result["dataset"] = dict(classes=len(frame["class_ids"]), files=len(frame["files"]),
                             eligible_files=sum(v["eligible"] for v in frame["files"].values()),
                             entities=len(frame["entities"]), operations=len(frame["operations"]),
                             resolved_sites=frame["resolved_sites"], distinct_patterns=frame["distinct_patterns"])
    result["selection"] = read(packet / "selection.json")
    return result


def _c11(rows):
    keys = ("split", "calls", "groups", "largest", "modules")
    extra = ["revision", "previous", "correction", "started", "finished", "duration_ns", "reason",
             "graph_hash", "membership_hash", "unavailable_reasons"]
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, PLAN_COLUMNS + extra, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        values = {k: row.get(k) for k in writer.fieldnames}
        metrics = row["metrics"]
        values.update(zip(keys, (metrics.get("split_rate"), metrics.get("crossing_rate"),
                                 row.get("communities"), metrics.get("largest_share"),
                                 metrics.get("separation_rate"))))
        values["unavailable_reasons"] = encode(row.get("unavailable_reasons", {})).decode()
        writer.writerow(values)
    for row, projection in zip(rows, csv.DictReader(io.StringIO(stream.getvalue())), strict=True):
        require(all(projection[k] == str(row[k]) for k in PLAN_COLUMNS if k not in keys), "C11 slot mismatch")
        for name, field in zip(keys, ("split_rate", "crossing_rate", None, "largest_share", "separation_rate")):
            value = row["metrics"].get(field) if field else row.get("communities")
            require(projection[name] == ("" if value is None else str(value)), "C11 outcome mismatch")
    return stream.getvalue().encode()


def _release(out, score, replay):
    result = read(score / "results.json")
    check = read(replay / "comparison.json")
    require(check["sha256"] == sha(score / "results.json") and check["identical"] is True
            and check["replay"] == digest(result),
            "replay verification required")
    write(out / "results.json", result)
    write(out / "attempts.csv", scoring.export_ledger(result["history"]))
    write(out / "randomized.json", result["randomized"])
    write(out / "C11.csv", _c11(result["history"]))
    ident = result["identity"]
    context = dict(schema="persistencegraph.formal.table/1", case=ident["case"], source_revision=ident["revision"],
                   framework_revision=ident["framework"])
    tables = {"randomized": [dict(config=r["config"], leiden_seed=r["seed"], metric=r["metric"], **r["control"])
                             for r in result["randomized"]],
              "accuracy": [dict(rule=rule, category=k, **v) for rule in "ET"
                           for k, v in result["extraction"][rule]["sites"]["micro"].items()],
              "diagnostics": [dict(r["diagnostics"] | r["architecture"], run_id=r["run_id"],
                                   unavailable_reasons=r["unavailable_reasons"])
                              for r in result["ledger"] if r["status"] == "success"],
              "writer-recovery": [dict(rule=rule, **entity) for rule in "ET"
                                  for entity in result["extraction"][rule]["recovery"]["entities"]],
              "stability": result["stability"], "rescoring": result["rescoring"],
              "omissions": result["omissions"], "frequencies": result["frequencies"]}
    for name, records in tables.items():
        write(out / (name + ".csv"), csv_bytes(records, context))
    title = "Case " + result["identity"]["case"] + " · First-success outcomes"
    lines = ["# " + title, "", "Each row counts seeds. Unavailable inputs remain unscored.", "",
             "| Configuration | Success | Failure | Unavailable |", "|---|---:|---:|---:|"]
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 650 340">',
           '<rect width="650" height="340" fill="white"/>',
           '<g font-family="sans-serif" font-size="15" fill="#173447">',
           f'<text x="20" y="30">{title} (out of ten seeds)</text>']
    for i, config in enumerate(scoring.CONFIGS):
        values = [r["status"] for r in result["ledger"] if r["config"] == config]
        counts = [values.count(x) for x in ("success", "failure", "unavailable")]
        require(sum(counts) == 10, "incomplete release")
        lines.append("| " + " | ".join([config, *map(str, counts)]) + " |")
        y = 55+i*34
        svg.append(f'<text x="20" y="{y+15}">{config}</text>')
        x = 92
        for n, color in zip(counts, ("#006c67", "#a33726", "#697383")):
            svg.append(f'<rect x="{x}" y="{y}" width="{45*n}" height="20" fill="{color}"/>')
            x += n*45
        svg.append(f'<text x="560" y="{y+15}">{counts[0]}/{counts[1]}/{counts[2]}</text>')
    svg.append('<text x="20" y="319">Left to right and counts in order · success / failure / unavailable</text></g></svg>')
    write(out / "outcomes.svg", "\n".join(svg).encode())
    lines.extend(["", "See results.json for denominators, matched comparisons and diagnostics.",
                  "R01 was the sole reviewer. Reviewer bias and missing evidence limit interpretation.",
                  "Writer separation and crossing calls reuse graph inputs. Interpret them alongside independent labels.",
                  "Shuffle ranges are descriptive. Seeds are repeated runs within one case."])
    write(out / "index.md", ("\n".join(lines)+"\n").encode())
    for name, records in tables.items():
        require((out / (name + ".csv")).read_bytes() == csv_bytes(records, context),
                "changed release table " + name)
    require(read(out / "results.json") == result and (out / "attempts.csv").read_bytes() ==
            scoring.export_ledger(result["history"]) and (out / "C11.csv").read_bytes() == _c11(result["history"]),
            "released ledger differs from JSON")
    write(out / "release-manifest.json", dict(schema="persistencegraph.formal.release/1", identity=ident,
                                              files=inventory(out), replay=check))


def run(request, *, worker=False):
    req = read(request)
    bundle, permission, review = (Path(req[k]) for k in ("bundle", "permission", "review"))
    identity, case = admission(bundle, permission, review, req["case"])
    phase = req["phase"]
    fields = {"build": {"checkout", "provenance"}, "extract": {"checkout", "screening"},
              "draw": {"checkout"}, "originals": {"returned"}, "references": {"supplement"}}
    expected = {"bundle", "permission", "review", "case", "phase", "predecessors", "destination", "tip"}
    if phase == "attempts" and "resume" in req:
        expected.add("resume")
        require(set(req["resume"]) == {"path", "digest", "parent", "corrections"}, "retry schema")
    require(set(req) == expected | fields.get(phase, set()), "unexpected request fields")
    require(all(Path(req[k]).is_absolute() for k in fields.get(phase, set()) | {"destination"})
            and all(Path(x).is_absolute() for x in req["predecessors"]), "absolute evidence paths required")
    prior = [Path(x).absolute() for x in req["predecessors"]]
    require(phase in PHASES and len(prior) == PHASES.index(phase), "phase order")
    verify_chain(prior, identity, req["tip"])
    out = Path(req["destination"]).absolute()
    src = Path(req["checkout"]).absolute() if phase in ("build", "extract", "draw") else None
    inputs = [BASE, bundle, *prior] + ([src] if src else [])
    if "returned" in req:
        inputs.append(Path(req["returned"]))
    if "resume" in req:
        require(Path(req["resume"]["path"]).is_absolute(), "absolute retry path required")
        inputs.append(Path(req["resume"]["path"]))
    safe(out.parent, directory=True)
    require(not any(out.resolve().is_relative_to(x.resolve()) for x in inputs), "output overlaps inputs")
    if phase == "replay" and not worker:
        proc = subprocess.run([sys.executable, "-B", "-m", "analysis.persistence_graph.formal_adapter",
                               str(Path(request).absolute()), "--replay-worker"], check=True, cwd=BASE)
        require(proc.returncode == 0 and req == read(request), "replay failed")
        return sha(out / "stage.json")
    require(worker == (phase == "replay"), "worker scope")
    token = _active.set(identity["revision"])
    try:
        with publish(out, phase, identity, req["tip"]):
            write(out / "request.json", req)
            if len(prior) >= 3:
                evidence.verify_packet(prior[2], prior[1], identity["case"])
            if len(prior) >= 5:
                frozen = read(prior[4] / "references.json")
                repeated = scoring.reference_record(*prior[1:4], frozen["supplement"])
                require(digest(repeated) == digest(frozen), "reference or accuracy mismatch")
            if phase == "build":
                evidence.build(out, src, case, read(Path(req["provenance"])))
            elif phase == "extract":
                evidence.extract(out, src, case, prior[0], read(Path(req["screening"])))
            elif phase == "draw":
                evidence.draw(out, src, case, prior[1])
            elif phase == "originals":
                evidence.originals(out, prior[2], Path(req["returned"]))
            elif phase == "references":
                scoring.freeze_references(out, *prior[1:4], read(Path(req["supplement"])))
            elif phase == "attempts":
                resume = req.get("resume")
                if resume:
                    require(resume["parent"] == req["tip"], "wrong retry chain")
                _attempts(out, prior[1], identity, resume)
            elif phase == "score":
                write(out / "results.json", _score(prior, identity))
            elif phase == "replay":
                require(read(prior[6] / "process.json")["pid"] != os.getpid(), "fresh process required")
                repeated = _score(prior, identity, replay=True)
                expected = prior[6] / "results.json"
                same = encode(repeated)+b"\n" == expected.read_bytes()
                write(out / "comparison.json", dict(identical=same, sha256=sha(expected), replay=digest(repeated)))
                require(same, "fresh process results differ")
            elif phase == "release":
                require(read(prior[6] / "results.json")["identity"] ==
                        dict(identity, evidence_tip=sha(prior[5] / "stage.json")), "foreign results")
                write(out / "lineage.json", [dict(phase=p, manifest_sha256=sha(folder / "stage.json"),
                                                   manifest=read(folder / "stage.json"))
                                              for p, folder in zip(PHASES, prior)])
                _release(out, prior[6], prior[7])
            write(out / "process.json", dict(pid=os.getpid(), runtime=igraph_versions()))
            require(admission(bundle, permission, review, req["case"])[0] == identity, "authority changed")
            require(read(request) == req, "request changed during stage")
            verify_chain(prior, identity, req["tip"])
        tip = sha(out / "stage.json")
        verify_chain(prior + [out], identity, tip)
        return tip
    finally:
        _active.reset(token)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", type=Path)
    parser.add_argument("--replay-worker", action="store_true")
    args = parser.parse_args()
    print(run(args.request, worker=args.replay_worker))
