"""CLI entrypoint for the Table C9 pilot manual-review timer (Stage 5D/5-final).

Subcommands mirror the timer state machine in
``analysis.persistence_graph.pilot_timer`` so the timer state persists across
separate PowerShell invocations. ``finish`` can also write the computed timing
row into ``pilot-timing-form.csv`` (after a timestamped backup of that file).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .persistence_graph.pilot_timer import (
    TimerError,
    backup_file,
    finish_timer,
    get_status,
    pause_timer,
    reset_timer,
    resume_timer,
    start_timer,
    update_timing_row,
)


def _emit(payload: dict) -> None:
    print(json.dumps(payload, indent=2))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Table C9 pilot manual-review timer.")
    sub = parser.add_subparsers(dest="action", required=True)

    def add_state(p: argparse.ArgumentParser) -> None:
        p.add_argument("--state", required=True, type=Path, help="Timer state JSON path.")

    p_start = sub.add_parser("start", help="Start a review timer.")
    add_state(p_start)
    p_start.add_argument("--run-id", required=True)
    p_start.add_argument("--file-id", required=True)
    p_start.add_argument("--relative-path", required=True)
    p_start.add_argument("--group", required=True)

    p_pause = sub.add_parser("pause", help="Pause a running timer.")
    add_state(p_pause)

    p_resume = sub.add_parser("resume", help="Resume a paused timer.")
    add_state(p_resume)

    p_finish = sub.add_parser("finish", help="Finish the timer and optionally write the timing row.")
    add_state(p_finish)
    p_finish.add_argument("--timing-csv", type=Path, default=None, help="pilot-timing-form.csv to update.")
    p_finish.add_argument("--file-id", default=None, help="file_id for the timing row (required with --timing-csv).")
    p_finish.add_argument("--identified-operations", default="", help="Operation count recorded by the reviewer.")
    p_finish.add_argument("--negative-file-indicator", default="", help="true/false negative-file indicator.")
    p_finish.add_argument("--reviewer-notes", default="", help="Optional reviewer notes for the timing row.")

    p_status = sub.add_parser("status", help="Show current timer state.")
    add_state(p_status)

    p_reset = sub.add_parser("reset", help="Archive current state and return to idle.")
    add_state(p_reset)

    args = parser.parse_args(argv)

    try:
        if args.action == "start":
            state = start_timer(
                args.state,
                run_id=args.run_id,
                file_id=args.file_id,
                relative_path=args.relative_path,
                group=args.group,
            )
            _emit({"action": "start", "state": state})
        elif args.action == "pause":
            _emit({"action": "pause", "state": pause_timer(args.state)})
        elif args.action == "resume":
            _emit({"action": "resume", "state": resume_timer(args.state)})
        elif args.action == "finish":
            timing = finish_timer(args.state)
            payload: dict = {"action": "finish", "timing": timing}
            if args.timing_csv is not None:
                if not args.file_id:
                    raise TimerError("--file-id is required when --timing-csv is given.")
                backup = backup_file(args.timing_csv)
                values = {
                    "start_time": timing["start_time"],
                    "finish_time": timing["finish_time"],
                    "paused_minutes": str(timing["paused_minutes"]),
                    "active_review_minutes": str(timing["active_review_minutes"]),
                }
                if args.identified_operations:
                    values["identified_operations"] = args.identified_operations
                if args.negative_file_indicator:
                    values["negative_file_indicator"] = args.negative_file_indicator
                if args.reviewer_notes:
                    values["reviewer_notes"] = args.reviewer_notes
                row = update_timing_row(args.timing_csv, args.file_id, values)
                payload["timing_csv"] = str(args.timing_csv)
                payload["backup"] = str(backup) if backup else None
                payload["row"] = row
            _emit(payload)
        elif args.action == "status":
            _emit({"action": "status", "state": get_status(args.state)})
        elif args.action == "reset":
            _emit({"action": "reset", "result": reset_timer(args.state)})
    except (TimerError, ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
