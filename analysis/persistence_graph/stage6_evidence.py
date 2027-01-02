"""Private pre-partition evidence. No checkout acquisition, drawing or human scoring."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import time

from .connectivity_report import build_connectivity_report
from .formal_sampling import CensusRecord, FrameRecord, build_todo_census, keyword_hit
from .inputs import REQUIRED_FILES, load_inputs, read_csv_rows
from .layers import normalize, structural_raw_pairs
from .review_packet import reviewer_index
from .stage6_cases import fingerprint_file, guard_revision, stable_file_id, verify_source_commit

EXPORTS = (*REQUIRED_FILES, "contexts.jsonl", "entities.jsonl", "operations.jsonl",
           "tracking-evidence.jsonl", "persistence-diagnostics.jsonl", "unresolved.jsonl",
           "persistence-summary.json")


def write_new(path: Path, data: dict) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf8", newline="\n") as handle:
        json.dump(data, handle, sort_keys=True, indent=2, allow_nan=False)
        handle.write("\n")
    return fingerprint_file(path)


def source_file(root: Path, relative: str) -> Path:
    reviewer_index([relative])
    path = (root / relative.replace("\\", "/")).resolve(strict=True)
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError(f"source outside checkout: {relative}")
    return path


def replay_commands(project: str) -> list[list[str]]:
    """Appendix C p.41. Planning is pure, execution is separate."""
    build = ["dotnet", "build", project, "-c", "Release", "--no-restore",
             "-p:OpenApiGenerateDocuments=false"]
    return [["dotnet", "--info"], ["git", "rev-parse", "HEAD"],
            ["dotnet", "restore", project], build, build.copy()]


def record_replay(root: Path, project: str, commit: str, out: Path, *, run) -> dict:
    """Record an isolated replay via an injected runner. No live formal runner is provided."""
    guard_revision(commit)
    if verify_source_commit(root, commit)["status"] != "MATCH":
        raise ValueError("clean pinned revision required")
    if (not project.endswith(".csproj") or Path(project).anchor or ".." in Path(project).parts
            or not (root / project).resolve(strict=True).is_relative_to(root.resolve())):
        raise ValueError("invalid build project")
    if out.resolve().is_relative_to(root.resolve()):
        raise ValueError("logs must be outside checkout")
    out.mkdir(parents=True, exist_ok=False)
    result = dict(revision=commit, project=project, cwd=str(root.resolve()), commands=[],
                  status="failure", properties={"OpenApiGenerateDocuments": False, "Configuration": "Release"})
    for index, command in enumerate(replay_commands(project)):
        started = datetime.now(timezone.utc).isoformat()
        clock = time.perf_counter()
        try:
            proc = run(command, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            output, code = proc.stdout, proc.returncode
        except (OSError, subprocess.SubprocessError) as exc:
            output, code = str(exc).encode(), None
        log = out / f"{index:02}.log"
        log.write_bytes(output)
        result["commands"].append(dict(command=command, started=started, seconds=time.perf_counter()-clock,
                                       exit_code=code, log=log.name, sha256=fingerprint_file(log)))
        if code != 0:
            result["reason"] = f"command {index} failed"
            break
        if index == 0:
            result["sdk_info"] = output.decode("utf8", errors="replace")
        if index == 1 and output.decode().strip() != commit:
            result["reason"] = "revision changed"
            break
    else:
        if verify_source_commit(root, commit)["status"] == "MATCH":
            result["status"] = "success"
        else:
            result["reason"] = "checkout changed during build"
    result["dependency_hashes"] = {p.relative_to(root).as_posix(): fingerprint_file(p)
                                   for p in sorted(root.rglob("project.assets.json"))}
    write_new(out / "build.json", result)
    return result


def verify_replay(out: Path, project: str, revision: str) -> dict:
    data = json.loads((out / "build.json").read_text(encoding="utf8"))
    if (data["revision"] != revision or data["project"] != project or data["status"] != "success"
            or not data.get("sdk_info") or not data.get("dependency_hashes")):
        raise ValueError("missing or incomplete build evidence")
    for i, (expected, actual) in enumerate(zip(replay_commands(project), data["commands"], strict=True)):
        if (actual["command"] != expected or actual["exit_code"] != 0 or actual["log"] != f"{i:02}.log"
                or actual["sha256"] != fingerprint_file(out / actual["log"])):
            raise ValueError("invalid build transcript")
    return data


def _rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines()]


def _unique(rows, field):
    result = {}
    for r in rows:
        if not isinstance(r[field], str) or not r[field].strip() or r[field] in result:
            raise ValueError(f"empty or duplicate {field}")
        result[r[field]] = r
    return result


def _location(cid, location):
    return (cid, *(location[k] for k in ("File", "StartLine", "StartColumn", "EndLine", "EndColumn")))


def _files(root, classes, docs, tracked):
    expected = Counter()
    for cid, c in classes.items():
        if cid != c["Project"] + "|" + c["Symbol"] or not c["Declarations"]:
            raise ValueError("invalid class identity")
        expected.update(_location(cid, d) for d in c["Declarations"])
    seen, declarations, files = set(), Counter(), {}
    for d in docs:
        rel, project = d["File"], d["ProjectFile"]
        if ((project, rel) in seen or not project.endswith(".csproj") or not d["Project"]
                or Path(project).anchor or ".." in Path(project).parts
                or not (root / project).resolve(strict=True).is_relative_to(root.resolve())):
            raise ValueError("duplicate document or invalid project")
        seen.add((project, rel))
        path = source_file(root, rel)
        if fingerprint_file(path) != d["Sha256"]:
            raise ValueError(f"stale source: {rel}")
        row = files.setdefault(rel, dict(path=rel, file_id=stable_file_id(rel), sha256=d["Sha256"],
                                         projects=[], classes=[], handlers=[], exclusions=[]))
        row["projects"].append({"project": project, "framework": d["Framework"]})
        row["exclusions"].extend(d["Exclusions"])
        for item in d["Declarations"]:
            cid = item["ClassId"]
            if (cid not in classes or classes[cid]["Project"] != d["Project"]
                    or item["Location"]["File"] != rel or type(item["RequestHandler"]) is not bool):
                raise ValueError("declaration does not belong to document")
            declarations[_location(cid, item["Location"])] += 1
            row["classes"].append(cid)
            if item["RequestHandler"]:
                row["handlers"].append(cid)
    if expected != declarations:
        raise ValueError("classes.jsonl and workspace declarations disagree")
    for rel in tracked:
        if rel.lower().endswith(".cs") and rel not in files:
            files[rel] = dict(path=rel, file_id=stable_file_id(rel), projects=[], classes=[], handlers=[],
                              exclusions=["notCompiled"], sha256=fingerprint_file(source_file(root, rel)))
    _unique(files.values(), "file_id")
    for row in files.values():
        for key in ("classes", "handlers", "exclusions"):
            row[key] = sorted(set(row[key]))
        if row["classes"] and set(row["exclusions"]) & {"startupSeeding", "migrations", "generated"}:
            raise ValueError(f"mixed inclusion policy requires review: {row['path']}")
        row["eligible"] = bool(row["classes"])
        if not row["eligible"] and not row["exclusions"]:
            row["exclusions"] = ["noProductionClass"]
    return dict(sorted(files.items()))


def span_coordinates(span):
    match = re.fullmatch(r"([1-9]\d*):([1-9]\d*)-([1-9]\d*):([1-9]\d*)", span)
    if not match:
        raise ValueError("expected full one-based source span")
    coords = tuple(map(int, match.groups()))
    if coords[:2] >= coords[2:]:
        raise ValueError("empty or reversed span")
    return coords


def tracked_episode_id(file, owner, method, context, entity_id, local, lookup, save):
    """Revision-scoped C# tracked-v1 key. Never use export sequence or assignment order."""
    fields = ("tracked-v1", file.replace("\\", "/"), owner, method, context, entity_id, local, lookup, save)
    if any(not x or not x.strip() or "\0" in x for x in fields) or local == "(unknown)":
        raise ValueError("incomplete episode identity requires adjudication")
    if span_coordinates(lookup)[2:] > span_coordinates(save)[:2]:
        raise ValueError("invalid episode order")
    return hashlib.sha256("\0".join(fields).encode("utf-8")).hexdigest()


def verified_episode_id(op, evidence):
    """Check the closing anchor and original lookup before accepting a shared save."""
    file = op["File"]
    def location_span(loc):
        if loc["File"] != file:
            raise ValueError("cross-file direct episode")
        return f'{loc["StartLine"]}:{loc["StartColumn"]}-{loc["EndLine"]}:{loc["EndColumn"]}'
    lookup = location_span(evidence["RetrievalLocation"])
    save = location_span(evidence["SaveLocation"])
    if (save != op["Span"] or evidence["SaveSite"] != f"{file}:{save}"
            or evidence["RetrievalSite"] != f"{file}:{lookup}"
            or op["EvidenceLocations"] != evidence["ModificationLocations"]):
        raise ValueError("inconsistent tracked evidence")
    for loc in evidence["ModificationLocations"]:
        change = span_coordinates(location_span(loc))
        if change[:2] < span_coordinates(lookup)[2:] or change[2:] > span_coordinates(save)[:2]:
            raise ValueError("invalid tracked change order")
    identity = tracked_episode_id(file, op["ClassId"], op["MethodId"], op["ContextId"],
                                  op["EntityId"], evidence["LocalInstance"], lookup, save)
    if identity != op.get("EpisodeId"):
        raise ValueError("missing or inconsistent episode identity requires adjudication")
    return identity


def _predictions(folder, files, inputs, entities, operations, episodes):
    seen = set()
    for op in operations.values():
        rel, cid, eid, ctx, kind = (op[k] for k in ("File", "ClassId", "EntityId", "ContextId", "Category"))
        key = (rel, op["Span"], cid, ctx, eid, kind)
        if kind == "WriteB":
            evidence = episodes.get(op["TrackingEvidenceKey"])
            if not evidence:
                raise ValueError("missing tracked-write evidence")
            key += (verified_episode_id(op, evidence),)
        if (key in seen or cid not in files[rel]["classes"] or not op["MethodId"] or not op["OperationKind"]
                or span_coordinates(op["Span"])[0] != op["Line"]):
            raise ValueError("duplicate or inconsistent operation site")
        seen.add(key)
        evidence = op["TrackingEvidenceKey"]
        if evidence and (episodes[evidence]["EntityId"] != eid or episodes[evidence]["ContextId"] != ctx):
            raise ValueError("episode has different mapped entity")
        if kind in {"Unsupported", "Unresolved"} and op["SupportStatus"] == kind:
            continue
        if (kind not in {"Read", "WriteA", "WriteB"} or op["SupportStatus"] != "Supported"
                or entities[eid]["ContextId"] != ctx or not op["ApiSignature"]):
            raise ValueError("invalid supported operation")
        if kind == "WriteB" and (not evidence or not episodes[evidence]["FeasiblePath"]
                                 or not episodes[evidence]["SameContext"] or not episodes[evidence]["ModificationLocations"]
                                 or not episodes[evidence]["LocalInstance"] or not episodes[evidence]["ModifiedProperties"]
                                 or not episodes[evidence]["RetrievalSite"] or not episodes[evidence]["SaveSite"]):
            raise ValueError("missing tracked-write evidence")
    for rule in ("E", "T"):
        access, writers = set(), defaultdict(set)
        for oid, op in operations.items():
            if op["SupportStatus"] != "Supported" or (op["Category"] == "WriteB" and rule == "E"):
                continue
            pair = op["ClassId"], op["EntityId"]
            files[op["File"]].setdefault("predictions", {}).setdefault(rule, []).append(oid)
            access.add(pair)
            if op["Category"] != "Read":
                writers[pair].add(oid)
        if access != {(c, e) for c, ids in inputs.accesses[rule].items() for e in ids}:
            raise ValueError("inconsistent access inventory")
        rows = read_csv_rows(folder / f"writers-{rule}.csv", ("writerclassid", "entityid", "supportingoperationids"))
        actual = {(r["writerclassid"], r["entityid"]): set(r["supportingoperationids"].split(";")) for r in rows}
        if writers != actual or len(rows) != len(actual):
            raise ValueError("inconsistent writer evidence")
        for cid, eid in access:
            if inputs.entity_context[eid] != entities[eid]["ContextId"]:
                raise ValueError("inconsistent entity context")


def private_frame(root: Path, folder: Path, sidecar: Path, *, revision: str, exposures: list[dict],
                  workflow_evidence: str | None, application_projects: set[str] | None = None,
                  repository: dict | None = None) -> dict:
    """Validate the private population from a clean revision before any selection."""
    guard_revision(revision)
    return _workspace_frame(root, folder, sidecar, revision, exposures, workflow_evidence,
                            application_projects, repository)


def _workspace_frame(root, folder, sidecar, revision, exposures, workflow_evidence,
                     application_projects, repository):
    """Shared workspace validation following the caller's revision gate."""
    from .formal_integrity import registered_revision
    registered_revision(revision)
    if repository is not None:
        from urllib.parse import urlsplit
        required = {"url", "owner", "licence", "redistribution"}
        if set(repository) != required or not all(isinstance(v, str) and v.strip() for v in repository.values()):
            raise ValueError("incomplete repository provenance")
        url = urlsplit(repository["url"])
        if url.scheme not in ("http", "https") or not url.hostname or url.username is not None or url.query or url.fragment:
            raise ValueError("expected a public repository URL without credentials")
    if verify_source_commit(root, revision)["status"] != "MATCH":
        raise ValueError("source commit or cleanliness mismatch")
    inputs = load_inputs(folder)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf8"))
    docs = json.loads(sidecar.read_text(encoding="utf8"))
    if (manifest["Counts"].get("compileErrors") != 0 or len(inputs.class_ids) != manifest["Counts"]["productionClasses"]
            or not docs["RootProject"].endswith(".csproj") or not (root / docs["RootProject"]).resolve(strict=True).is_relative_to(root.resolve())):
        raise ValueError("missing compilation evidence")
    if (docs["Failures"] or docs["Commit"] != revision or manifest["Commit"] != revision
            or docs["Case"] != manifest["Case"] or not docs["Documents"]):
        raise ValueError("incomplete or inconsistent workspace")
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=root).decode().split("\0")
    classes = _unique(_rows(folder / "classes.jsonl"), "ClassId")
    files = _files(root, classes, docs["Documents"], tracked)
    entities = _unique(_rows(folder / "entities.jsonl"), "EntityId")
    contexts = _unique(_rows(folder / "contexts.jsonl"), "ContextId")
    operations = _unique(_rows(folder / "operations.jsonl"), "OperationId")
    episodes = _unique(_rows(folder / "tracking-evidence.jsonl"), "Key")
    for k, records in (("persistenceOperations", operations), ("entities", entities), ("contexts", contexts),
                       ("callSites", inputs.calls)):
        if len(records) != manifest["Counts"][k]:
            raise ValueError(f"manifest count mismatch: {k}")
    names = set()
    for eid, e in entities.items():
        if e["ContextId"] not in contexts or eid != e["ContextId"] + "|" + e["EntityType"]:
            raise ValueError("invalid entity identity")
        if e["DiscoveryMethod"] == "DbSet":
            names.add(re.sub(r"^<(.+)>k__BackingField$", r"\1", e["DbSetProperty"]))
    _predictions(folder, files, inputs, entities, operations, episodes)
    for entry in exposures:
        if entry["path"] not in files or not all(entry.get(k) for k in ("who", "when", "reason")):
            raise ValueError("unaccounted prior exposure")
        files[entry["path"]].setdefault("exposures", []).append(entry)
    handlers = []
    for rel, row in files.items():
        if not row["eligible"]:
            continue
        row["keyword_hit"] = keyword_hit(source_file(root, rel).read_text(encoding="utf-8-sig"), tuple(names))
        row["predicted_positive"] = bool(row.get("predictions"))
        row["known_example"] = bool(row.get("exposures"))
        if application_projects and any(classes[c]["Project"] in application_projects for c in row["handlers"]):
            handlers.append(CensusRecord(rel, known_example=row["known_example"]))
    sets = defaultdict(list)
    for c, ids in inputs.writers["T"].items():
        for eid in ids:
            sets[eid].append(c)
    patterns = {tuple(sorted(v)) for v in sets.values() if len(v) >= 2}
    _unique(inputs.calls, "siteid")
    indices = {cid: i for i, cid in enumerate(inputs.class_ids)}
    pairs, _, _ = structural_raw_pairs(inputs.calls, indices)
    calls = sum(pairs.values())
    status = ("INELIGIBLE" if not calls or not patterns else
              "PENDING_WORKFLOW_EVIDENCE" if not workflow_evidence else
              "ILLUSTRATION_ONLY" if len(patterns) == 1 else "ELIGIBLE")
    structural = normalize(pairs)
    dispatch = _rows(folder / "unresolved.jsonl")
    profiles = {rule: build_connectivity_report(inputs.class_ids, structural, inputs.writers[rule],
                                                inputs.entity_context, indirect_calls=dispatch)
                for rule in ("E", "T")}
    return dict(profiles=profiles, revision=revision, case=manifest["Case"], root_project=docs["RootProject"],
                repository=repository, provenance_status="RECORDED" if repository else "PENDING",
                document_hash=fingerprint_file(sidecar), versions=manifest["Versions"], licence=manifest["Licence"],
                hashes={name: fingerprint_file(folder / name) for name in EXPORTS}, files=files,
                mapped_names=sorted(names), operations=operations, episodes=episodes, entities=entities,
                class_ids=inputs.class_ids, workflow_evidence=workflow_evidence, eligibility=status,
                distinct_patterns=len(patterns), resolved_sites=calls,
                census=build_todo_census(handlers) if application_projects else None)


def sampling_records(frame):
    return [FrameRecord(rel, row["predicted_positive"], keyword_hit=row["keyword_hit"],
                        known_example=row["known_example"]) for rel, row in frame["files"].items() if row["eligible"]]
