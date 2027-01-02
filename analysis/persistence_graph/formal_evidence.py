"""Pinned compilation, pre-draw evidence, blinded sampling and original review locks."""
from __future__ import annotations

import csv
import random
import subprocess
import time
from pathlib import Path

from . import formal_sampling, review_lock, reviewer_package, stage6_evidence as ev
from .formal_integrity import BASE, registered_revision, child, digest, git, inventory, now, read, require, safe, sha, write
from .reference_labels import LabelRecord, validate_labels
from .sampling_estimates import check_draw
from .stage6_cases import verify_source_commit


def _run(out, name, command, cwd):
    start = time.monotonic_ns()
    log = dict(command=command, started=now(), cwd=str(cwd))
    try:
        proc = subprocess.run(command, cwd=cwd, capture_output=True)
        for channel in ("stdout", "stderr"):
            write(out / (name + "." + channel), getattr(proc, channel))
        log["returncode"] = proc.returncode
        require(not proc.returncode, f"{name} failed, see preserved logs")
    finally:
        log.update(finished=now(), duration_ns=time.monotonic_ns()-start)
        write(out / (name + ".json"), log)


def _check_checkout(src, case):
    registered_revision(case["expected_commit"])
    safe(src, directory=True)
    require(git("remote", "get-url", "origin", cwd=src) == case["repository"]
            and git("rev-parse", "--abbrev-ref", "HEAD", cwd=src) == "HEAD"
            and all(line[:1] not in ("-", "+", "U") for line in
                    git("submodule", "status", "--recursive", cwd=src).splitlines())
            and verify_source_commit(src, case["expected_commit"])["status"] == "MATCH",
            "wrong checkout or dirty revision")
    child(src, case["build_project"])


def _dependencies(src):
    return {p.relative_to(src).as_posix(): sha(p) for name in ("project.assets.json", "packages.lock.json")
            for p in sorted(src.rglob(name))}


def _products(src):
    return {p.relative_to(src).as_posix(): sha(p) for p in sorted(src.rglob("bin/Release/**/*.dll"))}


def build(out, src, case, evidence):
    _check_checkout(src, case)
    licence = child(src, evidence["licence_path"])
    require(git("ls-files", "--", evidence["licence_path"], cwd=src) == evidence["licence_path"]
            and evidence["owner"] == case["repository"].split("/")[-2] and evidence["licence"].strip()
            and evidence["redistribution"].strip() and evidence["licence_sha256"] == sha(licence)
            and evidence["workflow_evidence"].strip(), "licence or workflow missing")
    write(out / "licence.txt", licence.read_bytes())
    write(out / "provenance.json", evidence)
    commands = ev.replay_commands(case["build_project"])
    commands[2].extend(["-p:Configuration=Release", "-p:OpenApiGenerateDocuments=false"])
    for i, command in enumerate(commands):
        _run(out, f"build-{i}", command, src)
        if i == 2:
            restored = _dependencies(src)
        elif i > 2:
            require(restored and restored == _dependencies(src), "dependency drift between builds")
            products = _products(src)
            write(out / f"products-{i}.json", products)
            if i == 4:
                require(products and products == read(out / "products-3.json"), "Release output drift")
    _check_checkout(src, case)
    dependencies = _dependencies(src)
    require(any(p.endswith("project.assets.json") for p in dependencies), "missing dependency manifests")
    write(out / "dependencies.json", dependencies)


def prediction_locks(frame):
    return {r: digest({"revision": frame["revision"], "exports": frame["hashes"],
                       "predictions": {p: row.get("predictions", {}).get(r, [])
                                       for p, row in frame["files"].items()}}) for r in "ET"}


def extract(out, src, case, build_dir, screening):
    _check_checkout(src, case)
    require(_dependencies(src) == read(build_dir / "dependencies.json")
            and _products(src) == read(build_dir / "products-4.json"), "changed build or dependencies")
    provenance = read(build_dir / "provenance.json")
    require(screening["revision"] == case["expected_commit"] and screening["reviewer"] == "R01"
            and screening["appendix_c_accounted"] is True and isinstance(screening["exposures"], list)
            and screening["date"], "prior exposure register required")
    write(out / "exposure.json", screening)
    cli = BASE / "src/PersistenceGraph.Cli/PersistenceGraph.Cli.csproj"
    _run(out, "extractor-build", ["dotnet", "build", str(cli), "-c", "Release", "--no-incremental"], BASE)
    binaries = _products(BASE / "src")
    require("PersistenceGraph.Cli/bin/Release/net10.0/PersistenceGraph.Cli.dll" in binaries, "CLI build missing")
    write(out / "cli-binaries.json", binaries)
    sidecar = out / "documents.json"
    folder = out / "raw"
    _run(out, "extractor", ["dotnet", "run", "--no-build", "-c", "Release", "--project", str(cli),
                            "--", "extract", "--project", str(src / case["build_project"]),
                            "--case", case["name"], "--documents", str(sidecar), "--out", str(folder)], BASE)
    require(set(inventory(folder)) == set(ev.EXPORTS) and not (folder / "stage.json").exists(),
            "unexpected extractor artifacts")
    docs = read(sidecar)
    require(docs["RootProject"] == case["build_project"], "wrong project")
    for item in docs["Documents"]:
        child(src, item["File"])
        child(src, item["ProjectFile"])
    repository = dict(url=case["repository"], **{k: provenance[k] for k in ("owner", "licence", "redistribution")})
    frame = ev._workspace_frame(src, folder, sidecar, case["expected_commit"], screening["exposures"],
                                provenance["workflow_evidence"],
                                {"Application"} if case["code"] == "A" else None, repository)
    if case["code"] == "A":
        examples = screening["known_handlers"]
        todo, weather = set(examples["Todo"]), set(examples["weather"])
        require(len(todo) == len(examples["Todo"]) == 8 and len(weather) == len(examples["weather"]) == 1
                and todo.isdisjoint(weather) and (todo | weather) <= set(frame["census"]["known_examples"]),
                "unaccounted known Todo or weather handlers")
        frame["census"]["known_handlers"] = examples
    write(out / "frame.json", frame)
    require(frame["case"] == case["name"] and frame["eligibility"] == "ELIGIBLE",
            "case eligibility requires review")
    _check_checkout(src, case)
    require(_dependencies(src) == read(build_dir / "dependencies.json") and _products(BASE / "src") == binaries
            and _products(src) == read(build_dir / "products-4.json"), "changed build")
    write(out / "predictions.json", prediction_locks(frame))
    write(out / "bulk-audit.json", [op for op in frame["operations"].values()
                                   if any(k in str(op) for k in ("ExecuteUpdate", "ExecuteDelete"))])


def selection(frame, locks, code):
    registered_revision(frame["revision"])
    require(prediction_locks(frame) == locks, "unsealed predictions")
    files = frame["files"]
    require(len({x.casefold() for x in files}) == len(files), "source alias")
    if code == "A":
        paths = [x["relative_path"] for x in frame["census"]["handlers"]]
        require(paths and len(paths) == len(set(paths)) and all(files[p]["handlers"] for p in paths),
                "missing or duplicate handlers")
        return {"paths": paths, "census": frame["census"]}
    require(code == "B", "case")
    records = ev.sampling_records(frame)
    populations = formal_sampling.classify_cells(records)
    k = populations["nonempty_cells"]
    require(k, "no independent estimate (zero cells)")
    cap = min(15, (900 * 60_000_000_000) // (k * 176_921_500_000))
    require(cap > 0, "budget review required")
    result = formal_sampling.draw_jellyfin_sample(records, median_minutes=353843/120000, budget_minutes=900)
    design = result.to_manifest()
    cells = check_draw(design)
    require(result.cap_per_cell == cap and sum(v["available"] for v in cells.values())
            + len(populations["known_examples_excluded"]) == len(records), "inconsistent draw")
    population = {}
    for key, cell in cells.items():
        require(len(cell["drawn"]) == min(cap, cell["available"]), "draw resized")
        for path in cell["ordered_paths"]:
            row = files[path]
            require(row["eligible"] and not row["known_example"] and not row.get("exposures")
                    and row["predicted_positive"] == any(row.get("predictions", {}).values())
                    and path not in population, "contaminated or inconsistent frame")
            population[path] = dict(revision=frame["revision"], cell=key, N=cell["available"], n=len(cell["drawn"]),
                                    probability=cell["inclusion_probability"], selected=path in cell["drawn"],
                                    sha256=row["sha256"], keyword=row["keyword_hit"],
                                    **{r: bool(row.get("predictions", {}).get(r)) for r in "ET"})
    return dict(paths=result.drawn_paths(), design=design, population=population,
                budget_minutes=900, median_ns=176921500000, cap=cap,
                planned_minute_ratio=[353843*result.total_drawn, 120000])


def draw(out, src, case, extraction):
    _check_checkout(src, case)
    frame = read(extraction / "frame.json")
    for path, row in frame["files"].items():
        require(sha(child(src, path)) == row["sha256"], "changed source")
    plan = selection(frame, read(extraction / "predictions.json"), case["code"])
    write(out / "selection.json", plan)
    mapping = reviewer_package.write_reviewer_package(
        plan["paths"], out / "R01", analyst_mapping_path=out / "mapping.json", source_root=src,
        expected_hashes={p: frame["files"][p]["sha256"] for p in plan["paths"]},
        presentation_seed=27017, revision=frame["revision"])
    verify_packet(out, extraction, case["code"])


def verify_packet(packet, extraction, code):
    frame = read(extraction / "frame.json")
    plan = selection(frame, read(extraction / "predictions.json"), code)
    require(plan == read(packet / "selection.json"), "changed draw or population")
    mapping = read(packet / "mapping.json")
    expected = sorted(plan["paths"])
    random.Random(27017).shuffle(expected)
    require(mapping["revision"] == frame["revision"] and mapping["presentation_seed"] == 27017
            and [item["relative_path"] for item in mapping["mapping"]] == expected,
            "presentation order or revision")
    review_lock.validate_package(packet / "R01", mapping)
    for r in mapping["mapping"]:
        require(sha(child(packet / "R01", "files/" + r["reviewer_id"] + "/source.cs"))
                == frame["files"][r["relative_path"]]["sha256"], "blinded source mismatch")


def originals(out, packet, returned):
    inventory(returned)
    mapping = read(packet / "mapping.json")
    status = review_lock.validate_package(returned, mapping, completed=True)
    require(status["annotator"] == "R01", "unexpected reviewer")
    key = review_lock.lock_review(returned, packet / "mapping.json", sha(packet / "mapping.json"),
                                  out / "locked")
    review_lock.verify_lock(out / "locked", key, mapping["revision"], "review")
    write(out / "original.json", {"lock": key, "reviewer": "R01"})


def verify_originals(folder, packet):
    mapping = read(packet / "mapping.json")
    locked = folder / "locked"
    review_lock.verify_lock(locked, read(folder / "original.json")["lock"], mapping["revision"], "review")
    validation = read(locked / "validation.json")
    require(validation["annotator"] == "R01" and validation["mapping_sha256"] == sha(packet / "mapping.json")
            and all(sha(locked / name) == validation["hashes"][name] for name in review_lock.FORMS)
            and all(validation["hashes"][name] == h for name, h in mapping["blank_hashes"].items()
                    if name not in review_lock.FORMS), "review provenance")


def annotations(folder):
    with safe(folder / "review-form.csv").open(encoding="utf-8-sig", newline="") as f:
        return [{k: v.strip() for k, v in r.items()} for r in csv.DictReader(f, strict=True)]


def architecture(frame, records):
    registered_revision(frame["revision"])
    labels = []
    for rec in records:
        row = LabelRecord(**rec)
        require(row.revision == frame["revision"] and row.status in
                ("assigned", "shared", "conflicting", "undocumented", "unassigned", "ambiguous")
                and row.reason.strip() and (bool(row.module) == (row.status == "assigned")), "label provenance")
        if row.module:
            path, span = row.source.split("#")
            ev.span_coordinates(span)
            require(path in frame["files"] and row.class_id in frame["files"][path]["classes"]
                    and row.module.strip(), "label source")
        labels.append(row)
    require(sorted(x.class_id for x in labels) == sorted(frame["class_ids"]), "incomplete label inventory")
    return validate_labels(frame["class_ids"], [r for r in labels if r.status not in ("undocumented", "unassigned")])
