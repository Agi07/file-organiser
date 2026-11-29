# File Organiser

A safe command-line tool that sorts a messy folder, like Downloads, into tidy category subfolders. It shows a preview first, never overwrites a file, and can undo everything.

![Tests](https://github.com/Agi07/file-organiser/actions/workflows/tests.yml/badge.svg)

![Screenshot of the preview](docs/demo.png)
![Screenshot of the preview](docs/demo2.png)

## Features

- **Preview by default.** Nothing moves unless you add `--apply`, and it asks for confirmation first.
- **Undo.** Every run is logged, so `--undo` puts the files back exactly where they came from.
- **Never overwrites.** If `report.pdf` already exists in the destination, the new file becomes `report (1).pdf`.
- **Safety checks.** It refuses to run on drive roots, system folders, your whole user folder, code projects and its own folder.
- Skips hidden files, shortcuts and subfolders, so nothing it should not touch is touched.
- 52 automated tests, run on Linux and Windows for every push
- Uses only the Python standard library, with nothing to install

## How to use it

```
python organiser.py "C:\Users\you\Downloads\messy_folder"
```

This shows a preview and moves nothing. Then:

```
python organiser.py "C:\Users\you\Downloads\messy_folder" --apply
python organiser.py "C:\Users\you\Downloads\messy_folder" --undo
```

| Option | What it does |
|---|---|
| *(none)* | Preview only |
| `--apply` | Move the files, after asking for confirmation |
| `--undo` | Reverse the most recent run, after asking |
| `--yes` | Skip the confirmation question |

Put quotes around paths that contain spaces. Try it on a **copy** of a folder first.

To experiment safely, `python make_practice_folder.py` creates a `practice` folder full of empty fake files.

## Where files go

| Folder | Examples |
|---|---|
| Images | jpg, png, gif, webp, svg, heic |
| Documents | pdf, doc, docx, txt, md |
| Spreadsheets | xls, xlsx, csv |
| Presentations | ppt, pptx |
| Videos | mp4, mkv, mov |
| Audio | mp3, wav, flac |
| Archives | zip, rar, 7z, tar, gz |
| Code | py, js, html, css, java, json, sql |
| Installers | exe, msi, apk |
| Other | everything else |

The full list is in `categories.py` and is easy to change.

## Safety decisions

| Risk | How this project handles it |
|---|---|
| Moving files by mistake | Preview by default, a confirmation question, and a log so every run can be undone. |
| Overwriting a file | The tool checks both when planning and again just before each move, and numbers the file instead. Undo does the same. |
| Running on the wrong folder | It refuses drive roots, system folders, your whole user folder, code projects (anything with a `.git` folder) and its own folder. The real path is resolved first, so a shortcut to a protected folder is refused too. |
| A tampered undo log (path traversal) | The log is checked for the right shape, and every path in it must stay inside the organised folder. Paths like `../../x` or `C:\x`, or shortcuts pointing outside, are refused. |
| Crashes and interruptions | The log is written in one step, and files already moved are recorded even if you press Ctrl + C. |
| One bad file stopping everything | A file that cannot be moved is reported and the rest continue. |

## Run the tests

```
python -m unittest -v
```

The tests only ever use temporary folders, never your real files.

## Project structure

```
organiser.py             the command-line tool
categories.py            which extension goes in which folder
planner.py               works out what would move where (never touches files)
mover.py                 moves files and writes the undo log
undo.py                  reverses the last run
safety.py                refuses dangerous folders
make_practice_folder.py  builds a practice folder of fake files
test_file_organiser.py   automated tests
```

## Limitations

- Only the files directly inside the folder are organised. Subfolders are never entered.
- Files are sorted by their **extension**, not their contents. A file with the wrong extension goes to the wrong folder.
- Only files whose names start with a dot count as hidden. Windows "hidden" attributes are not checked.
- There is a tiny gap between checking that a spot is free and moving the file. A program that changes the folder in that exact moment could cause a problem, although the tool will not overwrite anything it can see.
- Undo needs the `.organiser_log.json` file. If you delete it, that run can no longer be undone.
- The categories are fixed in `categories.py`, with no settings file.
- Tested with Python 3.12 on Linux and Windows.

## What I learned

How to separate deciding from doing so a risky tool can offer a preview, why a file you wrote yourself is still untrusted input when you read it back (path traversal), how to check that a path really stays inside a folder, how to write tests that use temporary folders, and why safe defaults matter in anything that changes files.

Built by Moagi Makhudu, BSc Information Technology student.