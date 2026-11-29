"""Refuses to organise folders where moving files could cause real damage."""

import os
from pathlib import Path
from typing import Optional


class UnsafeFolderError(Exception):
    """Raised when a folder is not safe to organise."""


def protected_folders() -> list:
    """System folders that must never be organised (including everything inside them)."""
    folders = []
    if os.name == "nt":
        for name in ("SystemRoot", "windir", "ProgramFiles", "ProgramFiles(x86)",
                     "ProgramW6432", "ProgramData"):
            value = os.environ.get(name)
            if value:
                folders.append(Path(value))
    else:
        for name in ("/bin", "/boot", "/dev", "/etc", "/lib", "/lib64",
                     "/proc", "/sbin", "/sys", "/usr"):
            folders.append(Path(name))
    return folders


def _parts(path: Path) -> tuple:
    """Path pieces in a form that compares correctly (case-insensitive on Windows)."""
    return tuple(os.path.normcase(part) for part in path.parts)


def same_or_inside(path: Path, parent: Path) -> bool:
    """True if `path` is `parent` itself or somewhere inside it."""
    p, q = _parts(path), _parts(parent)
    return p[:len(q)] == q


def unsafe_reason(
    folder: Path,
    protected: Optional[list] = None,
    own_folder: Optional[Path] = None,
    home: Optional[Path] = None,
) -> Optional[str]:
    """Explain why a folder is unsafe, or return None if it is fine.

    `folder` must already be resolved (real path, no shortcuts).
    """
    protected = protected_folders() if protected is None else protected
    home = Path.home().resolve() if home is None else home
    own_folder = Path(__file__).resolve().parent if own_folder is None else own_folder

    if folder.parent == folder:
        return "that is the top of a drive. Pick a specific folder instead."

    if same_or_inside(home, folder):
        return "that is your whole user folder (or a folder that contains it). Pick a subfolder like Downloads."

    for system_folder in protected:
        try:
            system_folder = system_folder.resolve()
        except OSError:
            continue
        if same_or_inside(folder, system_folder):
            return f"that is part of the system folder {system_folder}."

    if _parts(folder) == _parts(own_folder.resolve()):
        return "that is the folder this program lives in."

    if (folder / ".git").exists():
        return "that looks like a code project (it has a .git folder). Organising it would break it."

    return None


def check_folder(path_text: str, **overrides) -> Path:
    """Turn what the user typed into a safe, real folder path, or raise UnsafeFolderError."""
    try:
        folder = Path(path_text).expanduser().resolve()
    except (OSError, RuntimeError) as error:
        raise UnsafeFolderError(f"cannot read that path ({error}).")

    if not folder.exists():
        raise UnsafeFolderError(f"'{path_text}' does not exist.")
    if not folder.is_dir():
        raise UnsafeFolderError(f"'{path_text}' is a file, not a folder.")

    reason = unsafe_reason(folder, **overrides)
    if reason:
        raise UnsafeFolderError(reason)
    return folder