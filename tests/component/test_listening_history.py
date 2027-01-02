"""Music's "Use Listening History": read and changed only when the start page asks."""
import json
import os
import time

from helpers import Case, ServerCase


class FakeSettingsMac:
    """Music's Settings window as the accessibility functions see it, and the keys sent to it.

    Cmd + , opens the window on the Playback tab; General shows the tick box. A press on the
    tick box changes only the open window; OK keeps it, Cancel forgets it."""

    def __init__(self, on=True, box=True, ignores_press=False, front="Terminal"):
        self.kept, self.box, self.ignores, self.front = on, box, ignores_press, front
        self.open, self.tab, self.shown, self.said = False, "Playback", on, []

    # MusicSettings' run(): AppleScript
    def run(self, code):
        self.said.append(code)
        if "name of first process whose frontmost" in code:
            return self.front
        if 'keystroke ","' in code:
            self.open, self.tab, self.shown = True, "Playback", self.kept
        elif 'keystroke "w"' in code:
            self.open = False
        elif "set frontmost of process" in code:
            self.front = code.split('"')[3]
        elif 'application "Music" to activate' in code:
            self.front = "Music"
        return ""

    # MusicSettings' reader
    def pid(self, name):
        return 42

    def windows(self, pid):
        return [("main", "Music")] + ([("settings", self.tab)] if self.open else [])

    def rows(self, window):
        if window != "settings":
            raise AssertionError("only the Settings window is read")
        rows = [("general", "AXButton", "General", ""), ("playback", "AXButton", "Playback", ""),
                ("sync", "AXCheckBox", "Sync Library (aino@example.com)", "1"),
                ("ok", "AXButton", "OK", ""), ("cancel", "AXButton", "Cancel", "")]
        if self.tab == "General" and self.box:
            rows.append(("box", "AXCheckBox", "Use Listening History", "1" if self.shown else "0"))
        return rows

    def press(self, element):
        if element == "general":
            self.tab = "General"
        elif element == "box" and not self.ignores:
            self.shown = not self.shown
        elif element == "ok":
            self.kept, self.open = self.shown, False
        elif element == "cancel":
            self.open = False
        elif element == "sync":
            raise AssertionError("pressed the wrong tick box")
        return 0


class Window(Case):
    """The real MusicSettings, on a stand-in window."""

    def settings(self, mac):
        return self.g.MusicSettings(reader=mac, run=mac.run, wait=lambda s: None)

    def test_reading_changes_nothing(self):
        for on in (True, False):
            mac = FakeSettingsMac(on=on)
            self.assertEqual(self.settings(mac).read(), on)
            self.assertEqual((mac.kept, mac.open, mac.front), (on, False, "Terminal"))

    def test_turned_off_and_on_and_read_back(self):
        mac = FakeSettingsMac(on=True)
        s = self.settings(mac)
        self.assertIs(s.change(False), False)
        self.assertIs(mac.kept, False)
        self.assertIs(s.change(False), False)   # already off: left as it is
        self.assertIs(s.change(True), True)
        self.assertEqual((mac.kept, mac.open, mac.front), (True, False, "Terminal"))

    def test_a_press_that_changes_nothing_is_told_as_it_is(self):
        mac = FakeSettingsMac(on=True, ignores_press=True)
        self.assertIs(self.settings(mac).change(False), True)

    def test_no_tick_box_is_an_error_and_the_window_closes(self):
        mac = FakeSettingsMac(box=False)
        for job in (lambda s: s.read(), lambda s: s.change(False)):
            with self.assertRaises(RuntimeError):
                job(self.settings(mac))
            self.assertFalse(mac.open)
            self.assertEqual(mac.front, "Terminal")

    def test_settings_that_never_open(self):
        mac = FakeSettingsMac()
        mac.run = lambda code: "Terminal" if "frontmost is true" in code else ""
        with self.assertRaises(RuntimeError):
            self.settings(mac).read()


class FromThePage(ServerCase):
    clicking = True

    def setUp(self):
        super().setUp()
        self.g.LISTENING.update(here=True, state="", busy="", error="")
        self.mac = FakeSettingsMac(on=True)
        self.g.SETTINGS["it"] = self.g.MusicSettings(reader=self.mac, run=self.mac.run, wait=lambda s: None)

    def info(self):
        return self.ask("/api/state")[1]["setup"]["history"]

    def press(self, do):
        status, answer = self.ask("/api/history", {"do": do})
        self.assertEqual(status, 200, answer)
        end = time.time() + 5
        while self.info()["busy"] and time.time() < end:
            time.sleep(0.02)
        return self.info()

    def test_check_then_off_then_on(self):
        self.assertEqual(self.info()["state"], "")
        self.assertEqual(self.press("check")["state"], "on")
        self.assertEqual(self.press("off")["state"], "off")
        self.assertIs(self.mac.kept, False)
        with open(self.path("listening_history.json")) as f:
            self.assertEqual(json.load(f)["state"], "off")
        self.assertEqual(self.press("on")["state"], "on")
        self.assertIs(self.mac.kept, True)

    def test_the_account_is_never_in_the_log(self):
        self.press("off")
        self.press("check")
        log = open(self.path("game_log.txt"), encoding="utf-8").read() if os.path.exists(self.path("game_log.txt")) else ""
        self.assertIn("listening history", log)
        self.assertNotIn("example.com", log)

    def test_not_found_is_not_known_never_off(self):
        self.mac.box = False
        info = self.press("off")
        self.assertEqual(info["state"], "unknown")
        self.assertIn("Music > Settings > General", info["error"])

    def test_a_change_music_didnt_keep_is_said(self):
        self.mac.ignores = True
        info = self.press("off")
        self.assertEqual(info["state"], "on")
        self.assertIn("didn't keep", info["error"])

    def test_refused_during_a_game_and_from_a_phone(self):
        self.assertEqual(self.phone("/api/history", {"do": "check"})[0], 403)
        self.ask("/api/new", self.settings("Aino", "Mikko"))
        self.assertEqual(self.ask("/api/history", {"do": "check"})[1]["error"], "Finish or end the game first.")
        self.assertIs(self.mac.kept, True)
        self.assertEqual(self.mac.said, [])

    def test_only_for_music_on_a_mac(self):
        self.g.LISTENING["here"] = False
        self.assertIsNone(self.info())
        self.assertEqual(self.ask("/api/history", {"do": "off"})[0], 400)
        self.g.LISTENING["here"] = True
        self.player.app.name = "Spotify"
        self.assertEqual(self.info(), {"app": "Spotify"})   # the page says how it's done in Spotify
        self.assertEqual(self.ask("/api/history", {"do": "off"})[0], 400)
        self.assertEqual(self.mac.said, [])

    def test_without_clicking_it_says_how(self):
        self.player.clicker = None
        self.assertIs(self.info()["clicking"], False)
        self.assertIn("Music > Settings > General", self.ask("/api/history", {"do": "off"})[1]["error"])

    def test_nothing_happens_at_start_or_close(self):
        self.ask("/api/state")
        self.assertEqual(self.mac.said, [])


class BackOnWhenClosing(FromThePage):
    """The Settings panel's choice: turn it back on when Songster closes from its menu."""

    def setUp(self):
        super().setUp()
        self.stopped = []
        self.g.EXIT["it"] = lambda code: self.stopped.append((code, self.mac.kept))

    def choose(self, on):
        status, answer = self.ask("/api/history_close", {"on": on})
        self.assertEqual(status, 200, answer)

    def close(self, path="/api/close"):
        self.assertEqual(self.ask(path, {})[0], 200)
        end = time.time() + 5
        while not self.stopped and time.time() < end:
            time.sleep(0.02)
        return self.stopped

    def test_chosen_it_is_back_on_before_songster_ends(self):
        self.press("off")
        self.choose(True)
        self.assertIs(self.info()["on_close"], True)
        with open(self.path("listening_history.json")) as f:
            saved = json.load(f)
        self.assertEqual((saved["state"], saved["on_close"]), ("off", True))
        self.assertEqual(self.close(), [(0, True)])      # on before the exit
        self.assertEqual(self.g.LISTENING["state"], "on")

    def test_not_chosen_or_not_off_it_is_left_alone(self):
        self.press("off")
        self.assertEqual(self.close(), [(0, False)])
        self.stopped.clear()
        self.choose(True)
        self.g.LISTENING["state"] = "unknown"           # not known to be off: no opening Music's settings
        said = len(self.mac.said)
        self.assertEqual(self.close(), [(0, False)])
        self.assertEqual(len(self.mac.said), said)

    def test_the_choice_is_remembered(self):
        self.choose(True)
        self.choose(False)
        self.choose(True)
        with open(self.path("listening_history.json")) as f:
            self.assertIs(json.load(f)["on_close"], True)

    def test_update_now_turns_it_back_on_too(self):
        from unittest import mock
        self.press("off")
        self.choose(True)
        with mock.patch.dict(os.environ, {"SONGSTER_STARTER": "1"}):
            self.assertEqual(self.close("/api/update_now"), [(self.g.UPDATE_CODE, True)])

    def test_during_a_game_the_music_stops_first(self):
        self.press("off")
        self.choose(True)
        self.ask("/api/new", self.settings("Aino", "Mikko"))
        paused = []
        self.player.app.pause = lambda: paused.append(self.mac.kept)
        self.assertEqual(self.close(), [(0, True)])
        self.assertEqual(paused[0], False)               # paused before Music's settings opened
        self.assertTrue(self.player.closing)

    def test_only_with_music_and_only_from_the_computer(self):
        self.assertEqual(self.phone("/api/history_close", {"on": True})[0], 403)
        self.player.app.name = "Spotify"
        self.assertEqual(self.ask("/api/history_close", {"on": True})[0], 400)
