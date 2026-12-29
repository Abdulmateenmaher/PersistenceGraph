"""Stage 6 preparation: an in-memory reviewer file list, independent of sampling."""

from __future__ import annotations

import csv
import io
from collections.abc import Sequence
from pathlib import PureWindowsPath


def reviewer_index(ordered_paths: Sequence[str]) -> bytes:
    """Serialize only the final presentation order and repository-relative C# paths.

    The caller owns shuffling and exposure screening. No source access, prediction
    fields, private identifiers, labels or sampling metadata cross this interface.
    """
    if not ordered_paths or isinstance(ordered_paths, (str, bytes)):
        raise ValueError("Expected a nonempty sequence of presentation paths.")
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(("review_order", "relative_path"))
    seen: set[str] = set()
    for position, path in enumerate(ordered_paths, start=1):
        if not isinstance(path, str):
            raise ValueError("Expected a path string, not a private record.")
        relative = path.replace("\\", "/")
        if (PureWindowsPath(relative).anchor or ":" in relative
                or any(part in ("", ".", "..") for part in relative.split("/"))
                or any(ord(ch) < 32 for ch in relative)
                or relative.lstrip().startswith(("=", "+", "-", "@"))
                or not relative.lower().endswith(".cs")):
            raise ValueError(f"Invalid reviewer path at position {position}.")
        if relative in seen:
            raise ValueError(f"Duplicate reviewer path at position {position}.")
        seen.add(relative)
        writer.writerow((position, relative))
    return output.getvalue().encode("utf-8")
