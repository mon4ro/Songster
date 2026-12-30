"""tests/ci_checks.py: each check finds what it is for."""
import importlib.util
import os
import shutil
import subprocess
import tempfile
import unittest

from helpers import ROOT, has_git, in_git_copy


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

    @unittest.skipUnless(has_git(), "needs git")
    def test_a_home_path_in_git_is_found(self):
        subprocess.run(["git", "init", "-q", self.tmp], check=True)
        with open(os.path.join(self.tmp, "notes.md"), "w") as f:
            f.write("see /Users/aino/Songster/log.txt\n")
        subprocess.run(["git", "add", "notes.md"], cwd=self.tmp, check=True)
        [found] = self.c.no_home_paths(self.tmp)
        self.assertIn("notes.md: a home folder's path: /Users/aino", found)

    def test_an_address_that_fails_on_windows_is_found(self):
        os.mkdir(os.path.join(self.tmp, "tests"))
        with open(os.path.join(self.tmp, "tests", "test_x.py"), "w") as f:
            f.write('good = pathlib.Path(path).as_uri()\nbad = "file:' + '//" + path\n')
        [found] = self.c.no_hand_made_addresses(self.tmp)
        self.assertIn("test_x.py:2: use pathlib.Path(path).as_uri()", found)

    def test_a_non_ascii_wizard_is_found(self):
        os.makedirs(os.path.join(self.tmp, "tools"), exist_ok=True)
        with open(os.path.join(self.tmp, "tools", "setup_wizard.ps1"), "w", encoding="utf-8") as f:
            f.write('Write-Host "ok"\nWrite-Host "Käärijä"\n')
        self.assertIn("non-ASCII", self.c.ascii_wizard(self.tmp)[0])

    def test_a_forgotten_rebuild_is_found(self):
        os.makedirs(os.path.join(self.tmp, "dev"))
        os.makedirs(os.path.join(self.tmp, "tools"))
        for name in ("dev/assemble.py", "tools/VERSION", "songster.py"):
            shutil.copy2(os.path.join(ROOT, name), os.path.join(self.tmp, name))
        shutil.copytree(os.path.join(ROOT, "src"), os.path.join(self.tmp, "src"))
        self.assertEqual(self.c.built_matches(self.tmp), [])
        with open(os.path.join(self.tmp, "src", "00_start.py"), "a", encoding="utf-8") as f:
            f.write("\n# changed but not rebuilt\n")
        self.assertIn("run python dev/assemble.py", self.c.built_matches(self.tmp)[0])

    @unittest.skipUnless(in_git_copy(), "a zip or an update of Songster has no git folder")
    def test_the_project_passes(self):
        self.assertEqual(self.c.main(), 0)


class Git(unittest.TestCase):
    """A Mac without Apple's developer tools has only a stand-in git: it must not be run."""

    def test_the_tools_are_asked_about_not_git(self):
        import helpers
        from unittest import mock
        ran = []
        def run(cmd, **kw):
            ran.append(cmd[0])
            return subprocess.CompletedProcess(cmd, 2)
        with mock.patch.object(helpers.sys, "platform", "darwin"), \
                mock.patch.object(helpers.shutil, "which", lambda name: "/usr/bin/git"), \
                mock.patch.object(helpers.subprocess, "run", run):
            self.assertFalse(helpers.has_git())
        self.assertEqual(ran, ["xcode-select"])

    def test_no_git_at_all(self):
        import helpers
        from unittest import mock
        with mock.patch.object(helpers.shutil, "which", lambda name: None):
            self.assertFalse(helpers.has_git())
