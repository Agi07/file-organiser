"""Which folder each type of file belongs in."""

from pathlib import Path

CATEGORIES = {
    "Images": {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".svg", ".heic", ".tiff"},
    "Documents": {".pdf", ".doc", ".docx", ".txt", ".rtf", ".odt", ".md"},
    "Spreadsheets": {".xls", ".xlsx", ".csv", ".ods"},
    "Presentations": {".ppt", ".pptx", ".odp", ".key"},
    "Videos": {".mp4", ".mkv", ".mov", ".avi", ".wmv", ".webm"},
    "Audio": {".mp3", ".wav", ".flac", ".aac", ".m4a", ".ogg"},
    "Archives": {".zip", ".rar", ".7z", ".tar", ".gz"},
    "Code": {".py", ".js", ".html", ".css", ".java", ".cs", ".cpp", ".c", ".json", ".sql", ".ps1", ".sh"},
    "Installers": {".exe", ".msi", ".apk", ".dmg"},
}

DEFAULT_CATEGORY = "Other"


def _build_lookup() -> dict:
    """Flip the table around so an extension can be looked up directly."""
    lookup = {}
    for category, extensions in CATEGORIES.items():
        for extension in extensions:
            if extension in lookup:
                raise ValueError(f"{extension} is listed in two categories")
            lookup[extension] = category
    return lookup


_EXTENSION_TO_CATEGORY = _build_lookup()


def classify(filename: str) -> str:
    """Return the category for a file name, based on its extension."""
    extension = Path(filename).suffix.lower()
    return _EXTENSION_TO_CATEGORY.get(extension, DEFAULT_CATEGORY)


if __name__ == "__main__":
    samples = [
        "holiday.jpg", "PHOTO.PNG", "report.pdf", "budget.xlsx", "slides.pptx",
        "song.mp3", "backup.zip", "backup.tar.gz", "script.py", "setup.exe",
        "README", "notes", "weird.xyz", "archive.", ".bashrc",
    ]
    for name in samples:
        print(f"{name:16} -> {classify(name)}")