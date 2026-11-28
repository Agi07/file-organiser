"""Works out what would move where. This module never touches any files."""

from dataclasses import dataclass, field
from pathlib import Path

from categories import classify


@dataclass
class Move:
    source: Path
    destination: Path
    category: str


@dataclass
class Plan:
    moves: list = field(default_factory=list)
    skipped: list = field(default_factory=list)  # (path, reason) pairs


def unique_destination(destination: Path, reserved: set) -> Path:
    """Never overwrite: if the name is taken, add (1), (2) and so on."""
    if not destination.exists() and str(destination).lower() not in reserved:
        return destination

    counter = 1
    while True:
        candidate = destination.with_name(f"{destination.stem} ({counter}){destination.suffix}")
        if not candidate.exists() and str(candidate).lower() not in reserved:
            return candidate
        counter += 1


def build_plan(folder: Path) -> Plan:
    """Look at the files directly inside a folder and plan where each should go.

    Only the top level is looked at. Subfolders and what is inside them are
    never touched.
    """
    folder = Path(folder)
    plan = Plan()
    reserved = set()

    for path in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
        if path.is_symlink():
            plan.skipped.append((path, "shortcut or symbolic link"))
            continue
        if path.is_dir():
            continue  # subfolders are left alone
        if path.name.startswith("."):
            plan.skipped.append((path, "hidden file"))
            continue

        category = classify(path.name)
        category_folder = folder / category
        if category_folder.exists() and not category_folder.is_dir():
            plan.skipped.append((path, f"a file named '{category}' is in the way"))
            continue

        destination = unique_destination(category_folder / path.name, reserved)
        reserved.add(str(destination).lower())
        plan.moves.append(Move(path, destination, category))

    return plan


def describe_plan(plan: Plan, folder: Path) -> str:
    """Turn a plan into readable text, grouped by category."""
    folder = Path(folder)
    lines = []

    by_category = {}
    for move in plan.moves:
        by_category.setdefault(move.category, []).append(move)

    for category in sorted(by_category):
        moves = by_category[category]
        lines.append(f"{category} ({len(moves)})")
        for move in moves:
            target = move.destination.relative_to(folder).as_posix()
            lines.append(f"  {move.source.name}  ->  {target}")
        lines.append("")

    if plan.skipped:
        lines.append(f"Skipped ({len(plan.skipped)})")
        for path, reason in plan.skipped:
            lines.append(f"  {path.name}  ({reason})")
        lines.append("")

    lines.append(f"{len(plan.moves)} file(s) would be moved, {len(plan.skipped)} skipped.")
    return "\n".join(lines)


if __name__ == "__main__":
    import sys

    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("practice")
    if not target.is_dir():
        print(f"'{target}' is not a folder. Run make_practice_folder.py first.")
        sys.exit(1)
    print(describe_plan(build_plan(target), target))