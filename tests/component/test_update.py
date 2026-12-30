"""update_songster.py: the newest version in, the players' own files untouched."""
import contextlib
import importlib.util
import io
import os
import shutil
import socket
import stat
import tempfile
import unittest
import zipfile

from helpers import ROOT

OLD = {"songster.py": 'BUILD = "20261201-000000"\nold game\n', "README.md": "old readme\n",
       "tests/run.py": "old runner\n", "tests/unit/test_gone.py": "a test the new one dropped\n",
       "src/10_part.py": "old part\n", "setup_wizard.command": "old wizard\n"}
NEW = {"songster.py": 'BUILD = "20261230-120000"\nnew game\n', "README.md": "old readme\n",
       "tests/run.py": "new runner\n", "src/10_part.py": "new part\n",
       "setup_wizard.command": "new wizard\n", "update_songster.command": "new launcher\n"}
MINE = {"results.json": "[my games]", "players.json": "{names}", "game_log.txt": "log",
        "phone_key.txt": "abc234", ".python_path": "/my/python", "lib/applemusic_mcp/x.py": "pkg",
        "songs_played.csv": "csv", "notes for me.txt": "keep me"}


def load():
    spec = importlib.util.spec_from_file_location("update_songster",
                                                  os.path.join(ROOT, "update_songster.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Update(unittest.TestCase):
    def setUp(self):
        self.u = load()
        self.tmp = tempfile.mkdtemp(prefix="songster")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.folder = os.path.join(self.tmp, "Songster")
        for name, text in {**OLD, **MINE}.items():
            self.put(name, text)
        self.url = self.zip(NEW)
        with socket.socket() as s:  # a port where no Songster runs
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.ran = []

    def put(self, name, text):
        path = os.path.join(self.folder, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def get(self, name):
        with open(os.path.join(self.folder, name), encoding="utf-8") as f:
            return f.read()

    def zip(self, files, top="songster-main/", executable=("setup_wizard.command",
                                                           "update_songster.command")):
        """The new version, as GitHub gives it: one top folder, with file modes."""
        path = os.path.join(self.tmp, "new.zip")
        with zipfile.ZipFile(path, "w") as z:
            # Even if a download had someone's games in it, they wouldn't overwrite these.
            for name, text in {**files, **{"results.json": "[someone else's games]"}}.items():
                info = zipfile.ZipInfo(top + name)
                info.external_attr = (0o100755 if name in executable else 0o100644) << 16
                z.writestr(info, text)
        return "file://" + path

    def update(self, passes=True, **kw):
        def tests(folder):
            self.ran.append(folder)
            return passes, "OK: 9 tests" if passes else "FAILED: 9 tests, 1 failed"
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = self.u.update(self.folder, kw.get("url", self.url), kw.get("port", self.port),
                                 tests)
        return code, out.getvalue()

    def test_the_new_version_comes_and_the_players_files_stay(self):
        code, said = self.update()
        self.assertEqual(code, 0, said)
        for name, text in NEW.items():
            self.assertEqual(self.get(name), text, name)
        for name, text in MINE.items():
            self.assertEqual(self.get(name), text, name)
        self.assertFalse(os.path.exists(os.path.join(self.folder, "tests/unit/test_gone.py")))
        self.assertIn("build 20261201-000000 -> 20261230-120000", said)
        self.assertEqual(self.ran, [self.folder])

    def test_replaced_files_are_kept_in_a_backup(self):
        self.update()
        backup = os.path.join(self.folder, "backups")
        [only] = os.listdir(backup)
        kept = os.path.join(backup, only)
        with open(os.path.join(kept, "songster.py"), encoding="utf-8") as f:
            self.assertIn("old game", f.read())
        self.assertTrue(os.path.exists(os.path.join(kept, "tests/unit/test_gone.py")))
        self.assertFalse(os.path.exists(os.path.join(kept, "README.md")))     # it didn't change

    def test_failing_tests_undo_everything(self):
        before = {n: self.get(n) for n in {**OLD, **MINE}}
        code, said = self.update(passes=False)
        self.assertEqual(code, 1)
        self.assertEqual({n: self.get(n) for n in before}, before)
        self.assertFalse(os.path.exists(os.path.join(self.folder, "update_songster.command")))
        self.assertIn("the update was undone", said)
        self.assertIn("update_tests.txt", said)

    def test_scripts_stay_runnable(self):
        self.update()
        mode = os.stat(os.path.join(self.folder, "setup_wizard.command")).st_mode
        self.assertTrue(mode & stat.S_IXUSR)
        self.assertFalse(os.stat(os.path.join(self.folder, "README.md")).st_mode & stat.S_IXUSR)

    def test_already_the_newest(self):
        self.update()
        self.ran.clear()
        code, said = self.update()
        self.assertEqual(code, 0)
        self.assertIn("already the newest version (build 20261230-120000)", said)
        self.assertEqual(self.ran, [])

    def test_not_while_songster_is_running(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            s.listen()
            code, said = self.update(port=s.getsockname()[1])
        self.assertEqual(code, 1)
        self.assertIn("Songster is running", said)
        self.assertEqual(self.get("songster.py"), OLD["songster.py"])

    def test_not_in_a_git_copy(self):
        os.mkdir(os.path.join(self.folder, ".git"))
        code, said = self.update()
        self.assertEqual(code, 1)
        self.assertIn("git pull", said)

    def test_a_bad_download_changes_nothing(self):
        for url in (self.zip({"something.py": "x"}), "file://" + os.path.join(self.tmp, "none.zip")):
            code, said = self.update(url=url)
            self.assertEqual(code, 1, said)
            self.assertEqual(self.get("songster.py"), OLD["songster.py"])
        with open(os.path.join(self.tmp, "page.zip"), "w") as f:
            f.write("<html>Not Found</html>")
        code, said = self.update(url="file://" + os.path.join(self.tmp, "page.zip"))
        self.assertIn("wasn't a Songster version", said)

    def test_the_real_tests_run_in_the_updated_folder(self):
        """run_tests itself: the folder's own runner, and its last line."""
        self.put("tests/run.py", "print('OK: 3 tests (unit 3), 0 failed')\n")
        self.assertEqual(self.u.run_tests(self.folder), (True, "OK: 3 tests (unit 3), 0 failed"))
        self.put("tests/run.py", "import sys\nprint('FAILED: 1 failed')\nsys.exit(1)\n")
        self.assertEqual(self.u.run_tests(self.folder), (False, "FAILED: 1 failed"))


if __name__ == "__main__":
    unittest.main()
