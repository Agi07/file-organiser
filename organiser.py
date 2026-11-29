"""File Organiser: sorts a messy folder into category subfolders, safely.

  python organiser.py FOLDER            preview only, nothing is moved
  python organiser.py FOLDER --apply    do it (asks first)
  python organiser.py FOLDER --undo     put everything back from the last run
"""

import argparse
import sys
from pathlib import Path

from mover import apply_plan, load_log
from planner import build_plan, describe_plan
from safety import UnsafeFolderError, check_folder
from undo import undo_last_run


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="organiser.py",
        description="Sort the files in a folder into category subfolders. "
                    "By default this only shows a preview and moves nothing.",
    )
    parser.add_argument("folder", help="the folder to organise (put quotes around it if it has spaces)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="really move the files")
    mode.add_argument("--undo", action="store_true", help="reverse the most recent run")
    parser.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    return parser


def confirm(question: str, assume_yes: bool, ask=input) -> bool:
    if assume_yes:
        return True
    answer = ask(f"{question} [y/N]: ").strip().lower()
    return answer in ("y", "yes")


def run_preview(folder: Path) -> int:
    plan = build_plan(folder)
    print(describe_plan(plan, folder))
    if plan.moves:
        print("\nThis was only a preview. Nothing was moved.")
        print("Add --apply to do it for real. You can undo it afterwards with --undo.")
    return 0


def run_apply(folder: Path, assume_yes: bool, ask=input) -> int:
    plan = build_plan(folder)
    print(describe_plan(plan, folder))
    if not plan.moves:
        print("\nNothing to do.")
        return 0

    print()
    if not confirm(f"Move {len(plan.moves)} file(s) in {folder}?", assume_yes, ask):
        print("Cancelled. Nothing was moved.")
        return 0

    result = apply_plan(plan, folder)
    print(f"\nMoved {len(result.moved)} file(s).")
    if result.failed:
        print(f"{len(result.failed)} file(s) could not be moved:")
        for move, message in result.failed:
            print(f"  {move.source.name}: {message}")
    if result.moved:
        print("To put everything back, run the same command with --undo instead of --apply.")
    return 1 if result.failed else 0


def run_undo(folder: Path, assume_yes: bool, ask=input) -> int:
    log = load_log(folder)
    if not log["runs"]:
        print("There is nothing to undo in this folder.")
        return 0

    last = log["runs"][-1]
    print(f"The last run was on {last['time']} and moved {len(last['moves'])} file(s).")
    if not confirm("Put them back?", assume_yes, ask):
        print("Cancelled. Nothing was changed.")
        return 0

    result = undo_last_run(folder)
    print(f"\nRestored {len(result.restored)} file(s).")
    if result.failed:
        print(f"{len(result.failed)} file(s) could not be restored:")
        for entry, message in result.failed:
            print(f"  {entry['to']}: {message}")
        print("Run --undo again once the problem is fixed.")
        return 1
    return 0


def main(argv=None, ask=input) -> int:
    args = build_parser().parse_args(argv)

    try:
        folder = check_folder(args.folder)
    except UnsafeFolderError as error:
        print(f"Refusing to run: {error}")
        return 2

    try:
        if args.apply:
            return run_apply(folder, args.yes, ask)
        if args.undo:
            return run_undo(folder, args.yes, ask)
        return run_preview(folder)
    except ValueError as error:  # for example a damaged undo log
        print(f"Error: {error}")
        return 1


if __name__ == "__main__":
    sys.exit(main())