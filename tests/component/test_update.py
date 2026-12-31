"""update_songster.py: the newest version in, the players' own files untouched."""
import contextlib
import importlib.util
import io
import json
import os
import pathlib
import shutil
import socket
import stat
import tempfile
import unittest
import zipfile

from helpers import ROOT

OLD = {"songster.py": 'BUILD = "20261201-000000"\nold game\n', "README.md": "old readme\n",
       "VERSION": "1.0.0\n",
       "tests/run.py": "old runner\n", "tests/unit/test_gone.py": "a test the new one dropped\n",
       "src/10_part.py": "old part\n", "setup_wizard.command": "old wizard\n"}
CHANGES = ("# Changelog\n\nWhat each release brings.\n\n## 1.1.0 (2026-12-31)\n\n- Solo mode\n"
           "- A fix\n\n## 1.0.2 (2026-12-30)\n\n- Faster search\n\n## 1.0.1 (2026-12-30)\n\n"
           "- Stuck songs\n\n## 1.0.0 (2026-12-29)\n\n- First release\n")
NEW = {"songster.py": 'BUILD = "20261230-120000"\nnew game\n', "README.md": "old readme\n",
       "VERSION": "1.1.0\n", "CHANGELOG.md": CHANGES,
       "tests/run.py": "new runner\n", "src/10_part.py": "new part\n",
       "setup_wizard.command": "new wizard\n", "update_songster.command": "new launcher\n"}
MINE = {"results.json": "[my games]", "players.json": "{names}", "game_log.txt": "log",
        "phone_key.txt": "abc234", ".python_path": "/my/python", "lib/applemusic_mcp/x.py": "pkg",
        "songs_played.csv": "csv", "notes for me.txt": "keep me"}


def load():
    spec = importlib.util.spec_from_file_location("update_songster",
                                                  os.path.join(ROOT, "tools", "update_songster.py"))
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
        self.tags = self.releases("v1.1.0", "v1.0.0", "v0.9.0", "not-a-version")
        with socket.socket() as s:  # a port where no Songster runs
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.ran = []

    def put(self, name, text):
        path = os.path.join(self.folder, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def releases(self, *names):
        """GitHub's list of tags, as its API gives it."""
        path = os.path.join(self.tmp, "tags.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump([{"name": n, "commit": {"sha": "x"}} for n in names], f)
        return pathlib.Path(path).as_uri()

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
        return pathlib.Path(path).as_uri()

    def update(self, passes=True, **kw):
        def tests(folder):
            self.ran.append(folder)
            return passes, "OK: 9 tests" if passes else "FAILED: 9 tests, 1 failed"
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = self.u.update(self.folder, kw.get("tags", self.tags), kw.get("url", self.url),
                                 kw.get("port", self.port), tests,
                                 kw.get("feed", pathlib.Path(self.tmp, "no-feed.atom").as_uri()),
                                 back_to=kw.get("back_to"))
        return code, out.getvalue()

    def test_the_new_version_comes_and_the_players_files_stay(self):
        code, said = self.update()
        self.assertEqual(code, 0, said)
        for name, text in NEW.items():
            self.assertEqual(self.get(name), text, name)
        for name, text in MINE.items():
            self.assertEqual(self.get(name), text, name)
        self.assertFalse(os.path.exists(os.path.join(self.folder, "tests/unit/test_gone.py")))
        self.assertIn("(1.0.0 -> 1.1.0)", said)
        self.assertIn("Songster 1.1.0 is ready", said)
        self.assertEqual(self.ran, [self.folder])

    def test_it_tells_whats_new_since_the_version_here(self):
        code, said = self.update()
        news = said.split("What's new:")[1]
        self.assertLess(news.index("1.1.0:"), news.index("1.0.2:"))
        for line in ("- Solo mode", "- A fix", "- Faster search", "- Stuck songs"):
            self.assertIn(line, news)
        self.assertNotIn("First release", news)          # 1.0.0 was here already

    def test_an_old_copy_hears_only_the_newest(self):
        os.remove(os.path.join(self.folder, "VERSION"))
        news = self.update()[1].split("What's new:")[1]
        self.assertIn("1.0.1:", news)
        self.assertNotIn("1.0.0:", news)
        self.assertIn("Earlier changes are in tools/CHANGELOG.md", news)

    def test_nothing_new_is_told_when_the_update_is_undone(self):
        self.assertNotIn("What's new", self.update(passes=False)[1])

    def test_news_from_any_changelog(self):
        self.assertEqual(self.u.news("", (1, 0, 0), (1, 1, 0)), [])
        self.assertEqual(self.u.news(CHANGES, (1, 0, 2), (1, 1, 0)),
                         ["## 1.1.0", "- Solo mode", "- A fix"])

    def test_replaced_files_are_kept_in_a_backup(self):
        self.update()
        backup = os.path.join(self.folder, "data", "backups")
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
        self.assertIn("If you need help: double-click songster_report", said)
        self.assertIn("update_tests.txt", said)

    @unittest.skipIf(os.name == "nt", "Windows has no runnable mark on files")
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
        self.assertIn("already the newest version (1.1.0)", said)
        self.assertEqual(self.ran, [])

    def test_only_releases_come_and_the_newest_of_them(self):
        """A tag like v1.2.3 is a release; main's work in progress never comes."""
        asked = []
        real = self.u.download
        self.u.download = lambda url: asked.append(url) or real(self.url)
        self.update(tags=self.releases("v1.1.0", "v1.10.0", "v1.9.9", "test"),
                    url="https://example.invalid/{tag}.zip")
        self.assertEqual(asked, ["https://example.invalid/v1.10.0.zip"])

    def test_a_copy_from_before_version_numbers_is_older(self):
        os.remove(os.path.join(self.folder, "VERSION"))
        code, said = self.update()
        self.assertEqual(code, 0, said)
        self.assertIn("(older -> 1.1.0)", said)

    def test_a_newer_copy_than_any_release_stays(self):
        self.put("VERSION", "1.2.0\n")
        code, said = self.update()
        self.assertEqual((code, self.ran), (0, []))
        self.assertIn("already the newest version (1.2.0)", said)

    def feed(self, *names):
        """GitHub's feed of the tags, as it gives it."""
        path = os.path.join(self.tmp, "tags.atom")
        entries = "".join("<entry><id>tag:github.com,2008:Repository/1/%s</id><title>%s</title>"
                          "<content></content></entry>" % (n, n) for n in names)
        with open(path, "w", encoding="utf-8") as f:
            f.write('<?xml version="1.0" encoding="UTF-8"?><feed xmlns="http://www.w3.org/2005/Atom">'
                    "<title>Tags from Songster</title>%s</feed>" % entries)
        return pathlib.Path(path).as_uri()

    def test_when_the_api_says_no_the_feed_tells(self):
        """GitHub's API allows 60 questions an hour from one network; its feed has no limit."""
        refused = pathlib.Path(self.tmp, "refused.json").as_uri()
        code, said = self.update(tags=refused, feed=self.feed("v1.1.0", "v1.0.0", "main"))
        self.assertEqual(code, 0, said)
        self.assertIn("(1.0.0 -> 1.1.0)", said)

    def test_neither_answers(self):
        refused = pathlib.Path(self.tmp, "refused.json").as_uri()
        code, said = self.update(tags=refused)
        self.assertEqual(code, 1)
        self.assertIn("Couldn't ask GitHub", said)
        self.assertIn("If you need help: double-click songster_report", said)
        code, said = self.update(tags=refused, feed=self.feed("main"))
        self.assertIn("no Songster release yet", said)
        self.assertEqual(self.get("songster.py"), OLD["songster.py"])

    def test_no_release_or_no_answer(self):
        code, said = self.update(tags=self.releases("main", "test"))
        self.assertEqual(code, 1)
        self.assertIn("no Songster release yet", said)
        code, said = self.update(tags=pathlib.Path(self.tmp, "nothing.json").as_uri())
        self.assertEqual(code, 1)
        self.assertIn("Couldn't ask GitHub", said)
        self.assertEqual(self.get("songster.py"), OLD["songster.py"])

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
        for url in (self.zip({"something.py": "x"}), pathlib.Path(self.tmp, "none.zip").as_uri()):
            code, said = self.update(url=url)
            self.assertEqual(code, 1, said)
            self.assertEqual(self.get("songster.py"), OLD["songster.py"])
        with open(os.path.join(self.tmp, "page.zip"), "w") as f:
            f.write("<html>Not Found</html>")
        code, said = self.update(url=pathlib.Path(self.tmp, "page.zip").as_uri())
        self.assertIn("wasn't a Songster version", said)

    def test_the_real_tests_run_in_the_updated_folder(self):
        """run_tests itself: the folder's own runner, and its last line."""
        self.put("tests/run.py", "print('OK: 3 tests (unit 3), 0 failed')\n")
        self.assertEqual(self.u.run_tests(self.folder), (True, "OK: 3 tests (unit 3), 0 failed"))
        self.put("tests/run.py", "import sys\nprint('FAILED: 1 failed')\nsys.exit(1)\n")
        self.assertEqual(self.u.run_tests(self.folder), (False, "FAILED: 1 failed"))


if __name__ == "__main__":
    unittest.main()


class CleanUp(Update):
    """Files that the previous release listed and the new one no longer has go, with a backup,
    unless the player changed them."""

    def listed(self, **files):
        self.put("songster_files.json", json.dumps({"files": {
            name: self.u.fingerprint(text.encode()) for name, text in files.items()}}))

    def test_unchanged_leftovers_go_and_are_backed_up(self):
        self.put("old_tool.py", "old tool\n")
        self.put("docs/old.md", "old doc\n")
        self.listed(**{"old_tool.py": "old tool\n", "docs/old.md": "old doc\n",
                       "README.md": "old readme\n"})
        code, said = self.update()
        self.assertEqual(code, 0, said)
        for name in ("old_tool.py", "docs/old.md"):
            self.assertFalse(os.path.exists(os.path.join(self.folder, name)), name)
        backups = os.path.join(self.folder, "data", "backups")
        kept = [os.path.relpath(os.path.join(r, n), backups) for r, _, ns in os.walk(backups) for n in ns]
        self.assertTrue(any(k.endswith("old_tool.py") for k in kept), kept)
        self.assertEqual(self.get("README.md"), "old readme\n")   # still in the new one

    def test_what_the_player_changed_or_owns_stays(self):
        self.put("old_tool.py", "my own edits\n")
        self.listed(**{"old_tool.py": "old tool\n", "results.json": "[my games]",
                       "lib/applemusic_mcp/x.py": "pkg", "../outside.txt": "x",
                       "songster.py": OLD["songster.py"]})
        self.assertEqual(self.update()[0], 0)
        self.assertEqual(self.get("old_tool.py"), "my own edits\n")
        self.assertEqual(self.get("results.json"), "[my games]")
        self.assertEqual(self.get("lib/applemusic_mcp/x.py"), "pkg")

    def test_a_failed_update_puts_them_back(self):
        self.put("old_tool.py", "old tool\n")
        self.listed(**{"old_tool.py": "old tool\n"})
        self.assertEqual(self.update(passes=False)[0], 1)
        self.assertEqual(self.get("old_tool.py"), "old tool\n")

    def test_without_a_list_nothing_more_goes(self):
        self.put("old_tool.py", "old tool\n")
        self.assertEqual(self.update()[0], 0)
        self.assertEqual(self.get("old_tool.py"), "old tool\n")
        self.put("songster_files.json", "{broken")
        self.assertEqual(self.u.no_longer_listed(self.folder, {}), [])

    def test_line_endings_dont_matter(self):
        self.assertEqual(self.u.fingerprint(b"a\r\nb\r\n"), self.u.fingerprint(b"a\nb\n"))


class GoingBack(Update):
    """Back to an earlier release, chosen on the start page: at most 5, none before 3.1.0."""

    def setUp(self):
        super().setUp()
        self.put("tools/VERSION", "3.4.0\n")
        self.tags = self.releases("v3.4.0", "v3.3.0", "v3.2.0", "v3.1.1", "v3.1.0", "v3.0.0",
                                  "v2.12.0")
        self.url = self.zip(dict(NEW, **{"tools/VERSION": "3.2.0\n"}))

    def test_which_releases_are_offered(self):
        found = self.u.earlier_releases(self.tags, "file:///nowhere", (3, 4, 0))
        self.assertEqual(found, [(3, 3, 0), (3, 2, 0), (3, 1, 1), (3, 1, 0)])
        many = self.releases(*["v3.%d.0" % n for n in range(12)])
        self.assertEqual(len(self.u.earlier_releases(many, "file:///nowhere", (3, 11, 0))), 5)

    def test_going_back_installs_the_chosen_one(self):
        os.makedirs(os.path.join(self.folder, "data"), exist_ok=True)
        self.put("data/update_wanted.json", json.dumps({"version": "3.2.0"}))
        code, said = self.update()
        self.assertEqual(code, 0, said)
        self.assertIn("Going back to Songster 3.2.0", said)
        self.assertEqual(self.get("tools/VERSION"), "3.2.0\n")
        self.assertFalse(os.path.exists(os.path.join(self.folder, "data", "update_wanted.json")))
        result = json.loads(self.get("data/update_result.json"))
        self.assertEqual((result["ok"], result["before"], result["after"]), (True, "3.4.0", "3.2.0"))
        for name, text in MINE.items():                              # the games stay
            self.assertEqual(self.get(name), text, name)

    def test_not_further_back_than_3_1_0(self):
        code, said = self.update(back_to=(3, 0, 0))
        self.assertEqual(code, 1)
        self.assertIn("can't be chosen", said)
        self.assertEqual(self.get("tools/VERSION"), "3.4.0\n")

    def test_without_a_choice_it_updates_as_usual(self):
        code, said = self.update()
        self.assertIn("already the newest", said)


for _name in [n for n in dir(Update) if n.startswith("test_") and n not in GoingBack.__dict__]:
    setattr(GoingBack, _name, None)  # its own tests only: the setup above is for going back
