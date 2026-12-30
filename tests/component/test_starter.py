"""start_songster.py: starts Songster, updates it when asked, and puts the old one back if
the new version stops right away."""
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")


def load():
    spec = importlib.util.spec_from_file_location("start_songster", os.path.join(ROOT, "tools", "start_songster.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Starter(unittest.TestCase):
    def setUp(self):
        self.s = load()
        self.folder = tempfile.mkdtemp(prefix="songster")
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.write("songster.py", "old")
        self.runs, self.updates = [], 0
        self.out = []

    def write(self, name, text):
        path = os.path.join(self.folder, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)

    def read(self, name):
        with open(os.path.join(self.folder, name)) as f:
            return f.read()

    def songster(self, *codes):
        """Each start ends with the next (code, seconds)."""
        codes = list(codes)

        def run(folder, args):
            self.runs.append((self.read("songster.py"), list(args)))
            return codes.pop(0)
        return run

    def updater(self, result, new="new"):
        def update(folder):
            self.updates += 1
            if result.get("ok") and result.get("backup"):
                self.write(result["backup"] + "/songster.py", self.read("songster.py"))
                self.write("songster.py", new)
                self.write("added.py", "x")
            with open(os.path.join(folder, "update_result.json"), "w") as f:
                json.dump(result, f)
        return update

    GOOD = {"ok": True, "before": "2.12.0", "after": "2.13.0", "backup": "backups/update-1",
            "kept": ["songster.py"], "added": ["added.py"]}

    def test_an_ordinary_stop(self):
        code = self.s.main(self.folder, ["--allow-clicking"], self.songster((0, 300)), self.updater({}))
        self.assertEqual((code, self.updates), (0, 0))
        self.assertEqual(self.runs, [("old", ["--allow-clicking"])])

    def test_update_then_the_new_one_without_a_new_page(self):
        code = self.s.main(self.folder, ["--allow-clicking"],
                           self.songster((75, 60), (0, 900)), self.updater(self.GOOD))
        self.assertEqual((code, self.updates), (0, 1))
        self.assertEqual(self.runs, [("old", ["--allow-clicking"]),
                                     ("new", ["--allow-clicking", "--no-browser"])])

    def test_a_new_version_that_stops_at_once_is_undone(self):
        code = self.s.main(self.folder, [], self.songster((75, 60), (1, 2), (0, 900)),
                           self.updater(self.GOOD))
        self.assertEqual(code, 0)
        self.assertEqual([r[0] for r in self.runs], ["old", "new", "old"])
        self.assertFalse(os.path.exists(os.path.join(self.folder, "added.py")))
        result = json.loads(self.read("data/update_result.json"))
        self.assertEqual((result["ok"], result["crashed"]), (False, True))

    def test_a_late_error_isnt_blamed_on_the_update(self):
        code = self.s.main(self.folder, [], self.songster((75, 60), (1, 600)), self.updater(self.GOOD))
        self.assertEqual(code, 1)
        self.assertEqual(self.read("songster.py"), "new")

    def test_a_failed_update_starts_the_old_one_again(self):
        code = self.s.main(self.folder, [], self.songster((75, 60), (0, 900)),
                           self.updater({"ok": False, "why": "no internet"}))
        self.assertEqual(code, 0)
        self.assertEqual(self.runs, [("old", []), ("old", ["--no-browser"])])

    def test_updating_twice(self):
        code = self.s.main(self.folder, [], self.songster((75, 60), (75, 600), (0, 900)),
                           self.updater(self.GOOD))
        self.assertEqual((code, self.updates), (0, 2))

    def test_the_launchers_start_it(self):
        with open(os.path.join(ROOT, "Songster.command")) as f:
            self.assertIn("start_songster.py", f.read())
        with open(os.path.join(ROOT, "Songster.bat")) as f:
            self.assertIn("start_songster.py", f.read())
