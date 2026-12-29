"""Table C9 pilot manual-review timer state machine (Stage 5D/5-final).

A small, dependency-free state machine that persists review timing across
separate process invocations (the PowerShell ``Start-PilotReviewTimer.ps1``
wrapper calls these functions). The state is stored as JSON in the manual
review directory so a timer can be paused, resumed and finished across
separate PowerShell invocations without losing state.

State machine
-------------
    idle -> running (start)
    running -> paused (pause)
    paused -> running (resume)
    running|paused -> finished (finish)

Invariants enforced here (mirrored by the form validator):
- Double starting is refused while a timer is running or paused.
- Finishing before starting is refused.
- Resuming when not paused (or starting when not finished/idle) is refused.
- Pause durations are subtracted exactly once: the in-progress pause interval is
  added to ``accumulated_paused_minutes`` only when the pause ends (resume or
  finish), so a pause can never be double-subtracted.
- A finished timing is never silently replaced: ``start`` refuses while a
  finished timing exists for the same file unless an explicit reset is requested.
  A finished state belonging to a different file is archived and a fresh timer
  starts (multi-file guided workflow).

The module never reads or classifies source files and never touches the review
form. Timing rows are updated in place, one row per ``file_id``.
"""

from __future__ import annotations

import csv
import json
import shutil
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

SCHEMA_VERSION = 1

STATUS_IDLE = "idle"
STATUS_RUNNING = "running"
STATUS_PAUSED = "paused"
STATUS_FINISHED = "finished"

STATE_FILENAME = "pilot-timer-state.json"


def _now(now: datetime | str | None) -> datetime:
    if now is None:
        return datetime.now().replace(microsecond=0)
    if isinstance(now, str):
        return datetime.fromisoformat(now)
    return now


def _fmt(dt: datetime | None) -> str | None:
    return dt.strftime("%Y-%m-%d %H:%M:%S") if dt is not None else None


def _parse(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value)


def _empty_state(run_id: str, file_id: str, relative_path: str, group: str) -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "run_id": run_id,
        "file_id": file_id,
        "relative_path": relative_path,
        "group": group,
        "status": STATUS_IDLE,
        "start_time": None,
        "finished_time": None,
        "accumulated_paused_minutes": 0.0,
        "pause_start_time": None,
        "last_updated": None,
    }


def load_state(state_path: Path, *, run_id: str, file_id: str, relative_path: str, group: str) -> dict:
    """Load timer state, creating an idle state when none exists."""
    state_path = Path(state_path)
    if not state_path.is_file():
        return _empty_state(run_id, file_id, relative_path, group)
    raw = json.loads(state_path.read_text(encoding="utf-8-sig"))
    state = _empty_state(
        run_id,
        raw.get("file_id", file_id),
        raw.get("relative_path", relative_path),
        raw.get("group", group),
    )
    state["run_id"] = raw.get("run_id", run_id)
    state["status"] = raw.get("status", STATUS_IDLE)
    state["start_time"] = raw.get("start_time")
    state["finished_time"] = raw.get("finished_time")
    state["accumulated_paused_minutes"] = float(raw.get("accumulated_paused_minutes", 0.0))
    state["pause_start_time"] = raw.get("pause_start_time")
    state["last_updated"] = raw.get("last_updated")
    return state


def save_state(state_path: Path, state: dict, *, now: datetime | str | None = None) -> None:
    """Atomically persist timer state."""
    state_path = Path(state_path)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    stamp = _fmt(_now(now))
    state = dict(state)
    state["last_updated"] = stamp
    payload = json.dumps(state, indent=2, sort_keys=True) + "\n"
    tmp = state_path.with_suffix(state_path.suffix + ".tmp")
    tmp.write_text(payload, encoding="utf-8")
    tmp.replace(state_path)


class TimerError(ValueError):
    """Raised on an illegal timer transition or an unsafe overwrite."""


def start_timer(
    state_path: Path,
    *,
    run_id: str,
    file_id: str,
    relative_path: str,
    group: str,
    now: datetime | str | None = None,
) -> dict:
    """Start a review timer. Refuses to start while running/paused or when a
    finished timing already exists **for the same file** (use ``reset_timer``
    to start a fresh review of that file; finished timings are never silently
    replaced). A finished state belonging to a *different* file is archived
    first and a fresh timer starts for the new file — the finished timing row
    itself lives in the timing form and is never touched here.
    """
    moment = _now(now)
    state = load_state(state_path, run_id=run_id, file_id=file_id, relative_path=relative_path, group=group)
    if state["status"] in (STATUS_RUNNING, STATUS_PAUSED):
        if state["file_id"] == file_id:
            raise TimerError(f"Timer is already active (status: {state['status']}). Pause or finish it first.")
        raise TimerError(
            f"Timer state is active for a different file ({state['file_id']}). "
            "Finish or reset that timer before starting a new one."
        )
    if state["status"] == STATUS_FINISHED:
        if state["file_id"] == file_id:
            raise TimerError(
                "A finished timing already exists for this file. Use reset_timer to start a fresh review; "
                "finished timings are never silently replaced."
            )
        # Finished state for a different file: archive it for provenance and
        # start a fresh timer for the new file (guided multi-file workflow).
        if state["start_time"]:
            backup_file(state_path, when=moment)
    state = _empty_state(run_id, file_id, relative_path, group)
    state.update(
        run_id=run_id,
        file_id=file_id,
        relative_path=relative_path,
        group=group,
        status=STATUS_RUNNING,
        start_time=_fmt(moment),
        finished_time=None,
        accumulated_paused_minutes=0.0,
        pause_start_time=None,
    )
    save_state(state_path, state, now=moment)
    return state


def pause_timer(state_path: Path, *, now: datetime | str | None = None) -> dict:
    moment = _now(now)
    state = load_state(state_path, run_id="", file_id="", relative_path="", group="")
    if state["status"] != STATUS_RUNNING:
        raise TimerError(f"Can only pause a running timer (status: {state['status']}).")
    state["status"] = STATUS_PAUSED
    state["pause_start_time"] = _fmt(moment)
    save_state(state_path, state, now=moment)
    return state


def resume_timer(state_path: Path, *, now: datetime | str | None = None) -> dict:
    moment = _now(now)
    state = load_state(state_path, run_id="", file_id="", relative_path="", group="")
    if state["status"] != STATUS_PAUSED:
        raise TimerError(f"Can only resume a paused timer (status: {state['status']}).")
    pause_start = _parse(state["pause_start_time"])
    if pause_start is not None:
        state["accumulated_paused_minutes"] = round(
            state["accumulated_paused_minutes"] + (moment - pause_start).total_seconds() / 60.0, 3
        )
    state["status"] = STATUS_RUNNING
    state["pause_start_time"] = None
    save_state(state_path, state, now=moment)
    return state


def finish_timer(
    state_path: Path, *, now: datetime | str | None = None,
    write_row: Callable[[dict, dict], None] | None = None,
) -> dict:
    """Finish the timer and return the computed timing values.

    Returns a dict with ``start_time``, ``finish_time``, ``paused_minutes`` and
    ``active_review_minutes`` ready to write into ``pilot-timing-form.csv``.
    """
    moment = _now(now)
    state = load_state(state_path, run_id="", file_id="", relative_path="", group="")
    if state["status"] not in (STATUS_RUNNING, STATUS_PAUSED):
        raise TimerError(f"Can only finish a running or paused timer (status: {state['status']}).")
    start = _parse(state["start_time"])
    if start is None:
        raise TimerError("Cannot finish a timer that was never started.")
    if state["status"] == STATUS_PAUSED:
        pause_start = _parse(state["pause_start_time"])
        if pause_start is not None:
            state["accumulated_paused_minutes"] = round(
                state["accumulated_paused_minutes"] + (moment - pause_start).total_seconds() / 60.0, 3
            )
    state["status"] = STATUS_FINISHED
    state["finished_time"] = _fmt(moment)
    state["pause_start_time"] = None
    total_minutes = (moment - start).total_seconds() / 60.0
    active = total_minutes - state["accumulated_paused_minutes"]
    if active < 0:
        # Clock skew / rounding: clamp to zero but never fabricate a negative duration.
        active = 0.0
    timing = {
        "start_time": _fmt(start),
        "finish_time": _fmt(moment),
        "paused_minutes": round(state["accumulated_paused_minutes"], 3),
        "active_review_minutes": round(active, 3),
    }
    # A rejected/locked CSV must leave the timer resumable.
    if write_row is not None:
        write_row(state, timing)
    save_state(state_path, state, now=moment)
    return timing


def reset_timer(state_path: Path, *, now: datetime | str | None = None) -> dict:
    """Archive the current state and return to idle. Requires an explicit call."""
    moment = _now(now)
    state = load_state(state_path, run_id="", file_id="", relative_path="", group="")
    archive = None
    if state["status"] != STATUS_IDLE and state["start_time"]:
        archive = backup_file(state_path, when=moment)
    fresh = _empty_state(
        state.get("run_id", ""),
        state.get("file_id", ""),
        state.get("relative_path", ""),
        state.get("group", ""),
    )
    save_state(state_path, fresh, now=moment)
    return {"reset": True, "archived_to": str(archive) if archive else None, "state": fresh}


def get_status(state_path: Path) -> dict:
    """Return a summary of the current timer state (for display / recovery checks)."""
    state_path = Path(state_path)
    if not state_path.is_file():
        return {"exists": False, "status": STATUS_IDLE}
    state = load_state(state_path, run_id="", file_id="", relative_path="", group="")
    return {
        "exists": True,
        "run_id": state["run_id"],
        "group": state["group"],
        "status": state["status"],
        "file_id": state["file_id"],
        "relative_path": state["relative_path"],
        "start_time": state["start_time"],
        "finished_time": state["finished_time"],
        "accumulated_paused_minutes": state["accumulated_paused_minutes"],
        "pause_start_time": state["pause_start_time"],
    }


def backup_path(path: Path, *, when: datetime | str | None = None) -> Path | None:
    """Return a timestamped backup path for ``path`` (does not create it)."""
    path = Path(path)
    if not path.exists():
        return None
    stamp = _now(when).strftime("%Y%m%d_%H%M%S")
    target = path.with_name(f"{path.name}.bak-{stamp}")
    index = 0
    while target.exists():
        index += 1
        target = path.with_name(f"{path.name}.bak-{stamp}-{index}")
    return target


def backup_file(path: Path, *, when: datetime | str | None = None) -> Path | None:
    """Copy ``path`` to a timestamped backup and return the backup path."""
    target = backup_path(path, when=when)
    if target is None:
        return None
    shutil.copy2(path, target)
    return target


def _detect_bom(path: Path) -> bool:
    with path.open("rb") as handle:
        return handle.read(3) == b"\xef\xbb\xbf"


def update_timing_row(
    timing_csv: Path,
    file_id: str,
    values: dict[str, str],
    *,
    force: bool = False,
) -> dict:
    """Update (or create) the single timing row for ``file_id`` in ``pilot-timing-form.csv``.

    Only the row whose ``file_id`` matches is modified; every other row and the
    header are preserved. A row that already carries a finished timing is refused
    unless ``force`` is set, so a completed timing can never be accidentally
    replaced. The file is rewritten with the same encoding/BOM as the original.
    """
    timing_csv = Path(timing_csv)
    if not timing_csv.is_file():
        raise TimerError(f"Timing CSV not found: {timing_csv}")

    with timing_csv.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = list(reader.fieldnames or [])
        if "file_id" not in fieldnames:
            raise TimerError(f"Timing CSV missing 'file_id' column: {timing_csv}")
        rows = [dict(row) for row in reader]

    matched = [r for r in rows if (r.get("file_id") or "").strip() == file_id]
    if len(matched) > 1:
        raise TimerError(f"Timing CSV has {len(matched)} rows for file_id '{file_id}' (expected at most one).")

    if matched and not force:
        existing = matched[0]
        if (existing.get("finish_time") or "").strip() and (existing.get("active_review_minutes") or "").strip():
            raise TimerError(
                f"Timing row for file_id '{file_id}' already has a finished timing; refusing to replace it."
            )

    if matched:
        target = matched[0]
    else:
        target = {name: "" for name in fieldnames}
        target["file_id"] = file_id
        rows.append(target)

    for key, value in values.items():
        if key in target:
            target[key] = value

    encoding = "utf-8-sig" if _detect_bom(timing_csv) else "utf-8"
    tmp = timing_csv.with_suffix(".csv.tmp")
    with tmp.open("w", encoding=encoding, newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({name: row.get(name, "") for name in fieldnames})
    tmp.replace(timing_csv)
    return target
