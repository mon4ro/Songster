"""release.py: a version number, a changelog line, a tag, and only when the tests pass."""
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from helpers import ROOT, has_git

PASS = "print('OK: 2 tests (unit 2), 0 failed')\n"
FAIL = "import sys\nprint('FAILED: 2 tests (unit 2), 1 failed')\nsys.exit(1)\n"
BUILD = ("import os\nopen(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'songster.py'),"
         " 'w').write('RELEASE = ' + repr(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath("
         "__file__))), 'tools', 'VERSION')).read().strip()) + '\\n')\n")


@unittest.skipUnless(has_git(), "needs git")
class Release(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.mkdtemp(prefix="songster")
        self.addCleanup(shutil.rmtree, tmp, True)
        self.github = os.path.join(tmp, "github.git")
        self.repo = os.path.join(tmp, "Songster")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", self.github], check=True)
        os.makedirs(os.path.join(self.repo, "tests"))
        os.makedirs(os.path.join(self.repo, "dev"))
        os.makedirs(os.path.join(self.repo, "tools"))
        files = {"tools/VERSION": "1.0.0\n", "tools/CHANGELOG.md": "# Changelog\n\nWhat changed.\n",
                 "dev/assemble.py": BUILD, "tests/run.py": PASS, "songster.py": "RELEASE = '1.0.0'\n"}
        for name, text in files.items():
            self.put(name, text)
        shutil.copy2(os.path.join(ROOT, "dev", "release.py"), os.path.join(self.repo, "dev"))
        shutil.copy2(os.path.join(ROOT, "tools", "update_songster.py"), os.path.join(self.repo, "tools"))
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Tester")
        self.git("config", "user.email", "tester@example.invalid")
        self.git("remote", "add", "origin", self.github)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Start")
        self.git("push", "-q", "origin", "main")

    def put(self, name, text):
        with open(os.path.join(self.repo, name), "w", encoding="utf-8") as f:
            f.write(text)

    def read(self, name):
        with open(os.path.join(self.repo, name), encoding="utf-8") as f:
            return f.read()

    def git(self, *args, where=None):
        return subprocess.run(["git", *args], cwd=where or self.repo, capture_output=True,
                              text=True, check=True).stdout.strip()

    def release(self, *args, **stdin):
        """Never with this terminal as its input: it would ask there, and wait for an answer."""
        return subprocess.run([sys.executable, os.path.join(self.repo, "dev", "release.py"), *args],
                              cwd=self.repo, capture_output=True, text=True, timeout=120,
                              **(stdin or {"input": ""}))

    def change(self, message):
        self.put("README.md", message)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def on_github(self):
        return self.git("tag", "--list", where=self.github).split()

    def test_nobody_to_answer(self):
        """Windows takes the empty device for a terminal, so there the question is asked."""
        done = self.release("first", stdin=subprocess.DEVNULL)
        self.assertNotIn("Traceback", done.stderr)
        if done.returncode:
            self.assertIn("No release: nobody answered", done.stderr)
            self.assertEqual(self.on_github(), [])

    def test_the_first_release_then_a_new_feature(self):
        done = self.release("first")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.on_github(), ["v1.0.0"])
        self.change("Punk as a genre")
        self.change("Solo mode")
        done = self.release("minor")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("Songster 1.1.0 is released", done.stdout)
        self.assertIn("Songster 1.1.0 will have these 2 commit(s) since v1.0.0:", done.stdout)
        self.assertLess(done.stdout.index("Solo mode"), done.stdout.index("Punk as a genre"))
        self.assertEqual(self.read("tools/VERSION"), "1.1.0\n")
        self.assertEqual(self.read("songster.py"), "RELEASE = '1.1.0'\n")   # rebuilt
        log = self.read("tools/CHANGELOG.md")
        self.assertTrue(log.startswith("# Changelog\n\nWhat changed.\n\n## 1.1.0 ("), log)
        self.assertLess(log.index("- Punk as a genre"), log.index("- Solo mode"))
        self.assertLess(log.index("## 1.1.0"), log.index("## 1.0.0"))
        self.assertEqual(sorted(self.on_github()), ["v1.0.0", "v1.1.0"])
        self.assertEqual(self.git("log", "-1", "--format=%s", "main", where=self.github),
                         "Release 1.1.0")

    def test_a_release_lists_its_files(self):
        import json
        done = self.release("first")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        listed = json.loads(self.read("tools/songster_files.json"))["files"]
        self.assertEqual(sorted(listed), sorted(n for n in self.git("ls-files").splitlines()
                                                if n != "tools/songster_files.json"))
        with open(os.path.join(self.repo, "tools", "VERSION"), "rb") as f:
            self.assertEqual(listed["tools/VERSION"], hashlib.sha256(f.read()).hexdigest())
        self.assertIn("tools/songster_files.json", self.git("ls-files", where=None).splitlines())

    def test_every_release_is_added_with_its_time_and_the_old_ones_stay(self):
        old = "## 0.9.0 (2026-12-28)\n\n- Käärijä plays\n\n## 0.1.0 (2026-12-27)\n\n- The start\n"
        self.put("tools/CHANGELOG.md", "# Changelog\n\nWhat changed.\n\n" + old)
        self.git("commit", "-qam", "Earlier versions")
        self.release("first")
        first = self.read("tools/CHANGELOG.md")
        self.change("Iskelmä and lastenlaulut")
        self.release("minor")
        log = self.read("tools/CHANGELOG.md")
        self.assertRegex(log, r"\n## 1\.1\.0 \(\d{4}-\d\d-\d\d \d\d:\d\d\)\n\n"
                              r"- Iskelmä and lastenlaulut\n\n## 1\.0\.0 \(")
        self.assertTrue(log.endswith(first[first.index("## 1.0.0"):]), log)
        self.assertTrue(log.endswith(old), log)

    def test_patch_major_and_notes(self):
        self.release("first")
        self.change("A fix")
        self.release("patch", "--note", "Music 1.7 plays again", "--note", "Fewer stuck songs")
        self.assertEqual(self.read("tools/VERSION"), "1.0.1\n")
        self.assertIn("- Music 1.7 plays again\n- Fewer stuck songs\n", self.read("tools/CHANGELOG.md"))
        self.assertNotIn("- A fix", self.read("tools/CHANGELOG.md"))
        self.change("Saved games change")
        self.release("major")
        self.assertEqual(self.read("tools/VERSION"), "2.0.0\n")

    def test_failing_tests_release_nothing(self):
        self.release("first")
        self.put("tests/run.py", FAIL)
        self.git("commit", "-qam", "A broken test")
        done = self.release("minor")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("No release: the tests failed", done.stdout + done.stderr)
        self.assertEqual(self.read("tools/VERSION"), "1.0.0\n")
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(self.on_github(), ["v1.0.0"])

    def test_it_refuses_what_could_go_wrong(self):
        self.assertIn("python dev/release.py first", self.release("patch").stderr)
        self.release("first")
        self.assertIn("release already", self.release("first").stderr)
        self.assertIn("python dev/release.py patch", self.release("sideways").stderr)
        self.put("README.md", "not committed")
        self.assertIn("Commit or stash", self.release("patch").stderr)
        os.remove(os.path.join(self.repo, "README.md"))
        other = os.path.join(os.path.dirname(self.repo), "other")   # the other computer
        subprocess.run(["git", "clone", "-q", self.github, other], check=True)
        for k, v in (("user.name", "Other"), ("user.email", "other@example.invalid")):
            self.git("config", k, v, where=other)
        with open(os.path.join(other, "NEW.md"), "w") as f:
            f.write("from the PC")
        self.git("add", "-A", where=other)
        self.git("commit", "-q", "-m", "From the PC", where=other)
        self.git("push", "-q", "origin", "main", where=other)
        done = self.release("patch")
        self.assertIn("git pull --rebase first", done.stderr)
        self.assertEqual(self.read("tools/VERSION"), "1.0.0\n")
