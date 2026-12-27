#!/usr/bin/env python3
"""
collect_code.py

Collects all folders, file names, hierarchy, and their code content
into a single .txt file.

Ignores unnecessary files/folders:
  - Virtual environments (.venv, venv, env, .env)
  - Build artifacts (bin, obj, __pycache__)
  - Git directory (.git)
  - NuGet/packages folders
  - Binary files (.exe, .dll, .pdb, .so, .pyc, .png, .jpg, etc.)
  - Lock/cache files
  - Large files (> 2 MB)
"""

import fnmatch
import os
import sys
from datetime import datetime


# ==================== CONFIGURATION ====================

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))   # folder this script lives in
OUTPUT_FILE = "collected_code.txt"                       # output file name
MAX_FILE_SIZE = 2 * 1024 * 1024                          # skip files larger than 2 MB

# Directory names to skip entirely (case-insensitive)
SKIP_DIRS = {
    ".git", ".svn", ".hg",
    ".venv", "venv", "env", ".env",
    "__pycache__", ".ipy",
    "bin", "obj",
    "packages", ".nuget",
    "node_modules",
    ".vscode", ".idea",
    "dist", "build",
    ".github",
    "artifacts",           # generated extraction output
    "publish",             # publish output
    "testresults",         # test runner output
    "coverage",            # coverage reports
}

# File extensions to skip (binary / non-source / unnecessary)
SKIP_EXTENSIONS = {
    ".exe", ".dll", ".pdb", ".so", ".dylib", ".obj", ".o", ".a", ".lib",
    ".pyc", ".pyd", ".pyo", ".class",
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".svg", ".webp",
    ".mp3", ".mp4", ".wav", ".avi", ".mov", ".zip", ".tar", ".gz", ".rar", ".7z",
    ".nupkg", ".snupkg",
    ".lock", ".log", ".cache", ".tmp", ".temp",
    ".pdf", ".docx", ".xlsx",
}

# Specific filenames to skip (exact match, case-insensitive)
SKIP_FILENAMES = {
    ".gitignore", ".gitattributes", "Thumbs.db", "DS_Store",
    "project.assets.json", "project.nuget.cache", "nuget.config",
    "packages.lock.json",
    "collected_code.txt",       # exclude this report from its own collection
    "appsettings.json",         # may contain connection strings / credentials
    "appsettings.*.json",       # environment-specific config with credentials
    "secrets.json",             # user secrets
    "*.user",                   # per-user Visual Studio files
    "*.suo",                    # solution user options
}

# Personal absolute path patterns (credential/pii leakage)
SKIP_PATH_PATTERNS = [
    "users\\", "users/",           # personal home directories
    "appdata", "localappdata",
    "programdata",
    "temp", "tmp",
]


def should_skip_dir(dirname: str) -> bool:
    lower = dirname.lower()
    if lower in SKIP_DIRS:
        return True
    if lower.startswith("."):
        return True
    return False


def should_skip_file(filename: str, filepath: str, rel_path: str) -> bool:
    lower = filename.lower()
    if lower in SKIP_FILENAMES:
        return True
    # Support wildcard filename patterns (e.g., appsettings.*.json, *.user)
    for pattern in SKIP_FILENAMES:
        if "*" in pattern or "?" in pattern:
            if fnmatch.fnmatch(lower, pattern.lower()):
                return True
    _, ext = os.path.splitext(filename)
    if ext.lower() in SKIP_EXTENSIONS:
        return True
    # Skip files under personal/credential-looking RELATIVE path segments.
    # (The absolute path is never inspected: it would match the user's own home
    # directory prefix and skip the whole tree, and it must not leak into output.)
    rel_lower = rel_path.lower().replace("\\", "/").strip("/")
    segments = rel_lower.split("/")
    for pattern in SKIP_PATH_PATTERNS:
        needle = pattern.lower().replace("\\", "/").strip("/")
        if needle in segments or needle in rel_lower:
            return True
    try:
        if os.path.getsize(filepath) > MAX_FILE_SIZE:
            return True
    except OSError:
        return True
    return False


def is_text_file(filepath: str) -> bool:
    try:
        with open(filepath, "rb") as f:
            chunk = f.read(512)
        if b"\x00" in chunk:
            return False
        chunk.decode("utf-8")
        return True
    except (UnicodeDecodeError, OSError):
        return False


def read_file_content(filepath: str) -> str:
    try:
        with open(filepath, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except Exception as e:
        return f"<<<ERROR READING FILE: {e}>>>"

def collect_tree(root_dir: str, output_file: str):
    """Walk the directory tree and write hierarchy + code to output_file."""
    file_count = 0
    dir_count = 0
    skipped_count = 0

    with open(output_file, "w", encoding="utf-8") as out:
        out.write("=" * 80 + "\n")
        out.write("PERSISTENCE GRAPH - CODE COLLECTION REPORT\n")
        out.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        # NOTE: absolute machine paths are intentionally omitted from the report; the
        # collected report is meant to be shared, so only repository-relative paths appear.
        out.write("Root directory: (repository root)\n")
        out.write("=" * 80 + "\n\n")

        # PART 1: Directory & File Hierarchy
        out.write("-" * 80 + "\n")
        out.write("PART 1: FOLDER & FILE HIERARCHY\n")
        out.write("-" * 80 + "\n\n")

        for dirpath, dirnames, filenames in os.walk(root_dir):
            dirnames[:] = [d for d in dirnames if not should_skip_dir(d)]
            dirnames.sort()
            filenames.sort()

            rel_path = os.path.relpath(dirpath, root_dir)
            if rel_path == ".":
                rel_path = "ROOT"

            depth = rel_path.count(os.sep)
            indent = "    " * depth

            # Never print the absolute machine path (or even the checkout folder name).
            display_name = rel_path if rel_path != "." else "ROOT"
            out.write(f"{indent}[DIR] {display_name}/\n")
            dir_count += 1

            for filename in filenames:
                filepath = os.path.join(dirpath, filename)
                if should_skip_file(filename, filepath, os.path.relpath(filepath, root_dir)):
                    skipped_count += 1
                    continue
                out.write(f"{indent}    [FILE] {filename}\n")
                file_count += 1

        out.write(f"\nTotal directories: {dir_count}\n")
        out.write(f"Total files (included): {file_count}\n")
        out.write(f"Total files (skipped): {skipped_count}\n\n")

        # PART 2: File Contents
        out.write("-" * 80 + "\n")
        out.write("PART 2: FILE CONTENTS\n")
        out.write("-" * 80 + "\n\n")

        content_count = 0
        for dirpath, dirnames, filenames in os.walk(root_dir):
            dirnames[:] = [d for d in dirnames if not should_skip_dir(d)]
            dirnames.sort()
            filenames.sort()

            for filename in filenames:
                filepath = os.path.join(dirpath, filename)
                if should_skip_file(filename, filepath, os.path.relpath(filepath, root_dir)):
                    continue
                if not is_text_file(filepath):
                    continue

                rel_path = os.path.relpath(filepath, root_dir)

                out.write("=" * 80 + "\n")
                out.write(f"FILE: {rel_path}\n")
                out.write("=" * 80 + "\n\n")

                content = read_file_content(filepath)
                out.write(content)
                if not content.endswith("\n"):
                    out.write("\n")
                out.write("\n\n")
                content_count += 1

        out.write("-" * 80 + "\n")
        out.write(f"END OF REPORT - {content_count} file(s) included.\n")
        out.write("-" * 80 + "\n")

    print(f"Done! Report written to: {output_file}")
    print(f"Directories: {dir_count} | Files included: {file_count} | Files skipped: {skipped_count}")


if __name__ == "__main__":
    root = sys.argv[1] if len(sys.argv) > 1 else ROOT_DIR
    output = sys.argv[2] if len(sys.argv) > 2 else OUTPUT_FILE

    if not os.path.isdir(root):
        print(f"Error: '{root}' is not a valid directory.")
        sys.exit(1)

    collect_tree(root, output)
