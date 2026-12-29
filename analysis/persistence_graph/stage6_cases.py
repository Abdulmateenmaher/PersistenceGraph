"""Formal-case infrastructure for Stage 6 (Todo / Jellyfin): configuration, source
verification, project discovery, eligibility, fingerprints and execution gating.

Scope and safeguards (Proposal Tables C2/C4 and Section 4.8-4.11):

- Case identities and pinned commits come from Proposal Table C4
  (Todo ``daf46a6d...``, Jellyfin ``17c3d43e...``); build projects from the
  Appendix C build-replay procedure (Todo ``src/Web/Web.csproj``,
  Jellyfin ``Jellyfin.Server/Jellyfin.Server.csproj``) with
  ``OpenApiGenerateDocuments=false`` for the evaluation builds.
- Repository URLs are NOT guessed: they must be supplied by the researcher in
  a case-configuration JSON (or recorded at acquisition). The proposal text
  extract available here carries no repository URLs for the two cases.
- This module never acquires, builds, extracts or partitions a formal case.
  It only loads configuration, verifies an existing checkout's commit,
  discovers projects, applies file eligibility, fingerprints files and
  builds compilation manifests from already-produced build logs.
- Formal experiment execution is blocked while the protocol is DRAFT or the
  researcher approval flag is false (see :func:`formal_execution_gate`).
  There is no bypass switch.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from . import protocol as protocol_module

_COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")

# Proposal Table C4 (source revisions) and Appendix C build replay (projects).
DEFAULT_FORMAL_CASES: dict[str, dict] = {
    "A": {
        "code": "A",
        "name": "Todo",
        "repository": None,  # researcher-supplied at acquisition; never guessed
        "expected_commit": "daf46a6d250f85cf27e0489229f05cd3ccdde891",
        "build_project": "src/Web/Web.csproj",
        "build_properties": {"OpenApiGenerateDocuments": "false"},
        "role": "formal_evaluation_case",
    },
    "B": {
        "code": "B",
        "name": "Jellyfin",
        "repository": None,  # researcher-supplied at acquisition; never guessed
        "expected_commit": "17c3d43ebed013d8f4463dcc45dd5fa616d9f9ab",
        "build_project": "Jellyfin.Server/Jellyfin.Server.csproj",
        "build_properties": {"OpenApiGenerateDocuments": "false"},
        "role": "formal_evaluation_case",
    },
}

CASE_HASH: dict[str, int] = {"A": 1, "B": 2}  # Proposal Section 4.9 size-control seed formula: a = 1 Todo, 2 Jellyfin.

EXCLUDED_SEGMENTS = {"obj", "bin", ".git"}
GENERATED_SUFFIXES = (".g.cs", ".designer.cs", ".generated.cs")


class FormalExecutionBlocked(RuntimeError):
    """Raised when formal experiment execution is requested while blocked."""


def validate_case_config(case: dict, *, where: str = "case") -> dict:
    """Validates one formal-case configuration dict; returns it unchanged."""
    if not isinstance(case, dict):
        raise ValueError(f"{where}: case configuration must be a JSON object")
    code = case.get("code")
    if code not in ("A", "B"):
        raise ValueError(f"{where}: code must be 'A' (Todo) or 'B' (Jellyfin), got {code!r}")
    name = case.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ValueError(f"{where}: name must be a non-empty string")
    commit = case.get("expected_commit")
    if not isinstance(commit, str) or not _COMMIT_RE.match(commit):
        raise ValueError(f"{where}: expected_commit must be a 40-character lowercase hex commit, got {commit!r}")
    build_project = case.get("build_project")
    if not isinstance(build_project, str) or not build_project.endswith(".csproj"):
        raise ValueError(f"{where}: build_project must be a .csproj path, got {build_project!r}")
    if ":" in build_project or build_project.replace("\\", "/").startswith(("/", "../")) or ".." in build_project.replace("\\", "/").split("/"):
        raise ValueError(f"{where}: build_project must be repository-relative without '..', got {build_project!r}")
    repository = case.get("repository")
    if repository is not None and not (isinstance(repository, str) and repository.startswith(("http://", "https://"))):
        raise ValueError(f"{where}: repository must be an http(s) URL or null, got {repository!r}")
    if repository:
        url = urlsplit(repository)
        if not url.hostname or url.username is not None or url.query or url.fragment:
            raise ValueError("Expected a public repository URL without credentials or query")
    props = case.get("build_properties", {})
    if not isinstance(props, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in props.items()):
        raise ValueError(f"{where}: build_properties must be a string-to-string object")
    return case


def load_case_config(path: Path | None = None) -> dict[str, dict]:
    """Loads formal-case configurations: proposal defaults, or a researcher JSON file.

    A supplied file must be ``{"cases": {"A": {...}, "B": {...}}}`` (one or both
    cases). Supplied cases replace the defaults for that code wholesale (no
    silent field-level merging), so an override is always fully explicit.
    """
    cases = copy.deepcopy(DEFAULT_FORMAL_CASES)
    if path is not None:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict) or not isinstance(data.get("cases"), dict) or not data["cases"]:
            raise ValueError("case configuration file must be an object with a non-empty 'cases' object")
        for code, case in data["cases"].items():
            if code not in ("A", "B"):
                raise ValueError(f"unknown formal case code {code!r} (expected 'A' or 'B')")
            cases[code] = validate_case_config(case, where=f"case {code}")
            if cases[code].get("code") != code:
                raise ValueError(f"case key {code!r} disagrees with inner code {cases[code].get('code')!r}")
    for code, case in cases.items():
        validate_case_config(case, where=f"case {code}")
    codes = [c["expected_commit"] for c in cases.values()]
    if len(set(codes)) != len(codes):
        raise ValueError("formal cases must pin distinct commits")
    return cases


def get_case(cases: dict[str, dict], code: str) -> dict:
    if code not in cases:
        raise ValueError(f"unknown formal case code {code!r}; available: {sorted(cases)}")
    return cases[code]


def case_hash(code: str) -> int:
    """Proposal Section 4.9: a = 1 for Todo, 2 for Jellyfin (size-control seeds)."""
    if code not in CASE_HASH:
        raise ValueError(f"unknown formal case code {code!r}")
    return CASE_HASH[code]


def verify_source_commit(source_root: Path, expected_commit: str) -> dict:
    """Verifies an existing checkout's HEAD commit. Never raises for a missing
    checkout/git: the result is an explicit UNAVAILABLE/MISMATCH record."""
    source_root = Path(source_root)
    result: dict = {"expected_commit": expected_commit, "observed_commit": None,
                    "status": "UNAVAILABLE", "reason": ""}
    if not _COMMIT_RE.match(expected_commit or ""):
        result["reason"] = "expected_commit is not a 40-character hex commit"
        return result
    if not source_root.is_dir():
        result["reason"] = f"source root does not exist: {source_root}"
        return result
    if not (source_root / ".git").exists():
        result["reason"] = "source root is not a git checkout (no .git entry)"
        return result
    try:
        proc = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(source_root),
                              capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as exc:
        result["reason"] = f"git rev-parse failed to run: {exc}"
        return result
    observed = (proc.stdout or "").strip().lower()
    if proc.returncode != 0 or not _COMMIT_RE.match(observed):
        result["reason"] = f"git rev-parse HEAD failed (exit {proc.returncode})"
        return result
    result["observed_commit"] = observed
    try:
        status = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"],
                                cwd=source_root, capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as exc:
        result["reason"] = f"cannot verify worktree: {exc}"
        return result
    if status.returncode or status.stdout:
        result["reason"] = "checkout is dirty or git status failed"
        return result
    result["status"] = "MATCH" if observed == expected_commit else "MISMATCH"
    result["reason"] = "HEAD equals the pinned commit" if observed == expected_commit else "HEAD differs from the pinned commit"
    return result


def discover_projects(source_root: Path) -> dict:
    """Discovers solution/project files under a checkout (relative POSIX paths,
    ordinal order), skipping .git/obj/bin. Read-only; acquires nothing."""
    source_root = Path(source_root)
    projects: list[str] = []
    solutions: list[str] = []
    if source_root.is_dir():
        for path in sorted(source_root.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(source_root)
            if any(part in EXCLUDED_SEGMENTS for part in rel.parts):
                continue
            if path.suffix == ".csproj":
                projects.append(rel.as_posix())
            elif path.suffix in (".sln", ".slnx"):
                solutions.append(rel.as_posix())
    return {"projects": sorted(projects), "solutions": sorted(solutions)}


def file_eligibility(relative_path: str) -> tuple[bool, str]:
    """Production-source eligibility for one repository-relative file.

    Mirrors ``protocol/source-exclusions.json`` at file level: C# sources only,
    excluding generated code, obj/bin/.git content, migration files and test
    projects. Class-level exclusions (interfaces, record structs, startup
    seeding) belong to the extractor's production-class scan, not file level.
    Returns (eligible, reason)."""
    rel = relative_path.replace("\\", "/")
    parts = [p for p in rel.split("/") if p not in ("", ".")]
    if ":" in rel or any(p in ("", ".", "..") for p in rel.split("/")):
        return False, "unsafe path (absolute or containing '..')"
    lower = rel.lower()
    if not lower.endswith(".cs"):
        return False, "not a C# source file"
    if any(part.lower() in EXCLUDED_SEGMENTS for part in parts):
        return False, "inside excluded directory (.git/obj/bin)"
    if lower.endswith(GENERATED_SUFFIXES):
        return False, "generated code file"
    if any(part.lower() == "migrations" for part in parts):
        return False, "EF Core migration file"
    if any(part.lower() in {"test", "tests"} or part.lower().endswith(".tests") for part in parts[:-1]):
        return False, "inside a test project directory"
    return True, "eligible production C# source file"


def is_eligible_production_file(relative_path: str) -> bool:
    return file_eligibility(relative_path)[0]


def normalize_relative_path(path: str) -> str:
    """POSIX-normalizes a repository-relative path for stable ordinal ordering."""
    rel = path.replace("\\", "/")
    while rel.startswith("./"):
        rel = rel[2:]
    return rel


def stable_file_id(relative_path: str) -> str:
    digest = hashlib.sha256(normalize_relative_path(relative_path).encode("utf-8")).hexdigest()[:12]
    return f"FILE-{digest}"


def fingerprint_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


@dataclass
class CompilationManifest:
    """Record of a (previously run) compilation: configuration + log evidence.
    Stage 6 infrastructure records outcomes; it does not run builds here."""
    case_code: str
    case_name: str
    expected_commit: str
    observed_commit: str | None
    commit_status: str
    build_project: str
    build_project_exists: bool
    discovered_projects: list[str] = field(default_factory=list)
    discovered_solutions: list[str] = field(default_factory=list)
    build_log_sha256: str | None = None
    build_log_error_lines: int | None = None
    status: str = "UNAVAILABLE"
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "case_code": self.case_code, "case_name": self.case_name,
            "expected_commit": self.expected_commit, "observed_commit": self.observed_commit,
            "commit_status": self.commit_status, "build_project": self.build_project,
            "build_project_exists": self.build_project_exists,
            "discovered_projects": self.discovered_projects,
            "discovered_solutions": self.discovered_solutions,
            "build_log_sha256": self.build_log_sha256,
            "build_log_error_lines": self.build_log_error_lines,
            "status": self.status, "notes": self.notes,
        }


def build_compilation_manifest(case: dict, source_root: Path,
                               build_log_path: Path | None = None) -> CompilationManifest:
    """Builds a compilation manifest for an existing checkout + optional build log.

    Status: RECORDED when the checkout commit matches and a build log is
    supplied (error lines counted, never hidden); otherwise UNAVAILABLE with
    explicit notes. No build is executed by this function."""
    validate_case_config(case, where=f"case {case.get('code')}")
    source_root = Path(source_root)
    commit = verify_source_commit(source_root, case["expected_commit"])
    discovered = discover_projects(source_root)
    build_project = normalize_relative_path(case["build_project"])
    exists = (source_root / build_project).is_file() if source_root.is_dir() else False
    notes: list[str] = []
    log_sha: str | None = None
    error_lines: int | None = None
    if build_log_path is not None:
        log_path = Path(build_log_path)
        if log_path.is_file():
            log_sha = fingerprint_file(log_path)
            text = log_path.read_text(encoding="utf-8-sig", errors="replace")
            error_lines = sum(1 for line in text.splitlines() if " error " in f" {line.lower()} " or line.lower().lstrip().startswith("error"))
        else:
            notes.append(f"build log not found: {log_path}")
    if commit["status"] != "MATCH":
        notes.append(f"commit verification {commit['status']}: {commit['reason']}")
    if not exists:
        notes.append(f"build project not present in checkout: {build_project}")
    status = "UNAVAILABLE"
    if commit["status"] == "MATCH" and exists and log_sha is not None and (error_lines or 0) == 0:
        status = "RECORDED_CLEAN"
    elif commit["status"] == "MATCH" and exists and log_sha is not None:
        status = "RECORDED_WITH_ERRORS"
    return CompilationManifest(
        case_code=case["code"], case_name=case["name"],
        expected_commit=case["expected_commit"], observed_commit=commit["observed_commit"],
        commit_status=commit["status"], build_project=build_project,
        build_project_exists=exists, discovered_projects=discovered["projects"],
        discovered_solutions=discovered["solutions"], build_log_sha256=log_sha,
        build_log_error_lines=error_lines, status=status, notes=notes,
    )


def ensure_empty_output_dir(output_dir: Path, *, overwrite: bool = False) -> Path:
    """Creates output_dir; refuses a non-empty existing directory unless overwrite."""
    output_dir = Path(output_dir)
    if output_dir.exists() and any(output_dir.iterdir()) and not overwrite:
        raise FileExistsError(
            f"Output directory is not empty: {output_dir}. Refusing to overwrite existing artifacts.")
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir


def formal_execution_gate(protocol_dir: Path) -> dict:
    """Decides whether formal experiments may execute. Blocked while the
    protocol is DRAFT, unapproved, invalid, or its fingerprint cannot be
    computed. Returns explicit reasons; never silently allows."""
    protocol_dir = Path(protocol_dir)
    # No trusted approval, review or freeze record exists in this engineering release.
    reasons = ["Stage 5 human validation deferred", "D1-D7 pending",
               "Explicit formal authorization and scientific prerequisites unverified"]
    fingerprint: str | None = None
    status_text: str | None = None
    try:
        fingerprint = protocol_module.compute_protocol_fingerprint(protocol_dir)
    except (OSError, ValueError, AttributeError, TypeError, KeyError) as exc:
        reasons.append(f"protocol fingerprint unavailable: {exc}")
    proto_path = protocol_dir / "research-protocol.json"
    approved = False
    if proto_path.is_file():
        try:
            data = json.loads(proto_path.read_text(encoding="utf-8-sig"))
            status_text = data.get("status")
            approved = (data.get("researcher_approval") or {}).get("approved") is True
        except (OSError, ValueError, AttributeError, TypeError) as exc:
            reasons.append(f"research-protocol.json unreadable: {exc}")
    else:
        reasons.append("research-protocol.json missing")
    if status_text is None or "DRAFT" in str(status_text).upper():
        reasons.append(f"protocol status is not frozen/approved (status={status_text!r})")
    if not approved:
        reasons.append("researcher_approval.approved is false")
    try:
        validation = protocol_module.validate_protocol(protocol_dir)
        if not validation.get("valid"):
            reasons.append(f"protocol validation failed: {validation.get('errors')}")
    except (OSError, ValueError, AttributeError, TypeError, KeyError) as exc:
        reasons.append(f"protocol validation unavailable: {exc}")
    allowed = not reasons
    return {
        "formal_execution_allowed": allowed,
        "protocol_status": status_text,
        "researcher_approved": approved,
        "protocol_fingerprint": fingerprint,
        "blocking_reasons": reasons,
    }


def assert_formal_execution_allowed(protocol_dir: Path) -> dict:
    """Returns the gate dict if allowed; raises FormalExecutionBlocked otherwise."""
    gate = formal_execution_gate(protocol_dir)
    if not gate["formal_execution_allowed"]:
        raise FormalExecutionBlocked(
            "Formal experiment execution is blocked: " + "; ".join(gate["blocking_reasons"]))
    return gate


def guard_revision(revision: str) -> None:
    """Keep the pinned evaluation revisions out of synthetic engineering workflows."""
    if revision in {c["expected_commit"] for c in DEFAULT_FORMAL_CASES.values()}:
        assert_formal_execution_allowed(Path(__file__).resolve().parents[2] / "protocol")
