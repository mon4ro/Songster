"""Sound on Windows: choosing and starting songs in a stand-in Spotify app."""
import contextlib
import importlib.util
import io
import os
import sys
import types
from unittest import mock

from helpers import ROOT, Case

GROUP, TEXT, CELL = 50026, 50020, 50029
SITE = "https://xpui.app.spotify.com"


class FakeSpotify:
    """Spotify's window and Windows' media controls. The page has the same things in the same
    order as the real one, in Finnish: only a row's own Play button starts its song."""

    def __init__(self, game, clock):
        self.g, self.clock = game, clock
        self.catalogue = {}       # query -> rows (title, artists, kind); others are made up
        self.missing = set()      # ids of songs that Spotify doesn't have
        self.unplayable = set()   # titles that never start
        self.query, self.old, self.opened = "", [], 0.0
        self.slow = 0.0           # how long the last search's rows stay after a new search
        self.closed = self.stale = False
        self.searched = False     # is a search open after the last song started?
        self.hides = None         # before a search the page can be read only from this row on
        self.now, self.playing, self.length = None, False, 200.0
        self.at, self.since = 0.0, 0.0
        self.tells_late = 0.0     # Windows hears of a jump this much later
        self.pending = None
        self.log = []

    # --- the window (SpotifyScreen)

    def open(self, query):
        self.old = self.rows() if self.query else []
        self.query, self.opened, self.searched = query, self.clock.now, True
        self.log.append(("search", query))

    def rows(self):
        if self.clock.now - self.opened < self.slow:
            return self.old
        if self.query in self.catalogue:
            return self.catalogue[self.query]
        for s in self.g.SONGS.values():
            if s["artist"] + " " + self.g.plain_title(s["title"]) == self.query:
                if s["id"] in self.missing:
                    return []
                return [(s["title"] + " - Live", [s["artist"]], "Kappale"),
                        (s["title"], ["Karaoke Kings"], "Kappale"),
                        (s["title"], [s["artist"]], "Musiikkivideo"),
                        (s["title"], [s["artist"]], "Kappale")]
        return []

    def items(self):
        if self.closed:
            return []
        out = [(50000, "Koti", "", None), (50000, "Toista Coldplay", "", ("list", "Coldplay")),
               (GROUP, "Hae kohdetta %s | Spotify" % self.query.replace(" ", "+"), "", None)]
        rows = self.rows()
        if self.hides is not None and not self.searched:
            rows = rows[self.hides:]
        for n, (title, artists, kind) in enumerate(rows):
            if n == 0:  # the top result, without a Play button of its own name
                out += [(LINK, title, SITE + "/track/top", None),
                        (LINK, artists[0], SITE + "/artist/top", None)]
            out += [(CELL, title, "", None), (GROUP, title, "", None),
                    (50000, "Toista " + title, "", ("song", title, artists, kind)),
                    (LINK, title, "%s/track/%d%s%s" % (SITE, n, kind[0], title), None)]
            out += [(LINK, a, SITE + "/artist/" + str(k), None) for k, a in enumerate(artists)]
            out += [(CELL, "%s Lisää vaihtoehtoja kohteelle %s" % (kind, title), "", None),
                    (50000, "Lisää vaihtoehtoja kohteelle " + title, "", ("menu", title))]
        out += [(50000, "Toista Hitit", "", ("list", "Hitit")),
                (LINK, "Hitit", SITE + "/playlist/1", None),
                # What plays now, at the side: the button beside it isn't Play.
                (50000, "Lisää vaihtoehtoja kohteelle Hai", "", ("menu", "Hai")),
                (LINK, "Hai", SITE + "/track/now", None), (LINK, "Joku", SITE + "/artist/9", None)]
        return out

    def press(self, thing):
        if self.stale:
            raise RuntimeError("The search results changed.")
        self.log.append(("press",) + thing)
        self.searched = False
        assert thing[0] == "song", thing
        if thing[1] not in self.unplayable:
            if self.now != thing[1]:
                self.at = 0.0
            self.now, self.playing, self.since = thing[1], True, self.clock.now

    def hide(self):
        self.log.append(("hide",))

    def front(self):
        return 77

    def bring(self, window):
        self.log.append(("front", window))

    # --- the media controls (SpotifyMedia)

    def state(self):
        if self.now is None:
            return None
        if self.pending and self.clock.now >= self.pending[0]:
            self.at, self.since, self.pending = self.pending[1], self.pending[0], None
        return {"title": self.now, "artist": "", "playing": self.playing, "position": self.at,
                "length": self.length, "age": self.clock.now - self.since}

    def command(self, name, *args):
        if self.now is None:
            return False
        self.log.append((name,) + args)
        now = self.state()
        if name == "change_playback_position":
            self.pending = (self.clock.now + self.tells_late, args[0] / 10_000_000)
            return True
        if now["playing"]:
            self.at += now["age"]
        self.since, self.playing = self.clock.now, name == "play"
        return True


LINK = 50005


class SpotifySound(Case):
    def setUp(self):
        super().setUp()
        self.spotify = FakeSpotify(self.g, self.clock)
        self.windows, self.installed = [(1, "Spotify Premium", True)], True
        self.app = self.g.SpotifyApp(self.spotify, lambda: self.windows, lambda: self.installed)
        self.player = self.g.PLAYER = self.g.Player(self.app)
        self.searcher = self.player.clicker = self.g.SpotifySearcher(self.spotify)

    def begin(self, **changes):
        self.g.GAME = self.g.Game.new(self.settings(sound=True, genres={"rock": 1, "pop": 1},
                                                    **changes))
        self.player.start(self.song, self.g.GAME.d["settings"])
        self.obey()

    @property
    def song(self):
        return self.g.GAME.d["song"]

    def rows(self, *rows):
        """What the game reads from a page with these rows."""
        self.spotify.catalogue["x"] = list(rows)
        self.spotify.query = "x"
        return self.g.spotify_rows(self.spotify.items())

    def a_song(self, artist, title):
        return {"id": artist + title, "artist": artist, "title": title, "genre": "pop",
                "year": 2000, "also_artists": [], "also_titles": [], "kids": False}

    def presses(self):
        return [entry[1:] for entry in self.spotify.log if entry[0] == "press"]


class Results(SpotifySound):
    def test_only_songs_with_their_own_play_button(self):
        rows = self.rows(("Under Pressure", ["Queen", "David Bowie"], "Kappale"),
                         ("Halo", ["Beyoncé"], "Kappale"))
        self.assertEqual([(r["name"], r["artist"], r["press"][0]) for r in rows],
                         [("Under Pressure", "Queen, David Bowie", "song"),
                          ("Halo", "Beyoncé", "song")])

    def test_a_video_comes_last(self):
        rows = self.rows(("Halo", ["Beyoncé"], "Musiikkivideo"), ("Halo", ["Beyoncé"], "Kappale"))
        self.assertEqual([r["press"][3] for r in rows], ["Kappale", "Musiikkivideo"])

    def test_a_song_about_a_video_is_not_a_video(self):
        rows = self.rows(("Video Killed the Radio Star", ["The Buggles"], "Kappale"))
        self.assertFalse(rows[0]["video"])

    def test_versions_after_a_dash(self):
        f = self.g.as_in_music
        self.assertEqual(f("Levels - Radio Edit"), "Levels (Radio Edit)")
        self.assertEqual(f("Under Pressure - Remastered 2011"), "Under Pressure (Remastered 2011)")
        self.assertEqual(f("Helsinki - Shangri-La"), "Helsinki - Shangri-La")

    def test_a_radio_edit_will_do_when_there_is_nothing_else(self):
        song = self.a_song("Avicii", "Levels")
        self.spotify.catalogue["Avicii Levels"] = [("Levels - Radio Edit", ["Avicii"], "Kappale")]
        self.assertEqual(self.searcher.find(song)[1], "")
        self.spotify.catalogue["Avicii Levels"].append(("Levels", ["Avicii"], "Kappale"))
        self.assertEqual([r["name"] for r in self.searcher.find(song)[0]], ["Levels"])

    def test_an_empty_page(self):
        self.assertEqual(self.g.spotify_rows([]), [])


class Playing(SpotifySound):
    def test_the_right_song_starts_and_then_the_clock(self):
        for _ in range(25):
            self.begin()
            self.assertEqual(self.player.state, "playing", self.player.message)
            self.assertEqual(self.presses()[-1],
                             ("song", self.song["title"], [self.song["artist"]], "Kappale"))
            self.assertAlmostEqual(self.g.GAME.view()["left"], 120, delta=1)

    def test_the_last_searchs_rows_are_not_mistaken_for_this_ones(self):
        self.begin()
        for self.spotify.slow in (1.0, 4.0):  # seen: over 2 s while a song plays
            self.test_the_right_song_starts_and_then_the_clock()
        self.assertEqual(self.g.MISSING, {})

    def test_an_old_page_that_was_read_only_in_part_before(self):
        """Seen with the real Spotify: read while its window is being minimised."""
        self.spotify.slow = 2.0
        self.begin()
        for self.spotify.hides in (1, 99):
            self.test_the_right_song_starts_and_then_the_clock()
        self.assertEqual(self.g.MISSING, {})

    def test_a_page_that_never_changes_is_not_a_missing_song(self):
        self.begin()
        self.spotify.slow = 60.0
        song = next(s for s in self.g.SONGS.values() if s["genre"] == "pop"
                    and s["id"] != self.song["id"])
        options, problem = self.searcher.find(song)
        self.assertEqual(options, [])
        self.assertIn("didn't show the results", problem)

    def test_a_missing_song_is_replaced(self):
        self.g.GAME = self.g.Game.new(self.settings(sound=True, genres={"rock": 1}))
        gone = self.song["id"]
        self.spotify.missing.add(gone)
        self.player.start(self.song, self.g.GAME.d["settings"])
        self.obey()
        self.assertNotEqual(self.song["id"], gone)
        self.assertEqual(self.player.state, "playing")
        self.assertIn(gone, self.g.MISSING)

    def test_a_closed_spotify_is_not_a_missing_song(self):
        self.spotify.closed = True
        options, problem = self.searcher.find(self.a_song("a-ha", "Take On Me"))
        self.assertEqual(options, [])
        self.assertIn("Couldn't search in Spotify", problem)
        self.assertIn("open and signed in", problem)

    def test_results_that_changed_are_said(self):
        self.spotify.catalogue["a-ha Take On Me"] = [("Take On Me", ["a-ha"], "Kappale")]
        self.spotify.stale = True
        self.assertEqual(self.searcher.play(self.a_song("a-ha", "Take On Me")),
                         (True, "The search results changed."))

    def test_a_half_played_song_starts_from_the_beginning(self):
        self.spotify.catalogue["a-ha Take On Me"] = [("Take On Me", ["a-ha"], "Kappale")]
        self.spotify.now, self.spotify.at = "Take On Me", 90.0
        self.assertEqual(self.searcher.play(self.a_song("a-ha", "Take On Me")), (True, ""))
        self.assertLess(self.app.position(), 3)

    def test_the_song_is_stopped_before_spotify_goes_on_to_another(self):
        self.begin()
        self.clock.sleep(199)
        self.obey()
        self.assertFalse(self.spotify.playing)
        self.assertEqual(self.player.state, "paused")

    def test_a_jump_that_windows_hears_of_late(self):
        """Back to the start near the end: the old position would stop the song at once."""
        self.begin()
        self.spotify.tells_late = 0.7
        self.clock.sleep(180)
        self.player.obey(("move", 0))
        self.assertLess(self.app.position(), 3)
        self.clock.sleep(100)
        self.obey()
        self.assertTrue(self.spotify.playing)

    def test_an_old_position_is_counted_on_only_while_playing(self):
        self.spotify.now, self.spotify.at, self.spotify.since = "x", 30.0, self.clock.now
        self.clock.sleep(10)
        self.assertEqual(self.app.position(), 30)
        self.spotify.playing = True
        self.assertEqual(self.app.position(), 40)
        self.clock.sleep(500)
        self.assertEqual(self.app.position(), 200)
        self.spotify.since = 0.0  # Windows doesn't know since when
        self.assertEqual(self.app.position(), 30)

    def test_nothing_has_been_played_yet(self):
        self.app.pause()
        self.assertIsNone(self.app.position())
        self.assertIsNone(self.app.duration())
        self.assertFalse(self.app.is_playing())
        self.assertRaises(RuntimeError, self.app.now_playing)
        self.assertRaises(RuntimeError, self.app.resume)

    def test_the_start_page_speaks_of_spotify(self):
        self.assertEqual(self.g.setup_info()["app"], "Spotify")


class Status(SpotifySound):
    """What the start page tells about the Spotify app."""

    def setUp(self):
        super().setUp()
        self.app.problem = lambda: ""
        self.app.version = lambda: "1.3.14"

    def told(self):
        self.g.look_at_app()
        return (self.g.setup_info()["trouble"] or {}).get("text", "")

    def test_ready(self):
        self.assertEqual(self.told(), "")

    def test_not_installed(self):
        self.windows, self.installed = [], False
        self.assertIn("isn't installed. Install the desktop app", self.told())
        self.assertIn("spotify.com/download", self.g.setup_info()["trouble"]["link"])

    def test_closed_and_opened_again(self):
        self.windows = []
        self.g.COMPAT.update(ok=None, text="Open Spotify and sign in before the game starts.")
        rev = self.g.REV
        self.assertIn("isn't open", self.told())
        self.assertGreater(self.g.REV, rev)                       # the page hears of it
        self.assertEqual(self.g.setup_info()["compat"], "")       # not told twice
        self.windows = [(1, "a-ha - Take on Me", True)]
        with mock.patch.object(self.g.sys, "platform", "win32"):
            self.assertEqual(self.told(), "")
        self.assertTrue(self.g.COMPAT["ok"], self.g.COMPAT)       # its version is known now

    def test_hidden_beside_the_clock_is_open(self):
        self.windows = [(1, "", False)]
        self.assertEqual(self.told(), "")

    def test_a_free_account_is_warned_but_not_stopped(self):
        self.windows = [(1, "Spotify Free", True)]
        self.assertIn("needs Spotify Premium", self.told())
        self.g.start_game(self.settings(sound=True))
        self.windows = [(1, "a-ha - Take on Me", True)]           # a song hides the account
        self.assertIn("needs Spotify Premium", self.told())
        self.windows = [(1, "Spotify Premium", True)]
        self.assertEqual(self.told(), "")

    def test_an_unknown_account_is_not_guessed(self):
        self.windows = [(1, "Free - All Right Now", True)]
        self.assertEqual(self.told(), "")

    def test_no_game_with_sound_without_spotify(self):
        self.windows = []                                         # closed since the last look
        self.refuses("isn't open.*Titles shown", self.g.start_game, self.settings(sound=True))
        self.assertIsNone(self.g.GAME)
        self.g.start_game(self.settings(sound=False))
        self.assertIsNotNone(self.g.GAME)

    def test_nothing_changed_nothing_said(self):
        self.told()
        rev = self.g.REV
        self.told()
        self.assertEqual(self.g.REV, rev)

    def test_both_kinds_of_installing_are_found(self):
        for place, *folders in (("APPDATA", "Spotify"),
                                ("LOCALAPPDATA", "Microsoft", "WindowsApps")):
            with mock.patch.dict(os.environ, {"APPDATA": self.folder, "LOCALAPPDATA": self.folder}):
                self.assertFalse(self.g.spotify_installed())
                path = os.path.join(self.folder, *folders)
                os.makedirs(path)
                open(os.path.join(path, "Spotify.exe"), "w").close()
                self.assertTrue(self.g.spotify_installed(), place)
                os.remove(os.path.join(path, "Spotify.exe"))


class Cover(SpotifySound):
    def test_one_screen_is_covered_while_searching(self):
        log = self.spotify.log
        cover = types.SimpleNamespace(
            stdout=io.BytesIO(b"up\n"), terminate=lambda: log.append(("lifted",)))
        self.g.subprocess.Popen = lambda cmd, **kw: log.append(("covered", cmd[-2])) or cover
        self.begin(screens=1)
        self.assertEqual(self.player.state, "playing")
        did = [entry[0] for entry in log]
        self.assertEqual([d for d in did if d in ("covered", "search", "press", "hide", "front",
                                                  "lifted")],
                         ["covered", "search", "press", "hide", "front", "lifted"])
        self.assertIn(("front", 77), log)

    def test_the_covers_own_program_is_valid(self):
        compile(self.g.COVER, "cover", "exec")


class RealCheck(SpotifySound):
    """spotify_check.py, against the stand-in."""

    def run_check(self):
        spec = importlib.util.spec_from_file_location(
            "spotify_check", os.path.join(ROOT, "tools", "spotify_check.py"))
        check = importlib.util.module_from_spec(spec)
        with mock.patch.dict(sys.modules, {"songster": self.g}):
            spec.loader.exec_module(check)
        check.HERE, check.time = self.folder, self.clock
        self.app.problem = lambda: ""
        self.app.searcher = lambda: self.searcher
        self.app.version, self.g.TESTED_SPOTIFY = lambda: "1.3.14", []
        cover = types.SimpleNamespace(terminate=lambda: None, poll=lambda: None)
        self.g.subprocess.Popen = lambda *a, **kw: types.SimpleNamespace(
            stdout=io.BytesIO(b"up\n"), **vars(cover))
        for artist, title, *_ in check.SONGS:
            self.spotify.catalogue[artist + " " + title] = [(title, [artist], "Kappale")]
        out = io.StringIO()
        with contextlib.redirect_stdout(out), mock.patch.object(sys, "platform", "win32"), \
                mock.patch.object(sys, "argv", ["x", "--allow-playing"]), \
                self.assertRaises(SystemExit) as end:
            check.main()
        return end.exception.code, out.getvalue()

    def test_all_is_well(self):
        code, said = self.run_check()
        self.assertEqual(code, 0, said)
        self.assertIn("'1.3'", said)
        self.assertFalse(self.spotify.playing)

    def test_somebody_elses_music_is_left_alone(self):
        self.spotify.now, self.spotify.playing = "Hai", True
        code, said = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("something else is playing", said)
        self.assertEqual(self.spotify.log, [])

    def test_music_that_starts_in_the_middle_is_left_alone(self):
        def theirs():
            self.spotify.now, self.spotify.playing = "Hai", True
            self.spotify.log.clear()
        self.clock.threading().Timer(5, theirs).start()
        code, said = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("something else is playing", said)
        self.assertEqual((self.spotify.now, self.spotify.playing), ("Hai", True))
