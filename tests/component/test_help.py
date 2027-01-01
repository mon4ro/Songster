"""The start page's "Help and updates": a report from a button, made while the game goes on."""
import os
import threading
import time
import types

from helpers import ServerCase

STAND_IN = '''
import os, time, zipfile
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # this is in tools/
def make_report(folder, said="", tests=True):
    """Waits for the test to say go, like a report that takes its time."""
    while not os.path.exists(os.path.join(HERE, "go")):
        time.sleep(0.02)
    if os.path.exists(os.path.join(HERE, "fail")):
        raise OSError("disk full")
    with open(os.path.join(folder, "said.txt"), "w") as f:
        f.write(said)
    base = os.path.join(folder, "reports")
    os.makedirs(base, exist_ok=True)
    packed = os.path.join(base, "Songster report 2026-12-31 10.00.zip")
    zipfile.ZipFile(packed, "w").close()
    return base, packed
'''


class Report(ServerCase):
    def setUp(self):
        super().setUp()
        os.makedirs(os.path.dirname(self.path("songster_report.py")), exist_ok=True)
        with open(self.path("songster_report.py"), "w") as f:
            f.write(STAND_IN)
        self.opened = []
        self.g.OPEN["it"] = lambda target, reveal=False: self.opened.append((target, reveal))

    def report(self):
        return self.ask("/api/state")[1]["setup"]["help"]["report"]

    def until(self, test, seconds=5):
        end = time.time() + seconds
        while time.time() < end:
            if test():
                return
            time.sleep(0.02)
        self.fail("waited too long")

    def test_made_in_the_background_while_the_game_answers(self):
        began = time.time()
        self.assertEqual(self.ask("/api/make_report", {"said": "It hangs"})[0], 200)
        self.assertLess(time.time() - began, 2)
        self.assertTrue(self.report()["busy"])
        self.assertEqual(self.ask("/api/new", self.settings("Aino", "Mikko"))[0], 200)  # meanwhile
        self.assertEqual(self.ask("/api/make_report", {})[0], 400)                     # one at a time
        open(self.path("go"), "w").close()
        self.until(lambda: not self.report()["busy"])
        self.assertEqual(self.report(), {"busy": False, "error": "",
                                         "zip": "Songster report 2026-12-31 10.00.zip"})
        self.assertEqual(self.read("said.txt"), "It hangs")

    def test_show_the_file_and_write_an_email(self):
        self.assertEqual(self.ask("/api/show_report", {})[0], 400)          # nothing made yet
        open(self.path("go"), "w").close()
        self.ask("/api/make_report", {"said": ""})
        self.until(lambda: self.report()["zip"])
        self.ask("/api/show_report", {})
        self.assertEqual(len(self.opened), 1)
        self.assertTrue(self.opened[0][1] and self.opened[0][0].endswith(".zip"))
        self.ask("/api/email_report", {})
        self.until(lambda: len(self.opened) == 3)                           # in a thread of its own
        mail, shown = self.opened[1:]
        self.assertTrue(mail[0].startswith("mailto:?subject=Songster%20report%202026-12-31"))
        self.assertIn("drag%20it%20into%20this%20message", mail[0])
        self.assertEqual(self.g.REPORT_TO, "")                               # no address yet
        self.assertTrue(shown[1])

    def test_a_failed_report_is_told(self):
        open(self.path("go"), "w").close()
        open(self.path("fail"), "w").close()
        self.ask("/api/make_report", {})
        self.until(lambda: not self.report()["busy"])
        self.assertEqual(self.report()["error"], "The report couldn't be made: disk full")

    def test_the_page_never_gets_whole_paths(self):
        open(self.path("go"), "w").close()
        self.ask("/api/make_report", {})
        self.until(lambda: self.report()["zip"])
        self.assertNotIn(os.sep, self.report()["zip"])

    def test_only_on_the_computer(self):
        for action in ("make_report", "show_report", "email_report"):
            self.assertEqual(self.phone("/api/" + action, {})[0], 403, action)

    def test_without_the_report_script(self):
        os.remove(self.path("songster_report.py"))
        code, answer = self.ask("/api/make_report", {})
        self.assertEqual(code, 400)
        self.assertIn("songster_report.py is missing", answer["error"])


class Updates(ServerCase):
    """The update check asks GitHub (here: files) for the newest release, in a thread."""

    CHANGELOG = ("# Changelog\n\n## 2.13.0 (2026-12-31)\n\n- Snow on the start page\n\n"
                 "## 2.12.1 (2026-12-31)\n\n- A fix\n\n## 2.12.0 (2026-12-30)\n\n- Already here\n")

    def setUp(self):
        super().setUp()
        import pathlib, shutil, json
        here = os.path.dirname(os.path.abspath(__file__))
        os.makedirs(self.path("tools"), exist_ok=True)
        shutil.copy(os.path.join(here, "..", "..", "tools", "update_songster.py"), self.path("update_songster.py"))
        with open(self.path("VERSION"), "w") as f:
            f.write("2.12.0\n")
        os.makedirs(self.path("gh/v2.13.0"))
        with open(self.path("gh/tags.json"), "w") as f:
            json.dump([{"name": "v2.13.0"}, {"name": "v2.12.0"}], f)
        with open(self.path("gh/v2.13.0/CHANGELOG.md"), "w") as f:
            f.write(self.CHANGELOG)
        base = pathlib.Path(self.path("gh")).as_uri()
        self.env = {"SONGSTER_UPDATE_TAGS": base + "/tags.json",
                    "SONGSTER_UPDATE_FEED": base + "/none.atom",
                    "SONGSTER_UPDATE_NOTES": base + "/{tag}/CHANGELOG.md"}
        from unittest import mock
        patcher = mock.patch.dict(os.environ, self.env)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.g.RELEASE = "2.12.0"

    def update(self):
        return self.ask("/api/state")[1]["setup"]["help"]["update"]

    def check(self):
        self.assertEqual(self.ask("/api/check_updates", {})[0], 200)
        end = time.time() + 5
        while self.update()["checking"] and time.time() < end:
            time.sleep(0.02)
        return self.update()

    def test_a_newer_release_and_whats_new_since_this_one(self):
        u = self.check()
        self.assertEqual((u["newest"], u["have"], u["error"]), ("2.13.0", "2.12.0", ""))
        self.assertEqual(u["news"], ["## 2.13.0", "- Snow on the start page", "## 2.12.1", "- A fix"])

    def test_you_have_is_the_installed_version(self):
        self.g.RELEASE = "2.13.0"                 # the game says one thing,
        u = self.check()                          # tools/VERSION another: updates go by that
        self.assertEqual((u["have"], u["newest"]), ("2.12.0", "2.13.0"))

    def test_this_is_the_newest(self):
        with open(self.path("VERSION"), "w") as f:
            f.write("2.13.0\n")
        u = self.check()
        self.assertEqual((u["newest"], u["checked"], u["news"]), ("", True, []))

    def test_no_internet_is_told_only_when_pressed(self):
        os.remove(self.path("gh/tags.json"))
        self.assertEqual(self.check()["error"], "Couldn't check for updates.")
        self.g.HELP["update"]["error"] = ""
        self.g.check_updates()                      # by itself, at the start
        end = time.time() + 5
        while self.g.HELP["update"]["checking"] and time.time() < end:
            time.sleep(0.02)
        self.assertEqual(self.update()["error"], "")

    def test_a_strange_answer(self):
        with open(self.path("gh/tags.json"), "w") as f:
            f.write("<html>rate limited</html>")
        self.assertEqual(self.check()["error"], "Couldn't check for updates.")

    def test_notes_that_cant_be_read(self):
        os.remove(self.path("gh/v2.13.0/CHANGELOG.md"))
        u = self.check()
        self.assertEqual(u["newest"], "2.13.0")
        self.assertEqual(u["news"], ["(What's new couldn't be read from GitHub.)"])

    def test_update_now_says_how_and_waits_for_the_game(self):
        code, answer = self.ask("/api/update_now", {})
        self.assertEqual(code, 400)
        self.assertIn("double-click update_songster", answer["error"])
        self.ask("/api/new", self.settings("Aino", "Mikko"))
        self.assertEqual(self.ask("/api/update_now", {})[1]["error"], "Finish or end the game first.")
        os.makedirs(self.path(".git"))
        self.assertIn("git pull", self.ask("/api/update_now", {})[1]["error"])

    def test_under_the_starter_update_now_stops_songster_for_it(self):
        from unittest import mock
        stopped = []
        self.g.EXIT["it"] = stopped.append
        with mock.patch.dict(os.environ, {"SONGSTER_STARTER": "1"}):
            code, answer = self.ask("/api/update_now", {})
        self.assertEqual(code, 200)
        self.assertTrue(answer["setup"]["help"]["update"]["updating"])
        end = time.time() + 5
        while not stopped and time.time() < end:
            time.sleep(0.02)
        self.assertEqual(stopped, [75])

    def test_how_the_last_update_went_is_shown_once(self):
        import json
        self.g.RELEASE = "2.13.0"
        for result, shown in (({"ok": True, "before": "2.12.0", "after": "2.13.0"},
                               {"ok": True, "version": "2.13.0", "crashed": False, "news": []}),
                              ({"ok": True, "before": "2.12.0", "after": "2.13.0", "news": ["## 2.13.0", "- Snow"]},
                               {"ok": True, "version": "2.13.0", "crashed": False, "news": ["## 2.13.0", "- Snow"]}),
                              ({"ok": True, "before": "2.12.0", "after": "2.13.0", "news": "damaged"},
                               {"ok": True, "version": "2.13.0", "crashed": False, "news": []}),
                              ({"ok": False, "before": "2.13.0", "why": "tests"},
                               {"ok": False, "version": "2.13.0", "crashed": False, "news": []}),
                              ({"ok": False, "crashed": True}, {"ok": False, "version": "2.13.0", "crashed": True, "news": []}),
                              ({"ok": True, "before": "2.13.0", "after": "2.13.0"}, None)):
            with open(self.path("update_result.json"), "w") as f:
                json.dump(result, f)
            self.assertEqual(self.g.last_update(), shown, result)
            self.assertFalse(os.path.exists(self.path("update_result.json")))
            self.assertIsNone(self.g.last_update())
        with open(self.path("update_result.json"), "w") as f:
            f.write("{broken")
        self.assertIsNone(self.g.last_update())

    def test_earlier_releases_are_offered_to_go_back_to(self):
        with open(self.path("gh/tags.json"), "w") as f:
            f.write('[{"name": "v3.4.0"}, {"name": "v3.3.0"}, {"name": "v3.1.0"}, {"name": "v3.0.0"}]')
        with open(self.path("VERSION"), "w") as f:
            f.write("3.4.0\n")
        self.assertEqual(self.check()["older"], ["3.3.0", "3.1.0"])

    def test_going_back_tells_the_updater_and_stops_for_the_starter(self):
        from unittest import mock
        stopped = []
        self.g.EXIT["it"] = stopped.append
        self.assertIn("Check for updates first", self.ask("/api/go_back", {"version": "3.3.0"})[1]["error"])
        self.g.HELP["update"]["older"] = ["3.3.0", "3.2.0"]
        self.assertIn("Check for updates first", self.ask("/api/go_back", {"version": "2.0.0"})[1]["error"])
        with mock.patch.dict(os.environ, {"SONGSTER_STARTER": "1"}):
            code, answer = self.ask("/api/go_back", {"version": "3.2.0"})
        self.assertEqual(code, 200, answer)
        self.assertEqual(self.read("data/update_wanted.json"), {"version": "3.2.0"})
        end = time.time() + 5
        while not stopped and time.time() < end:
            time.sleep(0.02)
        self.assertEqual(stopped, [75])

    def test_going_back_waits_for_the_game(self):
        self.g.HELP["update"]["older"] = ["3.3.0"]
        self.ask("/api/new", self.settings("Aino", "Mikko"))
        self.assertEqual(self.ask("/api/go_back", {"version": "3.3.0"})[1]["error"],
                         "Finish or end the game first.")
        self.assertFalse(os.path.exists(self.path("data/update_wanted.json")))

    def test_only_on_the_computer(self):
        for action in ("check_updates", "update_now", "go_back"):
            self.assertEqual(self.phone("/api/" + action, {})[0], 403, action)


class Closing(ServerCase):
    def test_close_songster_ends_it_and_keeps_the_game(self):
        stopped = []
        self.g.EXIT["it"] = stopped.append
        self.ask("/api/new", self.settings("Aino", "Mikko"))
        os.remove(self.path("game_save.json")) if os.path.exists(self.path("game_save.json")) else None
        self.assertEqual(self.ask("/api/close", {})[0], 200)
        end = time.time() + 5
        while not stopped and time.time() < end:
            time.sleep(0.02)
        self.assertEqual(stopped, [0])
        self.assertTrue(os.path.exists(self.path("game_save.json")))

    def test_only_on_the_computer(self):
        self.g.EXIT["it"] = lambda code: self.fail("a phone closed Songster")
        self.assertEqual(self.phone("/api/close", {})[0], 403)


class MailWithTheFile(ServerCase):
    """Apple Mail gets the report attached; otherwise the link and the folder, as before."""

    HANDLERS = '''(
        {
        LSHandlerRoleAll = "%s";
        LSHandlerURLScheme = mailto;
    }
)'''

    def runner(self, handler="com.apple.mail", accounts="1", fails=False):
        import types
        self.ran = []

        def run(cmd, **kw):
            self.ran.append(cmd)
            if cmd[0] == "defaults":
                return types.SimpleNamespace(returncode=0, stdout=self.HANDLERS % handler if handler else "")
            if "count of accounts" in cmd[-1]:
                return types.SimpleNamespace(returncode=0, stdout=accounts + "\n")
            return types.SimpleNamespace(returncode=1 if fails else 0, stdout="")
        return run

    def test_mail_with_an_account_gets_the_file(self):
        ok = self.g.mail_on_mac("/x/Songster report.zip", 'A "report"', "Hello", self.runner())
        self.assertTrue(ok)
        script = self.ran[-1][-1]
        self.assertIn('POSIX file "/x/Songster report.zip"', script)
        self.assertIn('subject:"A \\"report\\""', script)
        self.assertNotIn("to recipient", script)          # no address yet

    def test_no_mail_account_or_another_email_app(self):
        self.assertFalse(self.g.mail_on_mac("/x.zip", "s", "b", self.runner(accounts="0")))
        self.assertFalse(self.g.mail_on_mac("/x.zip", "s", "b", self.runner(handler="com.google.chrome")))
        self.assertFalse(self.g.mail_on_mac("/x.zip", "s", "b", self.runner(fails=True)))
        self.assertTrue(self.g.mail_on_mac("/x.zip", "s", "b", self.runner(handler=None)))  # Mail by default

    def email_done(self):
        end = time.time() + 5
        while getattr(self.g, "MAILING", {}).get("open") and time.time() < end:
            time.sleep(0.01)

    def test_the_game_goes_on_while_the_email_is_open(self):
        """Outlook answers only when its window is closed: until then everything was stuck."""
        closed, mailed = threading.Event(), []
        self.addCleanup(closed.set)
        self.g.MAIL["it"] = lambda *a: mailed.append(a) or closed.wait(20)
        self.g.HELP["report"]["zip"] = self.path("songster.py")      # any file will do
        self.assertEqual(self.ask("/api/new", self.settings(cards=1))[0], 200)
        self.assertEqual(self.ask("/api/email_report", {})[0], 200)
        self.assertEqual(self.ask("/api/place", {"gap": 1})[0], 200)
        self.assertEqual(self.phone("/api/state")[0], 200)
        code, answer = self.ask("/api/email_report", {})             # pressed again
        self.assertEqual((code, len(mailed)), (400, 1))
        self.assertIn("open already", answer["error"])
        closed.set()
        self.email_done()
        self.assertEqual(self.ask("/api/email_report", {})[0], 200)  # closed: it can be opened again
        self.email_done()
        self.assertEqual(len(mailed), 2)

    def test_an_email_program_that_fails_can_be_tried_again(self):
        def broken(*a):
            raise OSError("no program for email links")
        self.g.OPEN["it"] = broken
        self.g.HELP["report"]["zip"] = self.path("songster.py")
        for _ in range(2):
            self.assertEqual(self.ask("/api/email_report", {})[0], 200)
            self.email_done()
        self.assertIn("report email failed", self.read("game_log.txt"))

    def windows(self, user=None, computer=None, profiles=None):
        """A stand-in winreg: the default email programs, and how many profiles each place has."""
        profiles = profiles or {}

        class Key(str):
            __enter__ = lambda key: key
            __exit__ = lambda key, *a: None

        def found(value):
            if value is None:
                raise FileNotFoundError("no such key")
            return value
        return types.SimpleNamespace(
            HKEY_CURRENT_USER="user", HKEY_LOCAL_MACHINE="computer",
            QueryValue=lambda root, key: found({"user": user, "computer": computer}[root]),
            OpenKey=lambda root, key: Key(found(next((k for k in profiles if k in key), None))),
            QueryInfoKey=lambda key: (profiles[key], 0, 0))

    def test_outlook_that_was_never_set_up_isnt_asked(self):
        """Seen on 2027-01-01: Office was installed and Outlook never set up. Outlook then told
        the player to create a profile in the Control Panel, and no message opened."""
        ready, outlook = self.g.windows_mail_ready, "Microsoft Outlook"
        self.assertFalse(ready(self.windows(computer=outlook, profiles={"16.0": 0})))  # as seen
        self.assertFalse(ready(self.windows(computer=outlook)))
        self.assertFalse(ready(self.windows(user="", computer="")))                    # no program
        self.assertFalse(ready(self.windows()))
        self.assertTrue(ready(self.windows(computer=outlook, profiles={"16.0": 1})))
        self.assertTrue(ready(self.windows(computer=outlook, profiles={"16.0": 0, "Messaging": 1})))
        self.assertTrue(ready(self.windows(user="Mozilla Thunderbird", computer=outlook)))

    def test_windows_then_uses_the_link_and_the_folder(self):
        asked = []
        self.g.sys = types.SimpleNamespace(platform="win32")
        self.g.mail_on_windows = lambda *a: asked.append(a) or True
        self.g.windows_mail_ready = lambda: False
        self.assertFalse(self.g.mail_with_file("x.zip", "s", "b"))
        self.assertEqual(asked, [])
        self.g.windows_mail_ready = lambda: True
        self.assertTrue(self.g.mail_with_file("x.zip", "s", "b"))

    def test_write_an_email_uses_mail_when_it_can(self):
        os.makedirs(os.path.dirname(self.path("songster_report.py")), exist_ok=True)
        with open(self.path("songster_report.py"), "w") as f:
            f.write(STAND_IN)
        open(self.path("go"), "w").close()
        opened, mailed = [], []
        self.g.OPEN["it"] = lambda target, reveal=False: opened.append(target)
        self.g.MAIL["it"] = lambda *a: mailed.append(a) or True
        self.ask("/api/make_report", {})
        end = time.time() + 5
        while not self.ask("/api/state")[1]["setup"]["help"]["report"]["zip"] and time.time() < end:
            time.sleep(0.02)
        self.ask("/api/email_report", {})
        self.email_done()
        self.assertEqual(len(mailed), 1)
        self.assertTrue(mailed[0][0].endswith("Songster report 2026-12-31 10.00.zip"))
        self.assertEqual(opened, [])                       # no link, no folder
        self.g.MAIL["it"] = lambda *a: False
        self.ask("/api/email_report", {})
        self.email_done()
        self.assertTrue(opened[0].startswith("mailto:"))
