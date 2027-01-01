"""The real program as its own process, a stand-in Mac around it, and two phones."""
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest

from browser import open_browser
from helpers import ROOT, DATA_NAMES

FAKE_MAC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fake_mac")


class Evening:
    @classmethod
    def setUpClass(cls):
        cls.browser = open_browser(cls)

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="songster")
        self.addCleanup(shutil.rmtree, self.folder, True)
        shutil.copy(os.path.join(ROOT, "songster.py"), self.folder)
        shutil.copytree(os.path.join(FAKE_MAC, "lib"), os.path.join(self.folder, "lib"))
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.sim = os.path.join(self.folder, "sim.json")
        self.errors, self.program = [], None
        self.addCleanup(self.stop)
        self.start()

    def start(self):
        env = dict(os.environ, PATH=FAKE_MAC + os.pathsep + os.environ["PATH"], SIM_FILE=self.sim,
                   SIM_CODE=FAKE_MAC, SONGSTER_PORT=str(self.port), PYTHONUNBUFFERED="1")
        starts = self.read("terminal.txt").count("Press Ctrl") if os.path.exists(
            os.path.join(self.folder, "terminal.txt")) else 0
        with open(os.path.join(self.folder, "terminal.txt"), "a") as out:
            self.program = subprocess.Popen(
                [sys.executable, os.path.join(self.folder, "songster.py"), "--allow-clicking",
                 "--no-browser"], env=env, stdout=out, stderr=subprocess.STDOUT)
        self.until(lambda: self.read("terminal.txt").count("Press Ctrl") > starts)

    def stop(self, how=signal.SIGINT):
        if self.program and self.program.poll() is None:
            self.program.send_signal(how)
            self.program.wait(5)

    def read(self, name):
        where = os.path.join(self.folder, "data", name) if name in DATA_NAMES else \
            os.path.join(self.folder, name)  # the players' files are in data/ (3.0.0 on)
        with open(where, encoding="utf-8") as f:
            return json.load(f) if name.endswith(".json") else f.read()

    def until(self, true, seconds=15):
        end = time.time() + seconds
        while time.time() < end:
            if self.program.poll() is not None:
                self.fail("the program stopped:\n" + self.read("terminal.txt"))
            try:
                found = true()
            except (OSError, ValueError):
                found = None
            if found:
                return found
            time.sleep(0.03)
        self.fail("waited too long. Log:\n" + self.read("game_log.txt")[-1500:])

    def page(self, path, width, height):
        context = self.browser.new_context(viewport={"width": width, "height": height})
        self.addCleanup(context.close)
        page = context.new_page()
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.set_default_timeout(15000)
        page.goto("http://%s:%d%s" % ("localhost" if path == "/" else "phone.test", self.port, path))
        return page

    def begin(self, goal):
        self.tv = self.page("/", 1440, 780)
        self.tv.wait_for_selector("#names input")
        for i, name in enumerate(("Aino", "Mikko")):
            self.tv.locator("#names input").nth(i).fill(name)
        self.tv.click("#changeSettings")                 # Settings > Phones and screens (3.6.0)
        self.tv.click("[data-tab='2']")
        self.tv.select_option("#screens", "1")
        self.tv.keyboard.press("Escape")
        self.tv.select_option("#goal", goal)
        self.tv.click("#begin")
        key = self.read("phone_key.txt")
        self.phones = [self.page("/p?k=" + key, 390, 780) for _ in range(2)]
        for page, name in zip(self.phones, ("Aino", "Mikko")):
            page.click('text="%s"' % name)

    def playing(self):
        """The saved game, once its song can be heard and the clock runs."""
        d = self.read("game_save.json")
        music = json.load(open(self.sim, encoding="utf-8"))
        return d if d and d["deadline"] and music["playing"] else None

    def turn(self, right):
        """The phone at turn guesses, right or wrong; the other passes."""
        d = self.until(lambda: self.playing() if self.read("game_save.json")["phase"] == "guess"
                       else None)
        mine, other = self.phones[d["turn"]], self.phones[1 - d["turn"]]
        cards = d["teams"][d["turn"]]["cards"]
        music = json.load(open(self.sim, encoding="utf-8"))
        self.assertEqual(music["now"], d["song"]["title"])
        mine.wait_for_selector("text=Your turn")
        if cards:
            years, year = [c["year"] for c in cards], d["song"]["year"]
            fits = [(i == 0 or years[i - 1] <= year) and (i == len(years) or year <= years[i])
                    for i in range(len(years) + 1)]
            if right not in fits:
                right = not right
            mine.locator("#line .gap").nth(fits.index(right)).click()
            mine.wait_for_function("G.gap !== null")
        mine.click('text="Lock in"')
        other.click('text="No steal"')                 # everybody has two tokens
        self.until(lambda: self.read("game_save.json")["phase"] in ("revealed", "won"))
        return mine, right


@unittest.skipUnless(sys.platform == "darwin", "the stand-in Mac")
class WholeGame(Evening, unittest.TestCase):
    def steps(self):
        with open(self.sim, encoding="utf-8") as f:
            log = json.load(f)["log"]
        return [w for w, _ in log if w in ("curtain", "search", "play", "hide", "front")]

    def test_a_game_on_one_screen_from_start_to_win(self):
        self.begin("lightning,3")
        wrong = 0
        for n in range(16):
            mine, right = self.turn(right=n != 2)
            wrong += not right
            if self.read("game_save.json")["phase"] == "won":
                break
            if not right:
                self.tv.wait_for_selector("#missed >> text=Missed")
            if n % 2 == 0:                              # sometimes they talk, sometimes hurry
                self.until(lambda: self.steps()[-4:] == ["curtain", "search", "hide", "front"])
            mine.click("text=Next song")
        self.tv.wait_for_selector("text=wins the game!")
        text = " ".join(self.steps())
        first, *others = [x.strip() for x in re.split(r"(?=curtain)", text) if x.strip()]
        self.assertEqual(first, "curtain search play hide front")
        self.assertIn("curtain search hide front", others)        # looked for during an answer
        self.assertIn("curtain play hide front", others)          # and then only clicked
        self.assertEqual(sum("search" in x for x in others), sum("play" in x for x in others))
        self.tv.click("text=New game")
        self.tv.wait_for_selector("#boardMini >> text=Leaderboard")       # short on the page
        self.tv.click("#menuBtn")                                          # all of it in the menu
        self.tv.click("[data-open='boardPanel']")
        self.tv.wait_for_selector("#boardBox >> text=100%" if not wrong else "#boardBox")
        self.assertEqual(len(self.read("results.json")), 1)
        reveals = self.read("game_log.txt").count("reveal |")
        self.assertEqual(len(self.read("played.json")), reveals)
        self.assertEqual(self.read("songs_played.csv").count("\n"), reveals + 1)
        self.assertEqual(self.errors, [])


@unittest.skipUnless(sys.platform == "darwin", "the stand-in Mac")
class Interrupted(Evening, unittest.TestCase):
    def test_a_crash_an_update_and_a_break(self):
        self.begin("lightning,5")
        self.turn(True)[0].click("text=Next song")
        before = self.until(self.playing)
        self.stop(signal.SIGKILL)                      # no goodbye
        with open(os.path.join(self.folder, "songster.py"), "a") as f:
            f.write("\n# an update\n")
        self.tv.evaluate("window.old = 1")
        self.start()
        self.tv.wait_for_function("window.old === undefined")
        after = self.read("game_save.json")
        self.assertEqual((after["song"], after["turn"]), (before["song"], before["turn"]))
        phone = self.phones[after["turn"]]
        phone.wait_for_selector("text=Your turn")
        plays = lambda: [w for w, _ in json.load(open(self.sim, encoding="utf-8"))["log"]].count("play")
        heard = plays()                                # the crash left the old one playing
        phone.click('text="Play"')                     # the restarted game finds it again
        self.until(lambda: plays() > heard and self.playing())
        phone.click('[aria-label="Pause the game"]')
        self.tv.wait_for_selector("#paused h2")
        self.until(lambda: not json.load(open(self.sim, encoding="utf-8"))["playing"])
        phone.click("text=Continue")
        self.until(self.playing)
        self.stop()                                    # Ctrl + C also stops the music
        self.assertFalse(json.load(open(self.sim, encoding="utf-8"))["playing"])
        self.assertRegex(self.read("terminal.txt"), re.compile(r"Stopped\.\s*$"))
        self.assertEqual(self.errors, [])


@unittest.skipUnless(sys.platform == "darwin", "the stand-in Mac")
class MacCheck(unittest.TestCase):
    """mac_check.py itself, on the stand-in Mac."""

    def test_it_reports_and_changes_nothing(self):
        folder = tempfile.mkdtemp(prefix="songster")
        self.addCleanup(shutil.rmtree, folder, True)
        os.makedirs(os.path.join(folder, "tools"))
        for name in ("songster.py", "tools/mac_check.py"):
            shutil.copy(os.path.join(ROOT, name), os.path.join(folder, name))
        shutil.copytree(os.path.join(FAKE_MAC, "lib"), os.path.join(folder, "lib"))
        env = dict(os.environ, PATH=FAKE_MAC + os.pathsep + os.environ["PATH"], SIM_CODE=FAKE_MAC,
                   SIM_FILE=os.path.join(folder, "sim.json"), PYTHONDONTWRITEBYTECODE="1")
        run = lambda *a: subprocess.run([sys.executable, os.path.join(folder, "tools", "mac_check.py"), *a],
                                        env=env, capture_output=True, text=True, timeout=60)
        self.assertIn("If that is fine", run().stderr)
        self.assertFalse(os.path.exists(env["SIM_FILE"]))          # nothing was touched
        out = run("--allow-clicking")
        self.assertIn("ALL OK", out.stdout, out.stdout + out.stderr)
        self.assertEqual(sorted(os.listdir(folder)),
                         ["data", "lib", "sim.json", "songster.py", "tools"])
        self.assertEqual(os.listdir(os.path.join(folder, "data")), ["mac_check.txt"])


if __name__ == "__main__":
    unittest.main()
