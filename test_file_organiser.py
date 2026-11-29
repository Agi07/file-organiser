"""Automated tests for the file organiser. Run: python -m unittest -v

Every test works inside its own temporary folder, so no real files are ever touched.
"""

import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import categories
import mover
import organiser
import planner
import safety
import undo


class TempFolderTest(unittest.TestCase):
    """Gives each test an empty temporary folder, removed afterwards."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.folder = Path(self._tmp.name).resolve()

    def make(self, *names, text=None):
        """Create files directly inside the test folder. Each file holds its own name."""
        for name in names:
            path = self.folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(name if text is None else text, encoding="utf-8")

    def names(self, folder=None):
        folder = folder or self.folder
        return sorted(p.name for p in folder.iterdir())

    def symlink_or_skip(self, link: Path, target: Path):
        try:
            os.symlink(target, link, target_is_directory=target.is_dir())
        except (OSError, NotImplementedError):
            self.skipTest("this system does not allow creating symbolic links")


# ---------- File types ----------

class TestCategories(unittest.TestCase):
    def test_known_extensions(self):
        self.assertEqual(categories.classify("holiday.jpg"), "Images")
        self.assertEqual(categories.classify("report.pdf"), "Documents")
        self.assertEqual(categories.classify("budget.xlsx"), "Spreadsheets")
        self.assertEqual(categories.classify("song.mp3"), "Audio")
        self.assertEqual(categories.classify("setup.exe"), "Installers")

    def test_extension_is_case_insensitive(self):
        self.assertEqual(categories.classify("PHOTO.PNG"), "Images")
        self.assertEqual(categories.classify("Report.PDF"), "Documents")

    def test_double_extension_uses_the_last_part(self):
        self.assertEqual(categories.classify("backup.tar.gz"), "Archives")

    def test_unknown_missing_and_hidden_names_go_to_other(self):
        for name in ["notes", "weird.xyz", "archive.", ".bashrc"]:
            self.assertEqual(categories.classify(name), "Other", name)

    def test_no_extension_belongs_to_two_categories(self):
        total = sum(len(extensions) for extensions in categories.CATEGORIES.values())
        self.assertEqual(total, len(categories._EXTENSION_TO_CATEGORY))


# ---------- Planning (never touches files) ----------

class TestPlanner(TempFolderTest):
    def test_files_are_planned_into_category_folders(self):
        self.make("holiday.jpg", "report.pdf", "notes")
        plan = planner.build_plan(self.folder)
        planned = {m.source.name: m.destination.relative_to(self.folder).as_posix() for m in plan.moves}
        self.assertEqual(planned, {
            "holiday.jpg": "Images/holiday.jpg",
            "report.pdf": "Documents/report.pdf",
            "notes": "Other/notes",
        })

    def test_planning_does_not_move_anything(self):
        self.make("holiday.jpg", "report.pdf")
        planner.build_plan(self.folder)
        self.assertEqual(self.names(), ["holiday.jpg", "report.pdf"])

    def test_subfolders_and_their_contents_are_left_alone(self):
        self.make("old stuff/ancient.docx", "a.pdf")
        plan = planner.build_plan(self.folder)
        self.assertEqual([m.source.name for m in plan.moves], ["a.pdf"])

    def test_hidden_files_are_skipped_with_a_reason(self):
        self.make(".secret.txt", "a.pdf")
        plan = planner.build_plan(self.folder)
        self.assertEqual([m.source.name for m in plan.moves], ["a.pdf"])
        self.assertEqual(plan.skipped[0][0].name, ".secret.txt")
        self.assertIn("hidden", plan.skipped[0][1])

    def test_existing_file_is_never_overwritten_in_the_plan(self):
        self.make("report.pdf", "Documents/report.pdf")
        plan = planner.build_plan(self.folder)
        self.assertEqual(plan.moves[0].destination.name, "report (1).pdf")

    def test_numbering_continues_when_several_copies_exist(self):
        self.make("report.pdf", "Documents/report.pdf", "Documents/report (1).pdf")
        plan = planner.build_plan(self.folder)
        self.assertEqual(plan.moves[0].destination.name, "report (2).pdf")

    def test_a_file_named_like_a_category_folder_is_skipped_safely(self):
        self.make("Documents", "x.pdf")
        plan = planner.build_plan(self.folder)
        self.assertEqual([p.name for p, _ in plan.skipped], ["x.pdf"])
        self.assertIn("in the way", plan.skipped[0][1])

    def test_symbolic_links_are_skipped(self):
        self.make("real.pdf")
        self.symlink_or_skip(self.folder / "link.pdf", self.folder / "real.pdf")
        plan = planner.build_plan(self.folder)
        self.assertEqual([m.source.name for m in plan.moves], ["real.pdf"])
        self.assertEqual(plan.skipped[0][0].name, "link.pdf")

    def test_empty_folder_gives_an_empty_plan(self):
        plan = planner.build_plan(self.folder)
        self.assertEqual((plan.moves, plan.skipped), ([], []))

    def test_description_mentions_counts_and_skipped_files(self):
        self.make("a.pdf", "b.jpg", ".hidden")
        text = planner.describe_plan(planner.build_plan(self.folder), self.folder)
        self.assertIn("2 file(s) would be moved, 1 skipped.", text)
        self.assertIn("Documents (1)", text)
        self.assertIn(".hidden", text)


# ---------- Moving files ----------

class TestMover(TempFolderTest):
    def test_files_are_moved_with_their_content(self):
        self.make("holiday.jpg", "report.pdf")
        result = mover.apply_plan(planner.build_plan(self.folder), self.folder)
        self.assertEqual(len(result.moved), 2)
        self.assertEqual((self.folder / "Images" / "holiday.jpg").read_text(), "holiday.jpg")
        self.assertEqual((self.folder / "Documents" / "report.pdf").read_text(), "report.pdf")
        self.assertFalse((self.folder / "holiday.jpg").exists())

    def test_the_log_records_relative_paths(self):
        self.make("holiday.jpg")
        mover.apply_plan(planner.build_plan(self.folder), self.folder)
        log = json.loads(mover.log_path(self.folder).read_text())
        self.assertEqual(log["version"], 1)
        self.assertEqual(log["runs"][0]["moves"], [{"from": "holiday.jpg", "to": "Images/holiday.jpg"}])

    def test_a_file_that_appears_after_planning_is_not_overwritten(self):
        self.make("photo.jpg")
        plan = planner.build_plan(self.folder)
        self.make("Images/photo.jpg", text="PRECIOUS")
        result = mover.apply_plan(plan, self.folder)
        self.assertEqual((self.folder / "Images" / "photo.jpg").read_text(), "PRECIOUS")
        self.assertEqual((self.folder / "Images" / "photo (1).jpg").read_text(), "photo.jpg")
        self.assertEqual(result.failed, [])

    def test_a_vanished_file_fails_but_the_others_still_move(self):
        self.make("a.pdf", "b.jpg", "c.mp3")
        plan = planner.build_plan(self.folder)
        (self.folder / "b.jpg").unlink()
        result = mover.apply_plan(plan, self.folder)
        self.assertEqual((len(result.moved), len(result.failed)), (2, 1))

    def test_a_damaged_log_stops_everything_before_any_move(self):
        self.make("a.pdf")
        mover.log_path(self.folder).write_text("{broken")
        with self.assertRaises(ValueError):
            mover.apply_plan(planner.build_plan(self.folder), self.folder)
        self.assertTrue((self.folder / "a.pdf").exists())

    def test_a_log_with_the_wrong_shape_is_rejected(self):
        bad = {"version": 1, "runs": [{"time": "x", "moves": [{"from": 5}]}]}
        mover.log_path(self.folder).write_text(json.dumps(bad))
        with self.assertRaises(ValueError):
            mover.load_log(self.folder)

    def test_two_runs_are_both_kept_in_the_log(self):
        self.make("a.pdf")
        mover.apply_plan(planner.build_plan(self.folder), self.folder)
        self.make("b.pdf")
        mover.apply_plan(planner.build_plan(self.folder), self.folder)
        self.assertEqual(len(mover.load_log(self.folder)["runs"]), 2)

    def test_an_interrupted_run_still_records_what_was_moved(self):
        self.make("a.pdf", "b.pdf", "c.pdf")
        real_rename = Path.rename
        calls = {"count": 0}

        def interrupt_on_second(path, target):
            calls["count"] += 1
            if calls["count"] == 2:
                raise KeyboardInterrupt
            return real_rename(path, target)

        plan = planner.build_plan(self.folder)
        with patch.object(Path, "rename", interrupt_on_second):
            with self.assertRaises(KeyboardInterrupt):
                mover.apply_plan(plan, self.folder)

        moves = mover.load_log(self.folder)["runs"][0]["moves"]
        self.assertEqual(moves, [{"from": "a.pdf", "to": "Documents/a.pdf"}])


# ---------- Undo ----------

class TestUndo(TempFolderTest):
    def organise(self):
        return mover.apply_plan(planner.build_plan(self.folder), self.folder)

    def test_undo_puts_everything_back_and_tidies_up(self):
        self.make("holiday.jpg", "report.pdf", "song.mp3")
        self.organise()
        result = undo.undo_last_run(self.folder)
        self.assertEqual(len(result.restored), 3)
        self.assertEqual(self.names(), ["holiday.jpg", "report.pdf", "song.mp3"])  # no folders, no log

    def test_undo_never_overwrites_a_file_that_took_the_spot(self):
        self.make("a.pdf")
        self.organise()
        self.make("a.pdf", text="NEW FILE")
        undo.undo_last_run(self.folder)
        self.assertEqual((self.folder / "a.pdf").read_text(), "NEW FILE")
        self.assertEqual((self.folder / "a (1).pdf").read_text(), "a.pdf")

    def test_a_deleted_file_fails_and_the_run_is_kept_for_a_retry(self):
        self.make("a.pdf", "b.jpg", "c.mp3")
        self.organise()
        (self.folder / "Images" / "b.jpg").unlink()
        result = undo.undo_last_run(self.folder)
        self.assertEqual((len(result.restored), len(result.failed)), (2, 1))
        runs = mover.load_log(self.folder)["runs"]
        self.assertEqual(len(runs), 1)
        self.assertEqual(len(runs[0]["moves"]), 1)

    def test_only_the_last_run_is_undone(self):
        self.make("a.pdf")
        self.organise()
        self.make("z.jpg")
        self.organise()
        undo.undo_last_run(self.folder)
        self.assertTrue((self.folder / "z.jpg").exists())
        self.assertTrue((self.folder / "Documents" / "a.pdf").exists())
        self.assertEqual(len(mover.load_log(self.folder)["runs"]), 1)

    def test_nothing_to_undo_is_a_clear_error(self):
        with self.assertRaises(ValueError):
            undo.undo_last_run(self.folder)

    def test_a_folder_that_already_existed_with_files_is_kept(self):
        self.make("a.pdf", "Documents/mine.pdf")
        self.organise()
        undo.undo_last_run(self.folder)
        self.assertTrue((self.folder / "Documents" / "mine.pdf").exists())

    def write_log(self, moves):
        data = {"version": 1, "runs": [{"time": "x", "moves": moves}]}
        mover.log_path(self.folder).write_text(json.dumps(data))

    def test_path_traversal_in_a_tampered_log_is_refused(self):
        self.make("Images/a.jpg")
        self.write_log([{"from": "../../escaped.jpg", "to": "Images/a.jpg"}])
        result = undo.undo_last_run(self.folder)
        self.assertEqual((len(result.restored), len(result.failed)), (0, 1))
        self.assertIn("outside", result.failed[0][1])
        self.assertTrue((self.folder / "Images" / "a.jpg").exists())

    def test_an_absolute_path_in_a_tampered_log_is_refused(self):
        self.make("Images/a.jpg")
        target = str(self.folder.parent / "stolen.jpg")
        self.write_log([{"from": target, "to": "Images/a.jpg"}])
        result = undo.undo_last_run(self.folder)
        self.assertEqual(len(result.failed), 1)
        self.assertFalse(Path(target).exists())

    def test_a_shortcut_pointing_outside_the_folder_is_refused(self):
        with tempfile.TemporaryDirectory() as outside_name:
            outside = Path(outside_name)
            (outside / "a.jpg").write_text("outside")
            self.symlink_or_skip(self.folder / "Images", outside)
            self.write_log([{"from": "a.jpg", "to": "Images/a.jpg"}])
            result = undo.undo_last_run(self.folder)
            self.assertEqual(len(result.failed), 1)
            self.assertTrue((outside / "a.jpg").exists())


# ---------- Safety checks ----------

class TestSafety(TempFolderTest):
    def reason(self, folder, **overrides):
        settings = {
            "protected": [],
            "home": self.folder / "home" / "user",
            "own_folder": self.folder / "program",
        }
        settings.update(overrides)
        return safety.unsafe_reason(folder, **settings)

    def test_same_or_inside(self):
        a = Path("/a/b")
        self.assertTrue(safety.same_or_inside(Path("/a/b"), a))
        self.assertTrue(safety.same_or_inside(Path("/a/b/c"), a))
        self.assertFalse(safety.same_or_inside(Path("/a/bc"), a))  # looks similar, is not inside
        self.assertFalse(safety.same_or_inside(Path("/a"), a))

    def test_top_of_a_drive_is_refused(self):
        self.assertIn("top of a drive", self.reason(Path(self.folder.anchor)))

    def test_home_folder_and_its_parents_are_refused(self):
        home = self.folder / "home" / "user"
        self.assertIn("whole user folder", self.reason(home))
        self.assertIn("whole user folder", self.reason(home.parent))

    def test_a_subfolder_of_home_is_allowed(self):
        downloads = self.folder / "home" / "user" / "Downloads"
        downloads.mkdir(parents=True)
        self.assertIsNone(self.reason(downloads))

    def test_system_folders_and_what_is_inside_them_are_refused(self):
        system = self.folder / "system"
        (system / "deep" / "er").mkdir(parents=True)
        self.assertIn("system folder", self.reason(system, protected=[system]))
        self.assertIn("system folder", self.reason(system / "deep" / "er", protected=[system]))

    def test_the_programs_own_folder_is_refused(self):
        own = self.folder / "program"
        own.mkdir()
        self.assertIn("lives in", self.reason(own))

    def test_a_git_project_is_refused(self):
        project = self.folder / "project"
        (project / ".git").mkdir(parents=True)
        self.assertIn(".git", self.reason(project))

    def test_a_normal_folder_passes(self):
        normal = self.folder / "messy"
        normal.mkdir()
        self.assertIsNone(self.reason(normal))

    def test_check_folder_rejects_missing_paths_and_files(self):
        self.make("a_file.txt")
        with self.assertRaises(safety.UnsafeFolderError):
            safety.check_folder(str(self.folder / "does_not_exist"))
        with self.assertRaises(safety.UnsafeFolderError):
            safety.check_folder(str(self.folder / "a_file.txt"))

    def test_check_folder_resolves_shortcuts_before_checking(self):
        project = self.folder / "project"
        (project / ".git").mkdir(parents=True)
        self.symlink_or_skip(self.folder / "shortcut", project)
        with self.assertRaises(safety.UnsafeFolderError):
            safety.check_folder(str(self.folder / "shortcut"))


# ---------- The command-line tool ----------

class TestCommandLine(TempFolderTest):
    def run_cli(self, *args, answers=()):
        replies = iter(answers)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = organiser.main([str(self.folder), *args], ask=lambda prompt: next(replies))
        return code, output.getvalue()

    def test_default_is_a_preview_that_moves_nothing(self):
        self.make("a.pdf", "b.jpg")
        code, output = self.run_cli()
        self.assertEqual(code, 0)
        self.assertIn("only a preview", output)
        self.assertEqual(self.names(), ["a.pdf", "b.jpg"])

    def test_apply_with_yes_moves_the_files(self):
        self.make("a.pdf", "b.jpg")
        code, _ = self.run_cli("--apply", "--yes")
        self.assertEqual(code, 0)
        self.assertEqual(self.names(), [".organiser_log.json", "Documents", "Images"])

    def test_apply_asks_first_and_no_cancels(self):
        self.make("a.pdf")
        code, output = self.run_cli("--apply", answers=["n"])
        self.assertEqual(code, 0)
        self.assertIn("Cancelled", output)
        self.assertEqual(self.names(), ["a.pdf"])

    def test_apply_asks_first_and_yes_goes_ahead(self):
        self.make("a.pdf")
        self.run_cli("--apply", answers=["y"])
        self.assertTrue((self.folder / "Documents" / "a.pdf").exists())

    def test_undo_restores_the_files(self):
        self.make("a.pdf", "b.jpg")
        self.run_cli("--apply", "--yes")
        code, output = self.run_cli("--undo", "--yes")
        self.assertEqual(code, 0)
        self.assertIn("Restored 2 file(s)", output)
        self.assertEqual(self.names(), ["a.pdf", "b.jpg"])

    def test_undo_with_nothing_to_undo_is_not_an_error(self):
        code, output = self.run_cli("--undo", "--yes")
        self.assertEqual(code, 0)
        self.assertIn("nothing to undo", output)

    def test_a_refused_folder_exits_with_code_2_and_moves_nothing(self):
        (self.folder / ".git").mkdir()
        self.make("a.pdf")
        code, output = self.run_cli("--apply", "--yes")
        self.assertEqual(code, 2)
        self.assertIn("Refusing to run", output)
        self.assertTrue((self.folder / "a.pdf").exists())

    def test_a_damaged_log_exits_with_code_1_and_moves_nothing(self):
        self.make("a.pdf")
        mover.log_path(self.folder).write_text("{broken")
        code, output = self.run_cli("--apply", "--yes")
        self.assertEqual(code, 1)
        self.assertIn("damaged", output)
        self.assertTrue((self.folder / "a.pdf").exists())

    def test_failed_moves_are_reported_with_exit_code_1(self):
        self.make("a.pdf")
        with patch.object(Path, "rename", side_effect=PermissionError("locked")):
            code, output = self.run_cli("--apply", "--yes")
        self.assertEqual(code, 1)
        self.assertIn("could not be moved", output)

    def test_apply_and_undo_cannot_be_used_together(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as caught:
                organiser.main([str(self.folder), "--apply", "--undo"])
        self.assertEqual(caught.exception.code, 2)


if __name__ == "__main__":
    unittest.main()