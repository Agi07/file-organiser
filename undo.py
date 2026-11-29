"""Puts files back where the last run took them from."""

from dataclasses import dataclass, field
from pathlib import Path

from categories import CATEGORIES, DEFAULT_CATEGORY
from mover import load_log, log_path, save_log
from planner import unique_destination

CATEGORY_FOLDERS = set(CATEGORIES) | {DEFAULT_CATEGORY}


@dataclass
class UndoResult:
    restored: list = field(default_factory=list)  # (from, to) text pairs that worked
    failed: list = field(default_factory=list)    # (entry, message) pairs that did not


def safe_inside(folder: Path, relative: str) -> Path:
    """Turn a path from the log into a real path, but only if it stays inside the folder.

    The log is a file anyone can edit. Without this check, an entry like
    "../../important.txt" could make undo move files outside the organised folder
    (a path traversal attack).
    """
    root = folder.resolve()
    if not relative or Path(relative).is_absolute():
        raise ValueError(f"'{relative}' is not a valid path inside the folder")
    candidate = (root / relative).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        raise ValueError(f"'{relative}' points outside the folder")
    if candidate == root:
        raise ValueError(f"'{relative}' is not a valid path inside the folder")
    return candidate


def _remove_empty_category_folder(folder: Path, moved_file: Path) -> None:
    """Delete the category folder if undoing left it empty. rmdir refuses non-empty folders."""
    parent = moved_file.parent
    if parent.parent == folder.resolve() and parent.name in CATEGORY_FOLDERS:
        try:
            parent.rmdir()
        except OSError:
            pass  # not empty, or in use: leave it


def undo_last_run(folder: Path) -> UndoResult:
    """Reverse the most recent organising run."""
    folder = Path(folder)
    log = load_log(folder)
    if not log["runs"]:
        raise ValueError("There is nothing to undo in this folder.")

    run = log["runs"][-1]
    result = UndoResult()
    still_failed = []

    for entry in reversed(run["moves"]):
        try:
            original = safe_inside(folder, entry["from"])
            current = safe_inside(folder, entry["to"])

            if not current.is_file():
                raise FileNotFoundError("the file is no longer where it was moved to")
            if original.exists():
                original = unique_destination(original, set())  # never overwrite
            original.parent.mkdir(parents=True, exist_ok=True)
            current.rename(original)
        except (OSError, ValueError) as error:
            result.failed.append((entry, str(error)))
            still_failed.append(entry)
            continue

        result.restored.append((entry["to"], original.relative_to(folder.resolve()).as_posix()))
        _remove_empty_category_folder(folder, current)

    if still_failed:
        run["moves"] = list(reversed(still_failed))  # keep these so undo can be tried again
        save_log(folder, log)
    else:
        log["runs"].pop()
        if log["runs"]:
            save_log(folder, log)
        else:
            log_path(folder).unlink()  # nothing left to undo, so tidy the log away

    return result


if __name__ == "__main__":
    import json
    import tempfile

    from make_practice_folder import PRACTICE, main as make_practice
    from mover import _show_tree, apply_plan
    from planner import build_plan

    make_practice()
    moved = apply_plan(build_plan(PRACTICE), PRACTICE)
    print(f"Organised: {len(moved.moved)} file(s) moved.\n")

    outcome = undo_last_run(PRACTICE)
    print(f"Undone: {len(outcome.restored)} restored, {len(outcome.failed)} failed.\n")
    _show_tree(PRACTICE)

    print("\nPath traversal test (a tampered log must be refused):")
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "organised"
        target.mkdir()
        (target / "Images").mkdir()
        (target / "Images" / "a.jpg").touch()
        log_path(target).write_text(json.dumps({
            "version": 1,
            "runs": [{"time": "x", "moves": [{"from": "../../escaped.jpg", "to": "Images/a.jpg"}]}],
        }))
        bad = undo_last_run(target)
        print(" ", bad.failed[0][1])
        print("  file still safe where it was:", (target / "Images" / "a.jpg").exists())