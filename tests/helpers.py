"""Everything the tests share: a fresh game, a clock that obeys, and fakes for the outside world."""
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time as real_time
import types
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
COMPILED = {}


def load(name, folder):
    """Run songster.py or build_songs.py as if it were installed in this folder."""
    where = next((d for d in ("songs", "tools", "dev", "")  # where each script lives; an old copy
                  if os.path.exists(os.path.join(ROOT, d, name + ".py"))), "")  # may be left here
    path = os.path.join(ROOT, where, name + ".py")
    if path not in COMPILED:
        with open(path, encoding="utf-8") as f:
            COMPILED[path] = compile(f.read(), path, "exec")
    here = os.path.join(folder, where, name + ".py")
    os.makedirs(os.path.dirname(here), exist_ok=True)
    if not os.path.exists(here):
        shutil.copy(path, here)
    module = types.ModuleType(name)
    module.__file__ = here
    exec(COMPILED[path], module.__dict__)
    return module


# The players' files, which Songster keeps in data/ (DATA_NAMES in src/00_start.py).
DATA_NAMES = ("game_save.json", "game_history.json", "game_heard.json", "bad_songs.json",
              "not_found_songs.json", "extra_songs.json", "results.json", "players.json",
              "reports.json", "corrections.json", "played.json", "last_settings.json",
              "sound_app.json", "phone_key.txt", "game_log.txt", "games.csv", "songs_played.csv",
              "sound_test.txt", "update_result.json", "mac_check.txt", "spotify_check.txt",
              "setup_tests.txt", "update_tests.txt", "reports", "game_records", "language.json",
              "listening_history.json")


class Clock:
    """Stands in for the time module. Sleeping takes no time; timers go off when due."""

    def __init__(self, now=1_800_000_000.0):
        self.now, self.timers = now, []
        self.strftime, self.localtime = real_time.strftime, real_time.localtime

    def time(self):
        return self.now

    monotonic = time

    def sleep(self, seconds):
        end = self.now + max(0, seconds)
        while True:
            due = [t for t in self.timers if t.at <= end]
            if not due:
                break
            first = min(due, key=lambda t: t.at)
            self.timers.remove(first)
            self.now = max(self.now, first.at)
            first.call(*first.args)
        self.now = end

    def threading(self):
        """The threading module, with timers that follow this clock."""
        clock = self

        class Timer:
            def __init__(self, seconds, call, args=()):
                self.at, self.call, self.args = clock.now + seconds, call, args

            def start(self):
                clock.timers.append(self)

            def cancel(self):
                if self in clock.timers:
                    clock.timers.remove(self)
        return types.SimpleNamespace(Timer=Timer, Thread=threading.Thread, Lock=threading.Lock,
                                     RLock=threading.RLock)


def has_git():
    """A git that works. A Mac without Apple's developer tools has only a stand-in git that
    opens an install dialog: xcode-select tells about the tools without opening anything."""
    if not shutil.which("git"):
        return False
    if sys.platform == "darwin":
        try:
            return subprocess.run(["xcode-select", "-p"], capture_output=True,
                                  timeout=10).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            return False
    return True


def in_git_copy():
    """This Songster is a git clone (a developer's), not a zip or an update."""
    return os.path.isdir(os.path.join(ROOT, ".git")) and has_git()


class FakeMusic:
    """The Music app: a library, a catalogue, a search page with rows, and a mouse.

    A click lands on whatever is at that place on the screen, so aiming at the wrong row
    plays the wrong song, as on a real Mac.
    """
    _SCROLL_AREA = "scroll area 2"

    def __init__(self, game, clock):
        self.g, self.clock = game, clock
        self.library = {}         # track id -> (title, artist)
        self.catalogue = {}       # query -> rows (name, kind, artist); others are made up
        self.other_singers = []   # who else sings each children's song
        self.missing = set()      # ids of songs that Apple Music doesn't have
        self.new_macos = False    # macOS 27 writes "Name, Song · Artist" in one text
        self.cards = False        # Music 1.7: results are cards with an Apple Music id
        self.version = "1.6.6"
        self.moving = []          # rows that later looks at the page show instead
        self.no_buttons = False   # rows never show a Play button
        self.dead_clicks = 0      # how many clicks Music ignores
        self.unplayable = set()   # names that never start
        self.stuck = set()        # names that "play" but stay at 0:00, as if not streamable
        self.search_problem = ""
        self.error = ""           # osascript fails with this
        self.hangs = False        # osascript never answers
        self.length = 200.0
        self.rows, self.now, self.playing = [], "", False
        self.at, self.since = 0.0, 0.0
        self.hovered = None
        self.front, self.visible = "Google Chrome", True
        self.curtain_error = ""
        self.curtain_up = False
        self.log = []

    def songs_heard(self):
        return [what for do, what in self.log if do == "play"]

    # --- what Music does

    def begin(self, name):
        self.now, self.playing, self.at, self.since = name, True, 0.0, self.clock.now
        self.log.append(("play", name))

    def position(self):
        at = self.at + (self.clock.now - self.since if self.playing and self.now not in self.stuck
                        else 0)
        if at >= self.length:  # Music goes on to another song by itself
            self.begin("AUTOPLAY")
            at = 0.0
        return at

    def pause(self):
        self.at, self.playing = self.position(), False
        self.log.append(("pause", None))

    # --- osascript, as the Player class runs it

    def run(self, cmd, **options):
        if cmd[0] == "ipconfig":
            return types.SimpleNamespace(stdout="", returncode=1)
        assert cmd[0] == "osascript", cmd
        if self.hangs:
            raise self.g.subprocess.TimeoutExpired(cmd, options.get("timeout"))
        if self.error:
            return types.SimpleNamespace(returncode=1, stdout="", stderr=self.error)
        out = self.answer(cmd)
        return types.SimpleNamespace(returncode=0, stdout=out + "\n", stderr="")

    def answer(self, cmd):
        if "JavaScript" in cmd:
            return json.dumps([[i, "", t, a, "", "Album", 200.5]
                               for i, (t, a) in self.library.items()])
        code, args = cmd[2], cmd[3:]
        if "on run argv" in code:
            self.begin(self.library[args[0]][0])
            return ""
        words = code.removeprefix('tell application "Music" to ')
        if words == "pause":
            self.pause()
        elif words == "play":
            self.playing, self.since = True, self.clock.now
            self.log.append(("resume", self.now))
        elif words == "get duration of current track":
            return ("%.1f" % self.length).replace(".", ",")  # as with Finnish settings
        elif words == "get player position":
            return ("%.3f" % self.position()).replace(".", ",")
        elif words.startswith("set player position to "):
            self.at, self.since = float(int(words.split()[-1])), self.clock.now
            self.log.append(("seek", self.at))
        elif words == "get name of current track":
            return self.now
        elif words == "get player state":
            return "playing" if self.playing else "paused"
        elif words == "get version":
            return self.version
        else:
            raise AssertionError("unknown command: " + words)
        return ""

    def open_curtain(self, cmd, **options):
        self.curtain_up = not self.curtain_error
        self.log.append(("curtain up", cmd[-2]))
        music, until = self, self.clock.now + 30
        if self.curtain_up:
            timer = self.clock.threading().Timer(30, music.lift, ("by itself",))
            timer.start()

        class Process:
            stderr = types.SimpleNamespace(read=lambda: music.curtain_error.encode())

            def poll(self):
                return 1 if music.curtain_error or music.clock.now >= until else None

            def terminate(self):
                if music.curtain_up:
                    timer.cancel()
                    music.lift("game")
        return Process()

    def lift(self, by):
        self.curtain_up = False
        self.log.append(("curtain down", by))

    # --- the functions of applemusic-mcp that the game uses

    def ui_search_catalog(self, query):
        self.clock.sleep(1.5)
        self.log.append(("search", query))
        self.hovered = None
        if self.search_problem:
            return False, [], self.search_problem
        self.rows = self.find(query)
        return True, self.parsed(), ""

    def find(self, query):
        if query in self.catalogue:
            return list(self.catalogue[query])
        for s in self.g.SONGS.values():
            title = self.g.plain_title(s["title"])
            if s["genre"] == self.g.FILM:
                if query.startswith(self.g.Clicker.typeable(s["artist"] + " " + s["track"])):
                    piece = s["track"] + " (From \"%s\")" % s["title"]
                    return [(s["track"], "Song", "Karaoke Kings"),
                            (piece, "Song", "Berliner Philharmoniker"),
                            (piece, "Song", s["artist"])] if s["id"] not in self.missing else []
                continue
            if self.g.Clicker.typeable(s["artist"] + " " + title) == query:
                break
            if s["kids"] and self.g.Clicker.typeable(title + " lastenlaulu") == query:
                return [(s["title"], "Song", "Karaoke Kings")] + [
                    (s["title"], "Song", a) for a in self.other_singers]
        else:
            raise AssertionError("nobody would search for: " + query)
        if s["id"] in self.missing:
            return [(s["title"], "Song", "Karaoke Kings")]
        if s["genre"] == "classical":
            work = s["title"].split(": ")[-1]
            return [(work + " in C Minor, Op. 1", "Song", "Berliner Philharmoniker")]
        return [(s["title"] + " (Live)", "Song", s["artist"]), (s["title"], "Album", s["artist"]),
                (s["title"], "Song", s["artist"])]

    def parsed(self):
        if self.cards:  # as the package reads Music 1.7's cards, lyrics and all
            return [{"name": n, "type": kind, "artist": artist + ", Lyrics: “%s”" % n,
                     "index": i, "id": str(1000 + i)} for i, (n, kind, artist) in enumerate(self.rows, 1)]
        return [{"name": n, "type": "%s\u2004·\u2004%s" % (kind, artist), "artist": "",
                 "index": i} for i, (n, kind, artist) in enumerate(self.rows, 1)]

    def _play_search_card(self, card):
        """Pressed by its id: no mouse, no place on the screen."""
        self.log.append(("press card", card["id"]))
        name = self.rows[int(card["id"]) - 1001][0]
        if name not in self.unplayable:
            self.begin(name)
        return True, "Playing: " + name

    def _wait_for_top_results(self, timeout=5.0):
        if self.moving:
            self.rows = self.moving.pop(0)
        return True, "raw"

    def _parse_top_results(self, raw):
        return self.parsed()

    def _ensure_music_frontmost(self):
        self.front, self.visible = "Music", True
        return True

    def row_at(self, y):
        return round(y / 100)

    def _hover_with_nudge(self, x, y):
        self.hovered = self.row_at(y)
        return True

    def _jxa_mouse_click(self, x, y):
        return self.press(x == 100, y)

    def _jxa_mouse_double_click(self, x, y):
        return self.press(True, y)

    def press(self, plays, y):
        if self.dead_clicks:
            self.dead_clicks -= 1
        elif plays and self.front == "Music" and self.row_at(y) <= len(self.rows):
            name = self.rows[self.row_at(y) - 1][0]
            if name not in self.unplayable:
                self.begin(name)
        return True

    def run_applescript(self, code):
        if "whose frontmost is true" in code:
            return True, self.front + "\n"
        if "set frontmost" in code:
            self.front = code.split('"')[-2]
            self.log.append(("front", self.front))
            return True, ""
        if "set visible of process" in code:
            self.visible = False
            self.log.append(("hide", None))
            return True, ""
        if self.cards:  # Music 1.7 has no such rows: the old way finds nothing
            return True, "NOT_FOUND\n"
        number = int(re.search(r"if idx is (\d+) then", code)[1])
        if number > len(self.rows):
            return True, "NOT_FOUND"
        button = "checkbox 1 of e" in code
        if button and (self.no_buttons or self.hovered != number):
            return True, "NOT_FOUND"
        name, kind, artist = self.rows[number - 1]
        text = "%s, %s · %s" % (name, kind, artist) if self.new_macos else name
        return True, "%d|%d|%s\n" % (100 if button else 300, number * 100, text)


class FakeDatabase:
    """MusicBrainz and ListenBrainz: answers build_songs.py's requests."""

    def __init__(self, artists):
        self.artists = artists   # name -> {country, begin, songs: {title: (year, listeners)}}
        self.busy = []           # status codes to answer first
        self.asked = []

    def answer(self, url, body):
        from urllib.parse import parse_qs, urlparse
        self.asked.append(url)
        if self.busy:
            return self.busy.pop(0), b"busy", "1"
        parts = urlparse(url)
        query = parse_qs(parts.query).get("query", [""])[0]
        if "popularity/top-recordings" in url:
            who = self.artists[parts.path.split("/")[-1].removeprefix("id ")
                               .replace("%20", " ").removeprefix("id ")]
            out = [{"recording_name": t, "total_user_count": n}
                   for t, (y, n) in who["songs"].items()]
        elif "popularity/artist" in url:
            out = [{"artist_mbid": i, "total_user_count": self.artists[i[3:]].get("fans", 1)}
                   for i in body["artist_mbids"]]
        elif parts.path.endswith("/artist"):
            want = re.search(r'artist:"(.*?)" OR', query)[1]
            out = {"artists": [{"id": "id " + n, "name": a.get("name", n), "country": a["country"],
                                "type": a.get("type", "Group"),
                                "life-span": {"begin": a.get("begin")}}
                               for n, a in self.artists.items()
                               if a.get("name", n).casefold() == want.casefold()]}
        else:
            who = self.artists[re.search(r"arid:id (.*?) AND", query)[1]]
            titles = re.findall(r'recording:"(.*?)"', query)
            found = [{"title": t, "first-release-date": "%s-05-01" % y if y else ""}
                     for t, (y, n) in who["songs"].items() if t in titles]
            out = {"count": len(found), "recordings": found}
        return 200, json.dumps(out).encode(), None


SONG_KEYS = ("id", "artist", "title", "year", "genre")


class Case(unittest.TestCase):
    """A test with its own copy of the game, in its own folder, with its own clock."""
    files = {}          # json files that are there before the game starts
    clicking = False    # may the game click in Music?

    def setUp(self):
        own = tempfile.mkdtemp(prefix="songster")
        self.addCleanup(shutil.rmtree, own, True)
        self.folder = os.path.join(own, "game")
        os.mkdir(self.folder)
        self.start_program()

    def start_program(self, files=None):
        """Also used to restart the game: the folder, and so the saved files, stay."""
        for name, value in (self.files if files is None else files).items():
            self.write(name, value)
        self.g = load("songster", self.folder)
        self.clock = getattr(self, "clock", None) or Clock()
        self.music = FakeMusic(self.g, self.clock)
        self.g.time, self.g.threading = self.clock, self.clock.threading()
        self.g.RNG = random.Random(self.id())  # the same luck every time
        real = self.g.subprocess
        self.g.subprocess = types.SimpleNamespace(
            run=self.music.run, Popen=self.music.open_curtain, PIPE=real.PIPE,
            DEVNULL=real.DEVNULL, TimeoutExpired=real.TimeoutExpired)
        self.g.MAIL["it"] = lambda *a: False  # tests never open the real email program
        self.g.PLAYER = self.g.Player(self.g.MusicApp())  # the stand-in Music, also on Windows
        self.player = self.g.PLAYER
        if self.clicking:
            clicker = self.g.Clicker.__new__(self.g.Clicker)
            clicker.app, clicker.label = self.music, ("", "")
            self.player.clicker = clicker

    def path(self, name):
        """The players' files are in data/ (3.0.0 on); Songster's own beside songster.py."""
        if name.split("/")[0] in DATA_NAMES:
            return os.path.join(self.folder, "data", name)
        if name in ("songs.json", "facts.json", "build_cache.json", "songs.csv"):
            return os.path.join(self.folder, "songs", name)  # the song lists (3.1.0 on)
        if name in ("songster_report.py", "update_songster.py", "start_songster.py"):
            return os.path.join(self.folder, "tools", name)  # what players use (3.1.0 on)
        if name == "wiki_texts.json":
            return os.path.join(self.folder, "dev", name)
        return os.path.join(self.folder, name)

    def write(self, name, value):
        os.makedirs(os.path.dirname(self.path(name)), exist_ok=True)
        with open(self.path(name), "w", encoding="utf-8") as f:
            json.dump(value, f)

    def read(self, name):
        with open(self.path(name), encoding="utf-8") as f:
            return json.load(f) if name.endswith(".json") else f.read()

    def settings(self, *teams, **changes):
        g = self.g
        return dict({"teams": list(teams) or ["Aino", "Mikko"], "goal": 5, "game": "lightning",
                     "finnish": 30, "sound": False, "level": "normal", "rising": "", "phones": "passed", "naming": "lenient",
                     "turn": 120, "steal": 15, "start": "beginning", "screens": 2,
                     "history": "never", "tokens": 0, "cards": 0,
                     "order": "listed", "equal": False, "genres": dict(g.GENRES),
                     "eras": {e[0]: e[3] for e in g.ERAS}}, **changes)

    def silent_player(self):
        """Every song can be played, and nothing really plays: for tests of the rules."""
        self.player.can_play = lambda song_id: True

    def refuses(self, text, call, *args, **kw):
        with self.assertRaisesRegex(self.g.Oops, text):
            call(*args, **kw)

    def obey(self):
        """Do what the background thread would do."""
        while not self.player.commands.empty():
            self.player.obey(self.player.commands.get())


class ServerCase(Case):
    """The real web server on a free port, with the real clock."""
    one_link = None  # a test with thousands of requests sets this to []: they share a connection,
    #                  because Windows keeps the port of each closed one for a minute or two

    def setUp(self):
        super().setUp()
        self.g.time, self.g.threading = real_time, threading
        self.g.KEY = "abc234"
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), self.g.Handler)
        self.server.daemon_threads = True
        thread = threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def ask(self, path, body=None, key=None, host="localhost", headers=None, raw=None):
        """(status, answer). A phone has the key and calls this Mac by its address."""
        link = self.one_link[0] if self.one_link else \
            HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        if self.one_link == []:
            self.one_link.append(link)
            self.addCleanup(link.close)
        head = {"Host": host + ":8766"}
        if key:
            head.update({"X-Key": key, "Host": "192.168.1.5:8766"})
        data = raw
        if body is not None:
            data = json.dumps(body).encode()
        if data is not None:
            head["Content-Type"] = "application/json"
        link.request("GET" if data is None else "POST", path, data, dict(head, **(headers or {})))
        answer = link.getresponse()
        text = answer.read().decode()
        if not self.one_link:
            link.close()
        try:
            return answer.status, json.loads(text)
        except ValueError:
            return answer.status, text

    def phone(self, path, body=None):
        return self.ask(path, body, key="abc234")
