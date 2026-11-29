"""Moves files according to a plan, and records every move so it can be undone."""

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from planner import Plan, unique_destination

LOG_NAME = ".organiser_log.json"  # starts with a dot, so the planner ignores it


@dataclass
class Result:
    moved: list = field(default_factory=list)   # (source, destination) pairs that worked
    failed: list = field(default_factory=list)  # (Move, message) pairs that did not


def log_path(folder: Path) -> Path:
    return Path(folder) / LOG_NAME


def _is_valid_log(data) -> bool:
    """Check the log has the shape we expect. A log file can be edited, so never assume."""
    if not isinstance(data, dict) or data.get("version") != 1:
        return False
    runs = data.get("runs")
    if not isinstance(runs, list):
        return False
    for run in runs:
        if not isinstance(run, dict) or not isinstance(run.get("time"), str):
            return False
        moves = run.get("moves")
        if not isinstance(moves, list):
            return False
        for move in moves:
            if not isinstance(move, dict):
                return False
            if not isinstance(move.get("from"), str) or not isinstance(move.get("to"), str):
                return False
    return True


def load_log(folder: Path) -> dict:
    """Read the undo log. Returns an empty log if there is none yet."""
    path = log_path(folder)
    if not path.exists():
        return {"version": 1, "runs": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError(f"The undo log is damaged ({error}). Move or delete {path} to continue.")
    if not _is_valid_log(data):
        raise ValueError(f"The undo log has an unexpected format. Move or delete {path} to continue.")
    return data


def save_log(folder: Path, data: dict) -> None:
    """Write the log in one step, so a crash cannot leave half a file."""
    path = log_path(folder)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    temp.replace(path)


def apply_plan(plan: Plan, folder: Path) -> Result:
    """Carry out a plan. Never overwrites a file, and never stops on a single failure."""
    folder = Path(folder)
    log = load_log(folder)  # fail early, before moving anything, if the log is damaged
    result = Result()

    try:
        for move in plan.moves:
            destination = move.destination
            try:
                if not move.source.exists():
                    raise FileNotFoundError("the file is no longer there")
                if destination.exists():
                    # Something appeared since the plan was made. Pick a free name.
                    destination = unique_destination(destination, set())
                destination.parent.mkdir(parents=True, exist_ok=True)
                move.source.rename(destination)
            except OSError as error:
                result.failed.append((move, str(error)))
                continue
            result.moved.append((move.source, destination))
    finally:
        # Even if the run is interrupted, record what was already moved.
        if result.moved:
            log["runs"].append({
                "time": datetime.now().isoformat(timespec="seconds"),
                "moves": [
                    {
                        "from": source.relative_to(folder).as_posix(),
                        "to": destination.relative_to(folder).as_posix(),
                    }
                    for source, destination in result.moved
                ],
            })
            save_log(folder, log)

    return result


def _show_tree(folder: Path) -> None:
    for path in sorted(folder.rglob("*"), key=lambda p: p.as_posix().lower()):
        depth = len(path.relative_to(folder).parts) - 1
        print("  " * depth + path.name + ("/" if path.is_dir() else ""))


if __name__ == "__main__":
    # Until the safety checks exist (Step 5), this demo only ever touches the practice folder.
    from make_practice_folder import PRACTICE, main as make_practice
    from planner import build_plan

    make_practice()
    outcome = apply_plan(build_plan(PRACTICE), PRACTICE)
    print(f"\nMoved {len(outcome.moved)} file(s), {len(outcome.failed)} failed.\n")
    _show_tree(PRACTICE)
    print("\nLog:")
    print(log_path(PRACTICE).read_text(encoding="utf-8"))