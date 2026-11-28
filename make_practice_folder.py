"""Creates a 'practice' folder full of empty fake files to test the organiser safely."""

import shutil
from pathlib import Path

PRACTICE = Path(__file__).parent / "practice"

FILES = [
    "holiday.jpg", "PHOTO.PNG", "report.pdf", "budget.xlsx", "slides.pptx",
    "song.mp3", "movie.mp4", "backup.zip", "backup.tar.gz", "script.py",
    "setup.exe", "notes", "weird.xyz", ".hidden_note.txt",
]


def main() -> None:
    assert PRACTICE.name == "practice"  # safety: only ever delete this folder
    if PRACTICE.exists():
        shutil.rmtree(PRACTICE)
    PRACTICE.mkdir()

    for name in FILES:
        (PRACTICE / name).touch()

    # A subfolder that must be left alone.
    (PRACTICE / "old stuff").mkdir()
    (PRACTICE / "old stuff" / "ancient.docx").touch()

    # A file that already exists where report.pdf would go, to test duplicates.
    (PRACTICE / "Documents").mkdir()
    (PRACTICE / "Documents" / "report.pdf").touch()

    print(f"Created {PRACTICE} with {len(FILES)} fake files.")


if __name__ == "__main__":
    main()
    