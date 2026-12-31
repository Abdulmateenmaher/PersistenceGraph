"""Read-only evidence archiving for validated Stage 8 synthetic packages.

Originals are never modified or moved. A package is copied byte-for-byte into
a brand-new isolated archive directory, with an archive manifest recording
both the source manifest digest and every copied file's SHA-256.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from .stage6_cases import fingerprint_file
from .stage6_reporting import SYNTHETIC_BANNER, hash_tree
from .stage7_inputs import encode
from .stage8_orchestration import isolated, validate_package

ARCHIVE_MANIFEST = "archive-manifest.json"


def archive_package(source, archive_dir, ident: dict) -> dict:
    """Copy a validated synthetic package into a fresh separate archive tree."""
    source = isolated(source)
    archive = isolated(archive_dir)
    if archive.exists():
        raise FileExistsError("archive destination already exists")
    if archive.is_relative_to(source) or source.is_relative_to(archive):
        raise ValueError("archive must be outside the source package")
    source_manifest, state = validate_package(source, ident)
    hashes = hash_tree(source)
    archive.mkdir(parents=True, exist_ok=False)
    payload = archive / "package"
    payload.mkdir(exist_ok=False)
    for relative in sorted(hashes):
        src = source / relative
        dst = payload / relative
        dst.parent.mkdir(parents=True, exist_ok=True)
        with src.open("rb") as reader, dst.open("xb") as writer:
            shutil.copyfileobj(reader, writer)
    copied = hash_tree(payload)
    if copied != hashes:
        raise ValueError("archive copy differs from source evidence")
    manifest = {
        "banner": SYNTHETIC_BANNER,
        "synthetic": True,
        "identity": ident,
        "source_manifest_sha256": source_manifest,
        "source_resume_state": state["status"],
        "hashes": copied,
    }
    with (archive / ARCHIVE_MANIFEST).open("xb") as handle:
        handle.write(encode(manifest))
    return {
        "status": "ARCHIVED",
        "archive_manifest": fingerprint_file(archive / ARCHIVE_MANIFEST),
        "source_manifest": source_manifest,
        "files": len(copied),
    }


def validate_archive(archive_dir, ident: dict) -> str:
    root = isolated(archive_dir)
    manifest = json.loads((root / ARCHIVE_MANIFEST).read_bytes())
    if manifest["identity"] != ident or manifest["synthetic"] is not True:
        raise ValueError("incompatible or non-synthetic archive")
    hashes = hash_tree(root / "package")
    if hashes != manifest["hashes"]:
        raise ValueError("archive evidence hash mismatch")
    return fingerprint_file(root / ARCHIVE_MANIFEST)
