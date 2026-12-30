"""The hook that tells a Claude Code session when the other computer has pushed."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from helpers import ROOT

SCRIPT = os.path.join(ROOT, ".claude", "hooks", "sync_check.py")


@unittest.skipUnless(shutil.which("git"), "needs git")
class SyncCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="songster")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        github = os.path.join(self.tmp, "github.git")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", github], check=True)
        self.mac, self.pc = os.path.join(self.tmp, "mac"), os.path.join(self.tmp, "pc")
        for where in (self.mac, self.pc):
            subprocess.run(["git", "clone", "-q", github, where], check=True,
                           capture_output=True)
            self.git(where, "config", "user.name", "T")
            self.git(where, "config", "user.email", "t@example.invalid")
        self.commit(self.mac, "README.md", "Start")
        self.git(self.pc, "pull", "-q")

    def git(self, where, *args):
        subprocess.run(["git", *args], cwd=where, check=True, capture_output=True)

    def commit(self, where, name, message):
        with open(os.path.join(where, name), "a") as f:
            f.write(message + "\n")
        self.git(where, "add", "-A")
        self.git(where, "commit", "-q", "-m", message)
        self.git(where, "push", "-q", "origin", "main")

    def hook(self, where):
        done = subprocess.run([sys.executable, SCRIPT], input="{}", capture_output=True, text=True,
                              env=dict(os.environ, CLAUDE_PROJECT_DIR=where), timeout=60)
        self.assertEqual(done.returncode, 0)
        return json.loads(done.stdout) if done.stdout.strip() else None

    def test_up_to_date_says_nothing(self):
        self.assertIsNone(self.hook(self.mac))

    def test_new_commits_on_github_are_told(self):
        self.commit(self.pc, "src.py", "Spotify plays")
        said = self.hook(self.mac)
        context = said["hookSpecificOutput"]["additionalContext"]
        self.assertEqual(said["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
        self.assertIn("1 commit(s)", context)
        self.assertIn('"Spotify plays"', context)
        self.assertIn("git pull --rebase", context)
        self.assertNotIn("CLAUDE.md", context)
        self.assertIn("pull first", said["systemMessage"])

    def test_a_new_claude_md_is_to_be_read_again(self):
        self.commit(self.pc, "CLAUDE.md", "New rule")
        self.assertIn("read CLAUDE.md again", self.hook(self.mac)["hookSpecificOutput"]["additionalContext"])

    def test_after_pulling_it_is_quiet_again(self):
        self.commit(self.pc, "src.py", "More")
        self.assertIsNotNone(self.hook(self.mac))
        self.git(self.mac, "pull", "-q", "--rebase")
        self.assertIsNone(self.hook(self.mac))

    def test_outside_git_it_never_stops_a_message(self):
        self.assertIsNone(self.hook(self.tmp))
