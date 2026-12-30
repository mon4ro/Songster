"""tests/ci_checks.py: each check finds what it is for."""
import importlib.util
import os
import shutil
import subprocess
import tempfile
import unittest

from helpers import ROOT


def load():
    spec = importlib.util.spec_from_file_location("ci_checks", os.path.join(ROOT, "tests", "ci_checks.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Checks(unittest.TestCase):
    def setUp(self):
        self.c = load()
        self.tmp = tempfile.mkdtemp(prefix="songster")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_home_paths(self):
        for text in ("/Users/aino/Songster/x.py", "C:\\Users\\aino\\Songster", "C:\\\\Users\\\\aino",
                     "/home/aino/songster"):
            self.assertTrue(self.c.HOME.search(text), text)
        for text in ("/Users/<user>/", "%USERPROFILE%", "C:\\Users\\{name}", "/Users/Shared/x",
                     "$HOME/Songster", "~/Songster"):
            self.assertFalse(self.c.HOME.search(text), text)

    def test_a_home_path_in_git_is_found(self):
        subprocess.run(["git", "init", "-q", self.tmp], check=True)
        with open(os.path.join(self.tmp, "notes.md"), "w") as f:
            f.write("see /Users/aino/Songster/log.txt\n")
        subprocess.run(["git", "add", "notes.md"], cwd=self.tmp, check=True)
        [found] = self.c.no_home_paths(self.tmp)
        self.assertIn("notes.md: a home folder's path: /Users/aino", found)

    def test_a_non_ascii_wizard_is_found(self):
        with open(os.path.join(self.tmp, "setup_wizard.ps1"), "w", encoding="utf-8") as f:
            f.write('Write-Host "ok"\nWrite-Host "Käärijä"\n')
        self.assertIn("non-ASCII", self.c.ascii_wizard(self.tmp)[0])

    def test_a_forgotten_rebuild_is_found(self):
        for name in ("assemble.py", "VERSION", "songster.py"):
            shutil.copy2(os.path.join(ROOT, name), self.tmp)
        shutil.copytree(os.path.join(ROOT, "src"), os.path.join(self.tmp, "src"))
        self.assertEqual(self.c.built_matches(self.tmp), [])
        with open(os.path.join(self.tmp, "src", "00_start.py"), "a", encoding="utf-8") as f:
            f.write("\n# changed but not rebuilt\n")
        self.assertIn("run python assemble.py", self.c.built_matches(self.tmp)[0])

    def test_the_project_passes(self):
        self.assertEqual(self.c.main(), 0)
