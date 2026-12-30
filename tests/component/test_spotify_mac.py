"""Spotify on a Mac: found by reading its window, played by its id, checked by its id."""
import os
import sys
import tempfile
import shutil
import unittest
import urllib.parse

from helpers import Case, ServerCase

BUTTON, LINK = 50000, 50005  # as spotify_rows() reads them
TRACK = "https://xpui.app.spotify.com/track/"


class FakeSpotify:
    """Spotify's Mac app: its script commands, and its window as macOS accessibility reads it."""

    def __init__(self, clock):
        self.clock, self.catalogue, self.names = clock, {}, {}
        self.query, self.old, self.stale, self.reads = "", [], 0, 0
        self.id, self.playing, self.at, self.since = "", False, 0.0, 0.0
        self.misroute, self.log, self.hidden, self.trust = {}, [], False, True
        self.readable, self.starts, self.quits = True, 0, 0  # started with the reader's options?
        self.partly = ""  # the options that a Spotify started otherwise has

    def command(self, pid):
        options = " --force-renderer-accessibility --disable-backgrounding-occluded-windows " \
                  "--disable-renderer-backgrounding --disable-background-timer-throttling"
        return "/Applications/Spotify.app/Contents/MacOS/Spotify" + (
            options if self.readable else self.partly)

    def start(self):
        self.readable, self.starts = True, self.starts + 1

    def songs(self, query, *rows):
        """rows: (id, name, artist). What a search for this shows, as Spotify is asked it."""
        import re
        query = " ".join(re.findall(r"[^\W_]+", re.sub(r"['’]", "", query)))
        self.catalogue[query] = list(rows)
        for tid, name, artist in rows:
            self.names[tid] = name

    def position(self):
        return self.at + (self.clock.now - self.since if self.playing else 0)

    def run(self, code, timeout=20):
        if code.startswith('open location "spotify:search:'):
            self.old = self.rows(self.query)
            self.query = urllib.parse.unquote(code.split("spotify:search:")[1].rstrip('"'))
            self.reads = 0
            self.log.append(("search", self.query))
            return ""
        if "System Events" in code:
            self.hidden = True
            return ""
        words = code.removeprefix('tell application "Spotify" to ')
        if words == "activate":
            return ""
        if words == "quit":
            self.quits += 1
            return ""
        if words.startswith('play track "spotify:track:'):
            tid = words.split("spotify:track:")[1].rstrip('"')
            self.id = self.misroute.get(tid, tid)
            self.playing, self.at, self.since = True, 0.0, self.clock.now
            self.log.append(("play", self.id))
            return ""
        answers = {"get version": "1.3.14.3042", "get name of current track": self.names.get(self.id, ""),
                   "get id of current track": "spotify:track:" + self.id,
                   "get player state as text": "playing" if self.playing else "paused",
                   "get player position": "%.3f" % self.position(),
                   "get duration of current track": "200000"}
        if words in answers:
            return answers[words]
        if words == "pause":
            self.at, self.playing = self.position(), False
            return ""
        if words == "play":
            self.playing, self.since = True, self.clock.now
            return ""
        if words.startswith("set player position to "):
            self.at, self.since = float(words.split()[-1]), self.clock.now
            return ""
        raise AssertionError("unknown: " + code)

    def rows(self, query):
        out = []
        for tid, name, artist in self.catalogue.get(query, []):
            out += [(BUTTON, "Play " + name, "", None), (LINK, name, TRACK + tid, None),
                    (LINK, artist, "https://xpui.app.spotify.com/artist/x", None), (0, "Song", "", None)]
        return out

    def items(self, pid, limit=6000, seconds=3.0):
        """The player bar first, then the results; the last search's for a moment."""
        if not self.readable:  # without the option: only the window's frame
            return [(0, "", "", None)] * 17
        self.reads += 1
        bar = [(BUTTON, "Mute", "", None), (LINK, self.names.get(self.id, "x"), TRACK + (self.id or "none"), None)]
        page = [(0, "", "", None)] * 120                            # the rest of the page
        return bar + (self.old if self.reads <= self.stale else self.rows(self.query)) + page

    def trusted(self):
        return self.trust


class MacSpotify(Case):
    def setUp(self):
        super().setUp()
        self.spotify = FakeSpotify(self.clock)
        self.app = self.g.MacSpotifyApp(run=self.spotify.run, reader=self.spotify,
                                        installed=lambda: True, pid=lambda: 4242,
                                        command=self.spotify.command, start=self.spotify.start)
        self.g.PLAYER = self.player = self.g.Player(self.app)
        self.player.clicker = self.app.searcher()

    def song_and_query(self):
        self.g.GAME = self.g.Game.new(self.settings(sound=True, finnish=0, genres={"rock": 1}))
        song = self.g.GAME.d["song"]
        return song, song["artist"] + " " + self.g.plain_title(song["title"])

    def start(self, song):
        self.player.start(song, self.g.GAME.d["settings"])
        while not self.player.commands.empty():
            self.player.obey(self.player.commands.get())

    def test_found_by_reading_the_window_and_played_by_its_id(self):
        song, query = self.song_and_query()
        self.spotify.songs(query, ("cover1", song["title"], "Karaoke Kings"),
                           ("right1", song["title"], song["artist"]))
        self.start(song)
        self.assertEqual(self.spotify.id, "right1")
        self.assertEqual(self.player.loaded, song["id"])
        self.assertEqual(self.player.state, "playing")
        self.assertEqual(self.player.clicker.label, (song["title"], song["artist"]))

    def test_the_player_bar_is_no_result(self):
        """The bar at the bottom shows what plays now: a "Mute" button and its song's link."""
        song, query = self.song_and_query()
        self.spotify.songs("before", ("playing0", song["title"], song["artist"]))
        self.spotify.id = "playing0"
        self.spotify.songs(query, ("right1", song["title"], song["artist"]))
        self.start(song)
        self.assertEqual(self.spotify.id, "right1")

    def test_the_last_searchs_results_are_waited_out(self):
        """Spotify shows the last search's songs for a moment under the new search."""
        first, query = self.song_and_query()
        self.spotify.songs(query, ("first1", first["title"], first["artist"]))
        self.start(first)
        self.g.GAME.next_song() if hasattr(self.g.GAME, "next_song") else None
        song = self.g.GAME.d["song"]
        query2 = song["artist"] + " " + self.g.plain_title(song["title"])
        self.spotify.songs(query2, ("second1", song["title"], song["artist"]))
        self.spotify.stale = 3
        self.start(song)
        self.assertEqual(self.spotify.id, "second1")

    def test_a_first_search_that_comes_up_empty_is_opened_again(self):
        """The first search after Spotify starts can show no songs for a while."""
        song, query = self.song_and_query()
        self.spotify.songs(query, ("right1", song["title"], song["artist"]))
        real = self.spotify.rows
        self.spotify.rows = lambda q: [] if self.spotify.log.count(("search", self.g.search_words(query))) < 2 else real(q)
        self.start(song)
        self.assertEqual(self.spotify.id, "right1")
        self.assertEqual(self.spotify.log.count(("search", self.g.search_words(query))), 2)
        self.assertIn("none yet in", self.read("game_log.txt"))

    def test_a_song_that_isnt_there_is_searched_twice_then_missing(self):
        song, query = self.song_and_query()
        self.spotify.songs(query)
        self.start(song)
        self.assertEqual(self.spotify.log.count(("search", self.g.search_words(query))), 2)
        self.assertIn("none in a window of", self.read("game_log.txt"))

    def test_another_song_starting_is_noticed(self):
        song, query = self.song_and_query()
        self.spotify.songs(query, ("right1", song["title"], song["artist"]),
                           ("right2", song["title"], song["artist"]))
        self.spotify.names["elsewhere"] = song["title"]   # same name, another recording
        self.spotify.misroute = {"right1": "elsewhere"}
        self.start(song)
        self.assertEqual(self.spotify.id, "right2")
        self.assertIn("Another song started", self.read("game_log.txt"))

    def test_spotify_without_the_option_is_started_again_once(self):
        """Spotify shows its page to a reader only when started with the Chrome option."""
        song, query = self.song_and_query()
        self.spotify.songs(query, ("right1", song["title"], song["artist"]))
        self.spotify.readable = False
        self.start(song)
        self.assertEqual((self.spotify.quits, self.spotify.starts), (1, 1))
        self.assertEqual(self.spotify.id, "right1")
        self.assertIn("started again, so that its results can be read", self.read("game_log.txt"))
        self.player.start(song, self.g.GAME.d["settings"])           # the next search: as it is
        while not self.player.commands.empty():
            self.player.obey(self.player.commands.get())
        self.assertEqual((self.spotify.quits, self.spotify.starts), (1, 1))

    def test_the_reading_option_alone_isnt_enough(self):
        """Under the game's cover a Spotify with only the reading option drew no results."""
        song, query = self.song_and_query()
        self.spotify.songs(query, ("right1", song["title"], song["artist"]))
        self.spotify.readable, self.spotify.partly = False, " --force-renderer-accessibility"
        self.start(song)
        self.assertEqual((self.spotify.quits, self.spotify.starts, self.spotify.id), (1, 1, "right1"))

    def test_a_spotify_that_never_shows_its_page_is_told(self):
        self.spotify.start = lambda: None                            # it doesn't come up
        self.app.start = self.spotify.start
        self.player.clicker = self.app.searcher()
        song, query = self.song_and_query()
        self.spotify.readable = False
        self.start(song)
        self.assertIn("Spotify didn't start", self.read("game_log.txt"))

    def test_only_words_go_to_spotifys_search(self):
        """It's My Life: the apostrophe left the search unopened on a real Mac."""
        w = self.g.search_words
        self.assertEqual(w("Bon Jovi It's My Life"), "Bon Jovi Its My Life")
        self.assertEqual(w("AC/DC Back In Black"), "AC DC Back In Black")
        self.assertEqual(w("Käärijä Cha Cha Cha"), "Käärijä Cha Cha Cha")
        self.assertEqual(w('Guns N\' Roses "Patience" (Live)'), "Guns N Roses Patience Live")
        self.spotify.songs("x", ("t", "x", "y"))
        self.app.searcher().screen.open("Bon Jovi It's My Life")
        self.assertEqual(self.spotify.query, "Bon Jovi Its My Life")

    def test_milliseconds_and_jumps(self):
        self.spotify.songs("q", ("t1", "Song", "Band"))
        self.app.play_id("t1")
        self.assertEqual(self.app.duration(), 200.0)                  # Spotify tells ms
        self.clock.sleep(10)
        self.assertAlmostEqual(self.app.position(), 10.0)
        self.app.seek(60)
        self.assertAlmostEqual(self.app.position(), 60.0)
        self.app.pause()
        self.assertFalse(self.app.is_playing())
        self.assertEqual((self.app.now_playing(), self.app.track_id()), ("Song", "t1"))

    def test_what_stops_sound_is_told(self):
        missing = self.g.MacSpotifyApp(run=self.spotify.run, installed=lambda: False, pid=lambda: None)
        self.assertIn("isn't installed", missing.problem())
        self.assertEqual(missing.trouble()["link"], "https://www.spotify.com/download/mac/")
        closed = self.g.MacSpotifyApp(run=self.spotify.run, installed=lambda: True, pid=lambda: None)
        self.assertEqual((closed.trouble()["text"], closed.trouble()["stops"]),
                         ("Spotify isn't open. Open it and sign in.", True))
        self.assertIsNone(self.app.trouble())

    def test_reading_the_window_needs_the_permission(self):
        self.spotify.trust = False
        with self.assertRaisesRegex(RuntimeError, "Accessibility"):
            self.app.searcher()

    def test_this_mac_is_tested(self):
        from unittest import mock
        with mock.patch.object(self.g.sys, "platform", "darwin"), \
                mock.patch.object(self.g.platform, "mac_ver", lambda: ("26.6.2", ("", "", ""), "")):
            self.assertEqual(self.g.compatibility(self.app),
                             (True, "Tested on macOS 26.6 with Spotify 1.3."))

    def test_compatibility_has_its_own_list(self):
        from unittest import mock
        with mock.patch.object(self.g.sys, "platform", "darwin"), \
                mock.patch.object(self.g.platform, "mac_ver", lambda: ("26.7.1", ("", "", ""), "")):
            ok, text = self.g.compatibility(self.app)
            self.assertIsNone(ok)
            self.assertIn("macOS 26.7 with Spotify 1.3 hasn't been tested yet", text)
            self.assertIn("mac_check.py --spotify", text)
            with mock.patch.object(self.g, "TESTED_SPOTIFY_MAC", [("26.7", "1.3")]):
                self.assertTrue(self.g.compatibility(self.app)[0])


@unittest.skipUnless(sys.platform == "darwin", "Music and Spotify side by side are on a Mac")
class Choosing(ServerCase):
    """On a Mac with Spotify, the start page chooses between Music and Spotify."""

    def setUp(self):
        super().setUp()
        self.silent_player()
        self.place = tempfile.mkdtemp(prefix="Spotify.app")
        self.addCleanup(shutil.rmtree, self.place, True)
        self.g.SPOTIFY_MAC = (self.place,)                       # "installed"
        self.spotify = FakeSpotify(self.clock)
        self.g.osa = self.spotify.run

    def apps(self):
        return self.ask("/api/state")[1]["setup"]["apps"]

    def test_both_are_offered_and_the_choice_is_kept(self):
        self.assertEqual(self.apps(), ["Music", "Spotify"])
        self.assertEqual(self.ask("/api/sound_app", {"app": "Spotify"})[0], 200)
        self.assertEqual(self.g.PLAYER.app.name, "Spotify")
        self.assertEqual(self.read("sound_app.json"), {"app": "Spotify"})
        self.assertEqual(self.g.player_app().name, "Spotify")       # also after a restart
        self.ask("/api/sound_app", {"app": "Music"})
        self.assertEqual(self.g.PLAYER.app.name, "Music")

    def test_without_spotify_only_music(self):
        self.g.SPOTIFY_MAC = (os.path.join(self.place, "none"),)
        self.assertEqual(self.apps(), ["Music"])
        self.assertEqual(self.ask("/api/sound_app", {"app": "Spotify"})[0], 400)
        self.write("sound_app.json", {"app": "Spotify"})
        self.assertEqual(self.g.player_app().name, "Music")          # it was uninstalled

    def test_not_in_the_middle_of_a_game_and_not_from_a_phone(self):
        self.ask("/api/new", self.settings("Aino", "Mikko"))
        code, answer = self.ask("/api/sound_app", {"app": "Spotify"})
        self.assertEqual(code, 400)
        self.assertIn("Finish or end the game first", answer["error"])
        self.assertEqual(self.phone("/api/sound_app", {"app": "Spotify"})[0], 403)
