"""The setup wizard from start to end, on a copy of Songster and the stand-in Mac."""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

from helpers import ROOT, in_git_copy

FAKE_MAC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fake_mac")


@unittest.skipUnless(sys.platform == "darwin", "the wizard is for a Mac")
class Wizard(unittest.TestCase):
    def setUp(self):
        if not in_git_copy():
            self.skipTest("needs the project's git folder")
        self.folder = os.path.join(tempfile.mkdtemp(prefix="songster"), "Songster")
        self.addCleanup(shutil.rmtree, os.path.dirname(self.folder), True)
        # The files of a zip or an update: those in git, as they are now.
        try:
            names = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT,
                                   capture_output=True, text=True, check=True).stdout.split("\n")
        except (OSError, subprocess.CalledProcessError):
            self.skipTest("needs the project's git folder")
        for name in filter(None, names):
            target = os.path.join(self.folder, name)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copy2(os.path.join(ROOT, name), target)
        shutil.copytree(os.path.join(FAKE_MAC, "lib"), os.path.join(self.folder, "lib"))

    def wizard(self):
        env = dict(os.environ, PATH=FAKE_MAC + os.pathsep + os.path.dirname(sys.executable)
                   + os.pathsep + os.environ["PATH"], SIM_CODE=FAKE_MAC,
                   SIM_FILE=os.path.join(self.folder, "sim.json"), PYTHONDONTWRITEBYTECODE="1",
                   APPLEMUSIC_LEVEL="music", APPLEMUSIC_ALLOW_UI="1")  # as the game sets them
        return subprocess.run(["bash", os.path.join(self.folder, "setup_wizard.command"), "--check"],
                              env=env, capture_output=True, text=True, timeout=300,
                              stdin=subprocess.DEVNULL)

    def test_every_step_passes(self):
        done = self.wizard()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        for step in ("1/7", "2/7", "3/7", "4/7", "5/7", "6/7", "7/7"):
            self.assertIn(step, done.stdout)
        self.assertRegex(done.stdout, r"✓ OK: \d+ tests .* 0 failed")
        self.assertIn("Songster is set up", done.stdout)
        self.assertNotIn("✗", done.stdout)

    def test_a_failing_test_stops_the_setup_and_says_what_to_send(self):
        with open(os.path.join(self.folder, "tests", "unit", "test_broken.py"), "w") as f:
            f.write("import unittest\n\nclass B(unittest.TestCase):\n"
                    "    def test_x(self):\n        self.fail('broken on this Mac')\n")
        done = self.wizard()
        self.assertEqual(done.returncode, 1)
        self.assertIn("Send data/setup_tests.txt", done.stdout)
        with open(os.path.join(self.folder, "data", "setup_tests.txt"), encoding="utf-8") as f:
            self.assertIn("broken on this Mac", f.read())
        self.assertNotIn("5/7", done.stdout)


class Updating(unittest.TestCase):
    """A real older Songster, with a player's files, updated to the version that is here."""

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                              check=True).stdout.strip()

    def test_from_an_older_version_to_this_one(self):
        import zipfile
        if not in_git_copy():
            self.skipTest("needs the project's git folder")
        try:
            added = self.git("log", "--diff-filter=A", "--format=%H", "--", "update_songster.py")
        except (OSError, subprocess.CalledProcessError):
            self.skipTest("needs the project's git folder")
        tmp = tempfile.mkdtemp(prefix="songster")
        self.addCleanup(shutil.rmtree, tmp, True)
        new_zip, old_zip = os.path.join(tmp, "new.zip"), os.path.join(tmp, "old.zip")
        # The version here: every file of the project, also those not committed yet.
        with zipfile.ZipFile(new_zip, "w") as z:
            for name in self.git("ls-files", "-co", "--exclude-standard").splitlines():
                if os.path.isfile(os.path.join(ROOT, name)):
                    info = zipfile.ZipInfo("songster-main/" + name)
                    info.external_attr = (os.stat(os.path.join(ROOT, name)).st_mode & 0o777) << 16
                    with open(os.path.join(ROOT, name), "rb") as f:
                        z.writestr(info, f.read())
        self.git("archive", "--format=zip", "--prefix=Songster/", "-o", old_zip,
                 added.split()[-1] + "~1")  # the last version without an update script
        with zipfile.ZipFile(old_zip) as z:
            z.extractall(tmp)
        folder = os.path.join(tmp, "Songster")
        mine = {"results.json": "[my games]", "players.json": "{}", ".python_path": sys.executable}
        for name, text in mine.items():
            with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
                f.write(text)
        shutil.copy2(os.path.join(ROOT, "tools", "update_songster.py"), folder)  # got once, by hand
        tags = os.path.join(tmp, "tags.json")
        with open(tags, "w", encoding="utf-8") as f:
            f.write('[{"name": "v%s"}]' % open(os.path.join(ROOT, "tools", "VERSION")).read().strip())
        env = dict(os.environ, SONGSTER_UPDATE_TAGS=pathlib.Path(tags).as_uri(),
                   SONGSTER_UPDATE_ZIP=pathlib.Path(new_zip).as_uri(), SONGSTER_PORT="1",
                   SONGSTER_UPDATE_FEED=pathlib.Path(tmp, "no-feed.atom").as_uri())
        done = subprocess.run([sys.executable, os.path.join(folder, "update_songster.py")],
                              cwd=folder, env=env, capture_output=True, text=True, timeout=300)
        if done.returncode:
            with open(os.path.join(folder, "data", "update_tests.txt"), errors="replace") as f:
                failed = [l for l in f.read().splitlines()
                          if l.startswith(("FAILED", "AssertionError", "  File", "FileNotFound"))]
            self.fail(done.stdout + done.stderr + "\n".join(failed[:40]))
        self.assertIn("is ready", done.stdout)
        self.assertIn("(older -> ", done.stdout)                       # it had no VERSION
        with zipfile.ZipFile(new_zip) as z:
            for info in z.infolist():
                name = info.filename.split("/", 1)[1]
                if name and not info.is_dir():
                    with open(os.path.join(folder, name), "rb") as f:
                        self.assertEqual(f.read(), z.read(info), name)
        for name, text in mine.items():
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                self.assertEqual(f.read(), text, name)


@unittest.skipUnless(sys.platform == "darwin", "the stand-in Mac")
class UpdateFromThePage(Wizard):
    """The real starter and Songster: "Update now" on the page, and the new version comes up."""

    def test_update_now_and_the_new_version_comes_back(self):
        import http.client, json, signal, socket, time, zipfile
        tmp = os.path.dirname(self.folder)
        new_zip = os.path.join(tmp, "new.zip")
        with open(os.path.join(self.folder, "tools", "VERSION")) as f:
            now = f.read().strip()
        with zipfile.ZipFile(new_zip, "w") as z:  # the version here; the copy says it's older
            for root, _, names in os.walk(self.folder):
                for n in names:
                    path = os.path.join(root, n)
                    rel = os.path.relpath(path, self.folder).replace(os.sep, "/")
                    if rel.startswith("lib/"):
                        continue
                    info = zipfile.ZipInfo("songster-main/" + rel)
                    info.external_attr = (os.stat(path).st_mode & 0o777) << 16
                    with open(path, "rb") as f:
                        z.writestr(info, f.read())
        with open(os.path.join(self.folder, "tools", "VERSION"), "w") as f:
            f.write("1.0.0\n")
        with open(os.path.join(tmp, "tags.json"), "w") as f:
            f.write('[{"name": "v%s"}]' % now)
        os.makedirs(os.path.join(tmp, "v" + now, "tools"))
        shutil.copy2(os.path.join(self.folder, "tools", "CHANGELOG.md"), os.path.join(tmp, "v" + now, "tools"))
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        env = dict(os.environ, PATH=FAKE_MAC + os.pathsep + os.path.dirname(sys.executable)
                   + os.pathsep + os.environ["PATH"], SIM_CODE=FAKE_MAC,
                   SIM_FILE=os.path.join(self.folder, "sim.json"), PYTHONDONTWRITEBYTECODE="1",
                   SONGSTER_PORT=str(port), APPLEMUSIC_LEVEL="music", APPLEMUSIC_ALLOW_UI="1",
                   SONGSTER_UPDATE_TAGS=pathlib.Path(tmp, "tags.json").as_uri(),
                   SONGSTER_UPDATE_FEED=pathlib.Path(tmp, "no-feed.atom").as_uri(),
                   SONGSTER_UPDATE_ZIP=pathlib.Path(new_zip).as_uri(),
                   SONGSTER_UPDATE_NOTES=pathlib.Path(tmp).as_uri() + "/{tag}/tools/CHANGELOG.md")
        starter = subprocess.Popen([sys.executable, os.path.join(self.folder, "tools", "start_songster.py"),
                                    "--no-browser"], cwd=self.folder, env=env,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, text=True, start_new_session=True)
        self.addCleanup(lambda: starter.poll() is None and os.killpg(starter.pid, signal.SIGKILL))

        def ask(path, body=None):
            link = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            head = {"Host": "localhost:%d" % port}
            data = None if body is None else json.dumps(body).encode()
            if data is not None:
                head["Content-Type"] = "application/json"
            link.request("GET" if data is None else "POST", path, data, head)
            answer = link.getresponse()
            return answer.status, json.loads(answer.read().decode() or "{}")

        def until(test, seconds):
            end = time.time() + seconds
            while time.time() < end:
                try:
                    found = test()
                    if found:
                        return found
                except OSError:
                    pass
                time.sleep(0.2)
            starter.send_signal(signal.SIGKILL)
            self.fail("waited too long:\n" + starter.communicate()[0][-3000:])

        update = until(lambda: ask("/api/state")[1]["setup"]["help"]["update"]["newest"] and
                       ask("/api/state")[1]["setup"]["help"]["update"], 30)
        self.assertEqual(update["newest"], now)
        code, answer = ask("/api/update_now", {})
        self.assertEqual(code, 200, answer)
        result = until(lambda: ask("/api/state")[1]["setup"]["help"]["update"]["result"], 240)
        if not result["ok"]:
            os.killpg(starter.pid, signal.SIGINT)
            with open(os.path.join(self.folder, "data", "update_tests.txt"), errors="replace") as f:
                tests = [l for l in f.read().splitlines() if l.startswith(("FAILED", "AssertionError", "  File"))]
            self.fail("%s\n%s\n%s" % (result, starter.communicate(timeout=30)[0][-2000:],
                                         "\n".join(tests[:30])))
        with open(os.path.join(self.folder, "tools", "VERSION")) as f:
            self.assertEqual(f.read(), now + "\n")
        os.killpg(starter.pid, signal.SIGINT)
        out = starter.communicate(timeout=30)[0]
        self.assertEqual(starter.returncode, 0, out[-3000:])
        self.assertIn("Updating Songster", out)
        self.assertIn("is ready", out)

    test_every_step_passes = test_a_failing_test_stops_the_setup_and_says_what_to_send = None


class From2_12(unittest.TestCase):
    """A player's 2.12.0, with games, updated to the folders of 3.0.0."""

    def test_old_tools_go_and_the_games_move_to_data(self):
        import zipfile
        if not in_git_copy():
            self.skipTest("needs the project's git folder")
        git = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True,
                                        check=True).stdout
        try:
            git("rev-parse", "v2.12.0")
        except subprocess.CalledProcessError:
            self.skipTest("needs the tag v2.12.0")
        tmp = tempfile.mkdtemp(prefix="songster")
        self.addCleanup(shutil.rmtree, tmp, True)
        old_zip, new_zip = os.path.join(tmp, "old.zip"), os.path.join(tmp, "new.zip")
        git("archive", "--format=zip", "--prefix=Songster/", "-o", old_zip, "v2.12.0")
        with zipfile.ZipFile(old_zip) as z:
            z.extractall(tmp)
        folder = os.path.join(tmp, "Songster")
        for name in ("songster.py", "setup_wizard.command", "update_songster.py"):
            os.chmod(os.path.join(folder, name), 0o755)
        games = '[{"time": 1, "players": [{"name": "Liisa"}], "winner": "Liisa", "goal": 5}]'
        for name, text in (("results.json", games), ("game_log.txt", "a log\n"),
                           (".python_path", sys.executable)):
            with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
                f.write(text)
        with zipfile.ZipFile(new_zip, "w") as z:
            for name in git("ls-files", "-co", "--exclude-standard").splitlines():
                path = os.path.join(ROOT, name)
                if os.path.isfile(path):
                    info = zipfile.ZipInfo("songster-main/" + name)
                    info.external_attr = (os.stat(path).st_mode & 0o777) << 16
                    with open(path, "rb") as f:
                        z.writestr(info, f.read())
        tags = os.path.join(tmp, "tags.json")
        with open(tags, "w") as f:
            f.write('[{"name": "v99.0.0"}]')  # newer than 2.12.0, whatever this one is called
        env = dict(os.environ, SONGSTER_UPDATE_TAGS=pathlib.Path(tags).as_uri(),
                   SONGSTER_UPDATE_ZIP=pathlib.Path(new_zip).as_uri(), SONGSTER_PORT="1",
                   SONGSTER_UPDATE_FEED=pathlib.Path(tmp, "no-feed.atom").as_uri())
        done = subprocess.run([sys.executable, os.path.join(folder, "update_songster.py")],
                              cwd=folder, env=env, capture_output=True, text=True, timeout=300)
        if done.returncode:
            with open(os.path.join(folder, "update_tests.txt"), errors="replace") as f:
                failed = [l for l in f.read().splitlines()
                          if l.startswith(("FAILED", "AssertionError", "  File", "FileNotFound"))]
            self.fail(done.stdout + done.stderr + "\n".join(failed[:40]))
        for gone in ("assemble.py", "release.py", "build_facts.py", "spotify_probe.py",
                     "update_songster.py", "songs.json", "VERSION", "mac_check.py"):
            self.assertFalse(os.path.exists(os.path.join(folder, gone)), gone)
        for moved in ("dev/assemble.py", "tools/update_songster.py", "songs/songs.json",
                      "tools/VERSION"):
            self.assertTrue(os.path.exists(os.path.join(folder, moved)), moved)
        self.assertTrue(os.path.exists(os.path.join(folder, "songs", "build_songs.py")))
        # Songster's first start moves the games into data/.
        started = subprocess.run([sys.executable, os.path.join(folder, "songster.py"), "--compat"],
                                 cwd=folder, env=env, capture_output=True, text=True, timeout=60)
        self.assertNotIn("Traceback", started.stderr)
        with open(os.path.join(folder, "data", "results.json"), encoding="utf-8") as f:
            self.assertEqual(f.read(), games)
        self.assertFalse(os.path.exists(os.path.join(folder, "results.json")))
        self.assertTrue(os.path.exists(os.path.join(folder, ".python_path")))
        # The page shows how the update went; the start after that tidies the old backups.
        os.remove(os.path.join(folder, "data", "update_result.json"))
        subprocess.run([sys.executable, os.path.join(folder, "songster.py"), "--compat"],
                       cwd=folder, env=env, capture_output=True, text=True, timeout=60)
        self.assertTrue(os.listdir(os.path.join(folder, "data", "backups")))
        # Only what a player starts is left in the main folder.
        left = sorted(n for n in os.listdir(folder) if not n.startswith("."))
        self.assertEqual(left, ["README.md", "Songster.bat", "Songster.command", "data", "dev",
                                "setup_wizard.command", "songs", "songster.py", "src", "tests",
                                "tools"])


@unittest.skipUnless(sys.platform == "darwin", "the wizard is for a Mac")
class WizardOnItsOwn(Wizard):
    """setup_wizard.command alone, outside Songster: it downloads the newest release first."""

    def test_it_downloads_songster_then_sets_it_up(self):
        import zipfile
        tmp = os.path.dirname(self.folder)
        new_zip = os.path.join(tmp, "v99.0.0.zip")
        with zipfile.ZipFile(new_zip, "w") as z:  # GitHub's zip of a tag: one top folder
            for root, _, names in os.walk(self.folder):
                for n in names:
                    path = os.path.join(root, n)
                    rel = os.path.relpath(path, self.folder).replace(os.sep, "/")
                    if not rel.startswith("lib/"):
                        info = zipfile.ZipInfo("Songster-99.0.0/" + rel)
                        info.external_attr = (os.stat(path).st_mode & 0o777) << 16
                        with open(path, "rb") as f:
                            z.writestr(info, f.read())
        with open(os.path.join(tmp, "tags.json"), "w") as f:
            f.write('[{"name": "v9.0.0"}, {"name": "v99.0.0"}, {"name": "v10.2.0"}]')
        alone = os.path.join(tmp, "Downloads")
        os.makedirs(alone)
        shutil.copy2(os.path.join(self.folder, "setup_wizard.command"), alone)
        target = os.path.join(tmp, "Games", "Songster")
        env = dict(os.environ, PATH=FAKE_MAC + os.pathsep + os.path.dirname(sys.executable)
                   + os.pathsep + os.environ["PATH"], SIM_CODE=FAKE_MAC,
                   SIM_FILE=os.path.join(tmp, "sim.json"), PYTHONDONTWRITEBYTECODE="1",
                   APPLEMUSIC_LEVEL="music", APPLEMUSIC_ALLOW_UI="1",
                   SONGSTER_UPDATE_TAGS=pathlib.Path(tmp, "tags.json").as_uri(),
                   SONGSTER_UPDATE_FEED=pathlib.Path(tmp, "no-feed.atom").as_uri(),
                   SONGSTER_UPDATE_ZIP=pathlib.Path(tmp).as_uri() + "/{tag}.zip")
        done = subprocess.run(["bash", os.path.join(alone, "setup_wizard.command"), "--into",
                               target, "--check"], env=env, capture_output=True, text=True,
                              timeout=300, stdin=subprocess.DEVNULL)
        self.assertIn("Downloading Songster 99.0.0", done.stdout, done.stdout + done.stderr)
        self.assertTrue(os.path.exists(os.path.join(target, "songster.py")), done.stdout + done.stderr)
        self.assertTrue(os.access(os.path.join(target, "Songster.command"), os.X_OK), done.stdout)
        self.assertIn("1/7  This Mac", done.stdout)           # and the setup went on there
        # Run again: it finds the Songster it got, and doesn't download again.
        again = subprocess.run(["bash", os.path.join(alone, "setup_wizard.command"), "--into",
                                target, "--check"], env=env, capture_output=True, text=True,
                               timeout=300, stdin=subprocess.DEVNULL)
        self.assertIn("Songster is already in", again.stdout)
        self.assertNotIn("Downloading", again.stdout)

    def test_it_goes_into_the_folder_you_are_in(self):
        tmp = os.path.dirname(self.folder)
        here = os.path.join(tmp, "Here")
        os.makedirs(here)
        with open(os.path.join(tmp, "tags.json"), "w") as f:
            f.write("[]")
        env = dict(os.environ, SONGSTER_UPDATE_TAGS=pathlib.Path(tmp, "tags.json").as_uri(),
                   SONGSTER_UPDATE_FEED=pathlib.Path(tmp, "no-feed.atom").as_uri())
        # The home folder (tmp) has a Songster already, as a developer's Mac does.
        self.assertTrue(os.path.exists(os.path.join(tmp, "Songster", "songster.py")))
        alone = os.path.join(tmp, "Downloads")
        os.makedirs(alone)
        shutil.copy2(os.path.join(self.folder, "setup_wizard.command"), alone)
        done = subprocess.run(["bash", os.path.join(alone, "setup_wizard.command")], cwd=here,
                              env=dict(env, HOME=tmp), capture_output=True, text=True, timeout=60,
                              stdin=subprocess.DEVNULL)
        self.assertIn("Songster isn't in this folder", done.stdout)
        self.assertIn("ask GitHub", done.stdout)              # no releases in this stand-in
        # It looked at Here/Songster, not at the home folder's Songster.
        self.assertNotIn("already in", done.stdout)

    def test_a_folder_that_isnt_songster_is_left_alone(self):
        alone = os.path.join(os.path.dirname(self.folder), "Downloads")
        os.makedirs(alone)
        shutil.copy2(os.path.join(self.folder, "setup_wizard.command"), alone)
        target = os.path.join(os.path.dirname(self.folder), "Mine")
        os.makedirs(target)
        with open(os.path.join(target, "notes.txt"), "w") as f:
            f.write("mine")
        done = subprocess.run(["bash", os.path.join(alone, "setup_wizard.command"), "--into", target],
                              capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(done.returncode, 1)
        self.assertIn("isn't Songster", done.stdout)
        self.assertEqual(os.listdir(target), ["notes.txt"])

    test_every_step_passes = test_a_failing_test_stops_the_setup_and_says_what_to_send = None
