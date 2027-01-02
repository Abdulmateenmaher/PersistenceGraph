"""Stage 8 trust boundary. No authorization or review is bundled with the code."""
from __future__ import annotations

import hashlib
import json
import os
import platform
import stat
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import date, datetime, timezone
from contextvars import ContextVar
from pathlib import Path, PureWindowsPath

from .protocol import validate_protocol
from .stage6_cases import FormalExecutionBlocked
from .stage8_cases import load_stage8_authorization, TRUSTED_ADAPTERS

BASE = Path(__file__).resolve().parents[2]
VERSION = "1.0.0-rc.1"
FROZEN = "d9b63c8ae60ded26416718165a06b1a530d4d8f4e51de8ffa4327a96b4f61321"
SCHEMA = "persistencegraph.formal.stage/1"
PHASES = ("build", "extract", "draw", "originals", "references", "attempts", "score", "replay", "release")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def now():
    return datetime.now(timezone.utc).isoformat()


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(encode(value)).hexdigest()


def _unique(pairs):
    require(len(dict(pairs)) == len(pairs), "duplicate JSON key")
    return dict(pairs)


def safe(path, *, directory=False):
    path = Path(path).absolute()
    for part in (path, *path.parents):
        require(not part.is_symlink() and not getattr(part, "is_junction", lambda: False)()
                and part.name != "..", "linked or escaping path")
    if directory:
        require(path.is_dir(), "missing directory")
    else:
        info = path.stat()
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "aliased or special input")
    return path


def child(root, name):
    require(isinstance(name, str) and name and "\\" not in name and ":" not in name
            and all(x not in ("", ".", "..") and x.rstrip(". ") == x
                    and not PureWindowsPath(x).is_reserved() for x in name.split("/")), "unsafe path")
    return safe(Path(root) / name)


def read(path):
    data = json.loads(safe(path).read_bytes(), object_pairs_hook=_unique)
    encode(data)
    return data


def write(path, value):
    with path.open("xb") as f:
        f.write(value if isinstance(value, bytes) else encode(value) + b"\n")


def sha(path):
    with safe(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def inventory(root):
    root = safe(root, directory=True)
    result, seen = {}, set()
    for base, dirs, files in os.walk(safe(root, directory=True), onerror=_raise):
        for name in sorted(dirs + files):
            path = Path(base) / name
            rel = path.relative_to(root).as_posix()
            require(rel.casefold() not in seen, "case alias")
            seen.add(rel.casefold())
            if name in dirs:
                safe(path, directory=True)
                require(any(path.iterdir()), "unexpected empty directory")
            elif rel != "stage.json":
                child(root, rel)
                result[rel] = [path.stat().st_size, sha(path)]
    return dict(sorted(result.items()))


def _raise(error):
    raise error


def git(*args, cwd=BASE):
    return subprocess.check_output(["git", *args], cwd=cwd, text=True, encoding="utf8").strip()


def verify_authority(bundle, permission):
    p = safe(bundle / "protocol", directory=True)
    identity = read(bundle / "identity.json")
    require(len(identity["files"]) == 7 and set(x.name for x in p.iterdir()) == set(identity["files"]), "protocol file set")
    for name, h in identity["files"].items():
        require(sha(child(p, name)) == h, "protocol byte mismatch")
    check = validate_protocol(p)
    spec = read(p / "research-protocol.json")
    state_path = bundle / "archive/candidate/source-state.json"
    state = read(state_path)
    require(sha(state_path) == spec["framework_source_state_sha256"]
            and state["commit"] == spec["framework_commit"] and state["clean"] is True
            and git("rev-parse", state["commit"] + "^{tree}") == state["tree"], "framework baseline")
    require(identity["frozen"] is True and identity["protocol_version"] == VERSION
            and identity["freeze_record_sha256"] == spec["D5_record_sha256"]
            and identity["approved_candidate_sha256"] == spec["approved_candidate_sha256"]
            and validate_protocol(bundle / "approved/protocol")["fingerprint"] == spec["approved_candidate_sha256"],
            "approved-to-frozen identity")
    require(check["valid"] and check["fingerprint"] == identity["frozen_sha256"] == FROZEN
            and spec["protocol_version"] == VERSION and spec["status"] == "FROZEN"
            and spec["frozen"] is True and spec["researcher_approval"]["approved"] is True
            and sha(bundle / "D5.json") == spec["D5_record_sha256"]
            and read(bundle / "D5.json")["approved_candidate_sha256"] == spec["approved_candidate_sha256"]
            and sha(bundle / "decisions.json") == spec["decision_supplement_sha256"]
            and sha(bundle / "Table-10.md") == spec["table_10_sha256"], "D5 linkage")
    cases = read(p / "case-manifest.json")["formal_cases"]
    auth, errors = load_stage8_authorization(safe(permission), FROZEN)
    require(not errors and auth == read(permission) and auth["version"] == VERSION
            and auth["authorizer"] == read(bundle / "D5.json")["approved_by"]
            and auth["statement"].strip() and datetime.fromisoformat(auth["recorded_local"]).utcoffset() is not None
            and auth["cases"] == {k: c["expected_commit"] for k, c in cases.items()}, "authorization")
    return spec, cases


def verify_code(framework, commit):
    """Allow only the independently inspected adapter diff against the D5 tree."""
    require(git("rev-parse", commit + "^") == framework, "wrong adapter baseline")
    files = set(git("diff", "--name-only", framework, commit).splitlines())
    allowed = {"analysis/persistence_graph/" + name + ".py" for name in
               ("formal_integrity", "formal_adapter", "formal_evidence", "formal_scoring",
                "accuracy", "robustness", "stage6_evidence", "stage7_evaluation")}
    allowed.update({"analysis/tests/test_formal_adapter.py", "analysis/tests/test_stage6_evidence.py"})
    require(files <= allowed and "analysis/persistence_graph/formal_adapter.py" in files,
            "unexpected scientific module changes")


def admission(bundle, permission, review, code):
    spec, cases = verify_authority(bundle, permission)
    require(code in cases, "unknown case")
    # Registration is a separate post-review decision. No flag, path or test mode grants trust.
    if not TRUSTED_ADAPTERS or sha(review) not in TRUSTED_ADAPTERS:
        raise FormalExecutionBlocked("Independent review of exact adapter commit required")
    from .leiden import igraph_versions
    require(sys.version_info[:2] == (3, 12) and igraph_versions() == ("0.11.9", "0.10.16"),
            "runtime differs from reviewed environment")
    record = read(review)
    commit = record["adapter_commit"]
    require(record["decision"] == "accepted" and record["independent"] is True
            and record["reviewer"].strip() and date.fromisoformat(record["date"])
            and record["reviewer"].strip().casefold() != read(permission)["authorizer"].strip().casefold()
            and record["findings"] is not None and record["corrections"] is not None
            and record["retest"] == "passed" and record["test_evidence_sha256"]
            and all(sha(child(review.parent, name)) == h for name, h in record["test_evidence_sha256"].items())
            and not record["exceptions"] and record["protocol"] == FROZEN
            and record["authorization_sha256"] == sha(permission)
            and record["framework"] == spec["framework_commit"], "invalid review")
    verify_code(spec["framework_commit"], commit)
    require(not git("status", "--porcelain", "--untracked-files=all") and git("rev-parse", "HEAD^") == commit
            and git("diff", "--name-only", commit, "HEAD") == "analysis/persistence_graph/stage8_cases.py",
            "unreviewed source or registry commit")
    baseline = git("show", commit + ":analysis/persistence_graph/stage8_cases.py")
    require(git("show", "HEAD:analysis/persistence_graph/stage8_cases.py") ==
            baseline.replace("TRUSTED_ADAPTERS = ()", f'TRUSTED_ADAPTERS = ("{sha(review)}",)'),
            "registry change exceeds review scope")
    return dict(case=code, revision=cases[code]["expected_commit"], protocol=FROZEN,
                repository=cases[code]["repository"], project=cases[code]["build_project"], name=cases[code]["name"],
                framework=spec["framework_commit"], adapter=commit, registration=git("rev-parse", "HEAD"),
                authority=sha(permission), review=sha(review)), cases[code]


def verify_chain(stages, identity, expected):
    parent = None
    require(len(stages) <= len(PHASES), "unknown stage")
    for phase, folder in zip(PHASES, stages):
        manifest = read(folder / "stage.json")
        require(manifest["schema"] == SCHEMA and manifest["phase"] == phase
                and manifest["identity"] == identity and manifest["parent"] == parent
                and manifest["status"] == "complete" and manifest["files"]
                and manifest["files"] == inventory(folder), "broken evidence chain: " + phase)
        if "adapter" in identity:
            verify_stage(folder, phase, identity, parent, manifest)
        parent = sha(folder / "stage.json")
    require(parent == expected, "tip mismatch")


def verify_stage(folder, phase, identity, parent, manifest):
    """Reject fabricated or transplanted packages even if their hashes are self-consistent."""
    from .leiden import igraph_versions
    req = read(folder / "request.json")
    fixed = {"request.json", "process.json"}
    if phase == "build":
        fixed.update({"licence.txt", "provenance.json", "dependencies.json", "products-3.json", "products-4.json"})
    elif phase == "extract":
        from .stage6_evidence import EXPORTS
        fixed.update({"exposure.json", "cli-binaries.json", "documents.json", "frame.json", "predictions.json",
                      "bulk-audit.json", *("raw/" + name for name in EXPORTS)})
    elif phase == "draw":
        fixed.update({"selection.json", "mapping.json", *("R01/" + name for name in
                      read(folder / "mapping.json")["blank_hashes"])})
    elif phase == "originals":
        fixed.update({"original.json", "locked/lock.json", "locked/review-form.csv",
                      "locked/timing-form.csv", "locked/validation.json"})
    elif phase == "references":
        fixed.add("references.json")
    elif phase == "attempts":
        fixed.update({"graphs.json", "history.json", "runtime.json"})
        fixed.update(row["run_id"] + ".attempt.json" for row in read(folder / "history.json"))
        if "resume" in req:
            fixed.add("lineage.json")
    elif phase == "score":
        fixed.add("results.json")
    elif phase == "replay":
        fixed.add("comparison.json")
    require(req["case"] == identity["case"] and req["phase"] == phase and req["tip"] == parent
            and manifest["python"] == sys.version and manifest["platform"] == platform.platform()
            and manifest["elapsed_ns"] >= 0 and manifest["command"]
            and all(datetime.fromisoformat(manifest[k]).utcoffset() is not None for k in ("started", "finished"))
            and read(folder / "process.json")["runtime"] == list(igraph_versions()), "stage runtime or request mismatch")
    if phase in ("build", "extract"):
        names = [f"build-{i}" for i in range(5)] if phase == "build" else ["extractor-build", "extractor"]
        for name in names:
            fixed.update(name + suffix for suffix in (".json", ".stdout", ".stderr"))
            log = read(folder / (name + ".json"))
            require(log["returncode"] == 0 and log["command"] and log["duration_ns"] >= 0
                    and all(name+"."+channel in manifest["files"] for channel in ("stdout", "stderr")),
                    "missing or failed build log")
    require(phase == "release" or fixed == set(manifest["files"]), "unexpected files in " + phase)
    if phase == "build":
        require((folder / "build-1.stdout").read_text().strip() == identity["revision"]
                and read(folder / "products-3.json") == read(folder / "products-4.json") != {}
                and sha(folder / "licence.txt") == read(folder / "provenance.json")["licence_sha256"]
                and read(folder / "dependencies.json"), "build provenance")
    elif phase == "extract":
        from .formal_evidence import prediction_locks
        frame = read(folder / "frame.json")
        raw = read(folder / "raw/manifest.json")
        docs = read(folder / "documents.json")
        require(frame["revision"] == docs["Commit"] == raw["Commit"] == identity["revision"]
                and frame["case"] == docs["Case"] == raw["Case"] == identity["name"]
                and frame["repository"]["url"] == identity["repository"]
                and frame["root_project"] == docs["RootProject"] == identity["project"]
                and not docs["Failures"] and raw["Counts"]["compileErrors"] == 0
                and frame["eligibility"] == "ELIGIBLE" and frame["document_hash"] == sha(folder / "documents.json")
                and frame["hashes"] == {name: sha(folder / "raw" / name) for name in EXPORTS}
                and read(folder / "predictions.json") == prediction_locks(frame), "extraction provenance")


@contextmanager
def publish(out, phase, identity, parent):
    out.mkdir(exist_ok=False)
    safe(out, directory=True)
    start = time.monotonic_ns()
    record = dict(schema=SCHEMA, identity=identity, parent=parent, phase=phase, started=now(),
                  machine=platform.machine(), processor=platform.processor(), logical_cpus=os.cpu_count(),
                  command=sys.argv, python=sys.version, platform=platform.platform(), status="failure")
    try:
        yield
        record["status"] = "complete"
    except BaseException as exc:
        record["error"] = repr(exc)
        raise
    finally:
        record.update(finished=now(), elapsed_ns=time.monotonic_ns()-start, files=inventory(out))
        write(out / "stage.json", record)


def registered_revision(revision):
    """Reject pinned inputs outside an admitted stage, including direct helper calls."""
    from .stage6_cases import DEFAULT_FORMAL_CASES
    if revision in {x["expected_commit"] for x in DEFAULT_FORMAL_CASES.values()}:
        if not TRUSTED_ADAPTERS or _active.get() != revision:
            raise FormalExecutionBlocked("Use the independently registered Stage 8 entry point")


_active = ContextVar("stage8_admitted_revision", default=None)
