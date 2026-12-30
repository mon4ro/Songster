"""From a drawn song to sound: library, searching, clicking, the clock, failures."""
from helpers import Case


class Sound(Case):
    clicking = True

    def begin(self, *teams, **changes):
        """Start a game and let the background thread do its work once."""
        self.g.GAME = self.g.Game.new(self.settings(*teams, sound=True, **changes))
        self.player.start(self.song, self.g.GAME.d["settings"])
        self.obey()

    @property
    def game(self):
        return self.g.GAME

    @property
    def song(self):
        return self.g.GAME.d["song"]

    def heard_right_song(self):
        last = self.music.songs_heard()[-1]
        want = (self.g.work_words(self.song)[1] if self.song["genre"] == "classical"
                else self.g.words(self.song["title"]))
        self.assertTrue(want <= self.g.words(last), (self.song["id"], last))
        self.assertTrue(self.music.playing)
        self.assertEqual(self.player.state, "playing")


class Clicking(Sound):
    def test_the_right_song_starts_and_then_the_clock(self):
        for _ in range(25):
            self.begin()
            self.heard_right_song()
            self.assertAlmostEqual(self.game.view()["left"], 120, delta=1)

    def test_new_macos_labels(self):
        self.music.new_macos = True
        self.begin()
        self.heard_right_song()

    def test_music_1_7_cards_are_pressed_by_their_id(self):
        """macOS 27: results are cards; no mouse, no place on the screen."""
        self.music.cards = True
        for _ in range(5):
            self.begin()
            self.heard_right_song()
        self.assertTrue(any(do == "press card" for do, _ in self.music.log))
        self.assertIsNone(self.music.hovered)
        self.assertEqual(self.player.clicker.label[1], self.song["artist"])  # no lyrics

    def test_a_card_that_does_not_start_is_reported(self):
        self.music.cards = True
        self.g.GAME = self.g.Game.new(self.settings(sound=True, finnish=0, genres={"rock": 1}))
        gone = self.song["title"]
        self.music.unplayable.add(gone)
        self.player.start(self.song, self.game.d["settings"])
        self.obey()
        self.assertIn("didn't start (Playing: %s; Music showed" % gone, self.read("game_log.txt"))

    def test_lyrics_are_not_part_of_the_artist(self):
        k = self.g.Clicker.kind_and_artist
        self.assertEqual(k({"type": "Song", "artist": "Bon Jovi, Lyrics: “It's my life”"}),
                         ("Song", "Bon Jovi"))
        self.assertEqual(k({"type": "Song", "artist": "Tyler, the Creator"}),
                         ("Song", "Tyler, the Creator"))
        self.assertEqual(k({"type": "Song\u2004·\u2004Rick Astley"}), ("Song", "Rick Astley"))

    def test_results_that_move_while_loading(self):
        """What we think happened to It's My Life: the rows shift before the click."""
        self.begin()
        rows = self.music.rows
        for shifts in ([rows[1:], rows], [[("New", "Song", "X")] + rows] * 3):
            self.music.moving = list(shifts)
            self.player.start(self.song, self.game.d["settings"])
            self.obey()
            self.heard_right_song()

    def test_a_row_that_moved_at_the_last_moment_is_not_clicked(self):
        self.begin()
        rows, real = self.music.rows, self.music._ensure_music_frontmost

        def late():
            self.music.rows = [("Wrong Song", "Song", "Somebody")] + rows
            return real()
        self.music._ensure_music_frontmost = late
        self.music.log.clear()
        self.player.clicker.play(self.song)
        self.assertNotIn("Wrong Song", self.music.songs_heard())

    def test_no_play_button_means_a_double_click(self):
        self.music.no_buttons = True
        self.begin()
        self.heard_right_song()

    def test_an_ignored_click_is_repeated(self):
        """And not with a live version, though that is in the results too."""
        for _ in range(8):
            self.music.dead_clicks = 1
            self.begin(finnish=0, genres={"rock": 1})
            self.assertEqual(self.music.now, self.song["title"])

    def test_middle_of_the_song(self):
        self.begin(start="middle")
        self.assertIn(("seek", 70.0), self.music.log)

    def test_joint_artists_are_learnt_from_the_label(self):
        self.g.GAME = self.g.Game.new(self.settings(sound=True, finnish=0, genres={"pop": 1}))
        s = self.song
        self.music.catalogue[self.g.Clicker.typeable(
            s["artist"] + " " + self.g.plain_title(s["title"]))] = [
                (s["title"], "Song", s["artist"] + " & Helmi Testaaja")]
        self.player.start(s, self.game.d["settings"])
        self.obey()
        self.assertIn("Helmi Testaaja", self.song["also_artists"])


class Around(Sound):
    """What happens before, after and beside the search."""

    def test_the_old_song_stops_before_the_search(self):
        self.begin()
        self.music.log.clear()
        self.player.start(self.song, self.game.d["settings"])
        self.obey()
        steps = [do for do, _ in self.music.log]
        self.assertLess(steps.index("pause"), steps.index("search"))

    def test_the_pages_hear_about_every_change(self):
        rev = self.g.REV
        self.player.set("searching")
        self.assertGreater(self.g.REV, rev)

    def test_what_plays_is_saved_with_the_clock(self):
        self.begin()
        self.assertEqual(self.read("game_save.json")["deadline"], self.game.d["deadline"])

    def test_the_clock_starts_only_once_and_only_when_guessing(self):
        self.begin()
        end = self.game.d["deadline"]
        self.clock.sleep(20)
        self.g.song_started(self.song["id"], 100)
        self.assertEqual(self.game.d["deadline"], end)
        self.game.lock({})
        self.assertEqual(self.game.d["phase"], "revealed")
        self.g.song_started(self.song["id"], 100)
        self.assertIsNone(self.game.d["deadline"])
        self.g.song_started("another song", 100)
        self.assertIsNone(self.game.d["deadline"])

    def test_a_break_after_the_answer(self):
        """No clock may start when the game goes on."""
        self.begin()
        self.game.lock({})
        self.game.freeze({})
        self.game.unfreeze({})
        self.assertIsNone(self.game.d["deadline"])

    def test_the_curtain_names_nobody_when_the_game_has_moved_on(self):
        self.begin("Aino", "Mikko")
        self.assertEqual(self.g.next_player({"id": "another"}), "Songster")
        self.g.GAME = None
        self.assertEqual(self.g.next_player({"id": "another"}), "Songster")

    def test_a_missing_song_of_an_ended_game_changes_nothing(self):
        self.begin()
        song = self.song["id"]
        self.g.replace_missing("another song", "not found")
        self.assertEqual(self.song["id"], song)
        self.g.GAME = None
        self.g.replace_missing(song, "not found")
        self.assertIsNone(self.g.GAME)
        self.assertEqual(set(self.g.MISSING), {song, "another song"})

    def test_play_does_nothing_before_a_song_is_ready(self):
        self.begin()
        self.player.loaded = None
        self.music.log.clear()
        self.player.obey(("resume",))
        self.player.obey(("move", 30))
        self.assertEqual(self.music.log, [])

    def test_the_curtain_is_up_before_music_comes_to_the_front(self):
        """macOS needs a moment to draw it."""
        self.begin(screens=1)
        times = {}
        real = self.music.ui_search_catalog

        def search(query):
            times["search"] = self.clock.now
            return real(query)
        self.music.ui_search_catalog = search
        up = self.g.subprocess.Popen

        def popen(*a, **k):
            times["curtain"] = self.clock.now
            return up(*a, **k)
        self.g.subprocess.Popen = popen
        self.player.start(self.song, self.game.d["settings"])
        self.obey()
        self.assertGreaterEqual(times["search"] - times["curtain"], 0.5)

    def test_waiting_for_results_to_settle(self):
        clicker, m = self.player.clicker, self.music
        a, b, c = ([(n, "Song", "X")] for n in "abc")
        m.rows, m.moving = a, [b, c, c, a]
        began = self.clock.now
        found = clicker.settled(m.parsed())
        self.assertEqual([r["name"] for r in found], ["c"])     # the same twice in a row
        self.assertGreater(self.clock.now - began, 0.9)
        m.rows, m.moving = a, [b, a] * 9                        # never settles: go on anyway
        self.assertEqual(len(clicker.settled(m.parsed())), 1)
        self.assertLess(self.clock.now - began, 5)

    def test_waiting_for_the_play_button(self):
        """It appears a moment after the pointer arrives."""
        real, calls = self.music.run_applescript, []

        def slow(code):
            if "checkbox 1 of e" in code:
                calls.append(self.clock.now)
                if self.clock.now - calls[0] < 0.7:
                    return True, "NOT_FOUND"
            return real(code)
        self.music.run_applescript = slow
        self.music._jxa_mouse_double_click = lambda *a: self.fail("too hasty")
        self.begin()
        self.heard_right_song()


class Lastenlaulut(Sound):
    def drawn(self, artist, title):
        self.g.GAME = self.g.Game.new(self.settings(sound=True, kids=True))
        self.g.GAME.d["song"] = self.g.card(self.g.SONGS[artist + " - " + title])
        return self.song

    def play(self):
        self.player.start(self.song, self.game.d["settings"])
        self.obey()

    def test_the_known_version_first(self):
        self.drawn("Rölli", "Tässä tulee Rölli")
        self.music.other_singers = ["Lapsikuoro"]
        self.play()
        self.assertEqual(self.player.clicker.label[1], "Rölli")
        self.assertEqual([do for do, _ in self.music.log].count("search"), 1)

    def test_otherwise_by_anyone_but_not_karaoke(self):
        s = self.drawn("Georg Malmstén", "Lasten liikennelaulu")
        self.music.missing.add(s["id"])
        self.music.other_singers = ["Lapsikuoro"]
        self.play()
        self.assertEqual((self.song["id"], self.player.clicker.label[1]), (s["id"], "Lapsikuoro"))
        self.heard_right_song()

    def test_nobody_sings_it(self):
        s = self.drawn("Georg Malmstén", "Lasten liikennelaulu")
        self.music.missing.add(s["id"])
        self.play()
        self.assertNotEqual(self.song["id"], s["id"])
        self.assertTrue(self.g.SONGS[self.song["id"]]["kids"])

    def test_one_word_titles_need_the_right_artist(self):
        """"100" or "Nuijapäät" by somebody else is another song."""
        s = self.drawn("Hevisaurus", "100")
        self.music.missing.add(s["id"])
        self.play()
        self.assertNotIn(("search", "100 lastenlaulu"), self.music.log)

    def test_grown_ups_songs_still_need_the_right_artist(self):
        self.g.GAME = self.g.Game.new(self.settings(sound=True, finnish=0, genres={"rock": 1}))
        s = dict(self.song)
        self.music.catalogue[self.g.Clicker.typeable(
            s["artist"] + " " + self.g.plain_title(s["title"]))] = [(s["title"], "Song", "Cover Kids")]
        self.play()
        self.assertNotEqual(self.song["id"], s["id"])


class NotPlaying(Sound):
    def test_a_song_apple_does_not_have_is_replaced_and_remembered(self):
        self.g.GAME = self.g.Game.new(self.settings(sound=True, finnish=0, genres={"rock": 1}))
        gone, round_ = self.song["id"], self.game.d["round"]
        self.music.missing.add(gone)
        self.player.start(self.song, self.game.d["settings"])
        self.obey()
        self.assertNotEqual(self.song["id"], gone)
        self.assertEqual((self.game.d["round"], self.game.d["turn"]), (round_, 0))
        self.heard_right_song()
        self.assertIn(gone, self.read("not_found_songs.json"))
        self.assertFalse(self.player.can_play(gone))

    def test_a_song_that_will_not_start_is_replaced_but_not_banned(self):
        self.g.GAME = self.g.Game.new(self.settings(sound=True, finnish=0, genres={"rock": 1}))
        bad = self.song["id"]
        self.music.unplayable |= {self.song["title"], self.song["title"] + " (Live)"}
        self.player.start(self.song, self.game.d["settings"])
        self.obey()
        self.assertNotEqual(self.song["id"], bad)
        self.heard_right_song()
        self.assertTrue(self.player.can_play(bad))
        self.assertIn("click failed | " + bad, self.read("game_log.txt"))

    def test_five_missing_songs_in_a_row_are_not_the_songs_fault(self):
        self.music.missing = set(self.g.SONGS)
        self.begin(finnish=0, genres={"rock": 1})
        self.assertEqual(self.player.state, "error")
        self.assertIn("signed in", self.player.message)
        self.assertEqual(len([do for do, _ in self.music.log if do == "search"]), 5)
        self.assertEqual(self.read("not_found_songs.json"), {})
        self.music.missing = set()                        # online again: press Play
        self.g.control_sound("play")
        self.obey()
        self.heard_right_song()

    def test_when_no_other_song_is_left(self):
        self.g.GAME = self.g.Game.new(self.settings(sound=True))
        gone = self.song["id"]
        self.music.missing.add(gone)
        self.player.can_play = lambda i: False
        self.player.start(self.song, self.game.d["settings"])
        self.obey()
        self.assertEqual((self.player.state, self.song["id"]), ("error", gone))
        self.assertIn("No songs left", self.player.message)

    def test_when_nothing_starts_it_says_so(self):
        self.music.dead_clicks = 10 ** 6
        self.begin()
        self.assertEqual(self.player.state, "error")
        self.assertIn("Three songs", self.player.message)
        self.assertEqual(len(self.g.HISTORY), 3)

    def test_when_music_cannot_be_searched(self):
        self.music.search_problem = "the screen is locked"
        self.begin()
        self.assertEqual(self.player.state, "error")
        self.assertIn("the screen is locked", self.player.message)
        self.assertIn("search failed", self.read("game_log.txt"))
        self.assertEqual(self.g.MISSING, {})

    def test_a_blocked_music_app(self):
        self.music.error = "execution error: Not authorized to send Apple events (-1743)"
        self.begin()
        self.assertIn("Automation", self.player.message)
        self.music.error = "Something else"
        self.assertRaisesRegex(RuntimeError, "^Something else$", self.player.tell, "play")

    def test_a_silent_music_app(self):
        self.music.hangs = True
        self.begin()
        self.assertIn("didn't answer", self.player.message)

    def test_a_break_during_the_search_stays_a_break(self):
        """The song isn't found while the game is paused: the new song must wait too."""
        self.g.GAME = self.g.Game.new(self.settings(sound=True, finnish=0, genres={"rock": 1}))
        self.music.missing.add(self.song["id"])
        self.player.start(self.song, self.game.d["settings"])
        self.game.freeze({})
        self.obey()
        self.assertTrue(self.game.view()["paused"])
        self.assertFalse(self.music.playing)
        self.game.unfreeze({})
        self.obey()
        self.heard_right_song()
        self.assertGreater(self.game.view()["left"], 100)

    def test_giving_up_does_not_take_long(self):
        """Nobody waits for a minute, and the cover (30 s) must outlast the attempts."""
        self.g.GAME = self.g.Game.new(self.settings(sound=True, finnish=0, screens=1,
                                                    genres={"rock": 1}))
        s = self.song
        self.music.catalogue[self.g.Clicker.typeable(
            s["artist"] + " " + self.g.plain_title(s["title"]))] = [
                (s["title"], "Song", s["artist"])] * 5
        self.music.unplayable.add(s["title"])
        self.music.no_buttons = True
        self.player.start(self.song, self.game.d["settings"])
        self.obey()
        self.assertNotIn(("curtain down", "by itself"), self.music.log)
        self.heard_right_song()


class OneScreen(Sound):
    def test_the_cover_hides_the_whole_search(self):
        self.begin("Aino", "Lars", screens=1)
        steps = [do for do, _ in self.music.log if do not in ("pause", "seek", "resume")]
        self.assertEqual(steps, ["curtain up", "search", "play", "hide", "front", "curtain down"])
        self.assertIn(("curtain up", "Aino's turn"), self.music.log)
        self.assertEqual((self.music.front, self.music.visible), ("Google Chrome", False))

    def test_names_ending_in_s(self):
        self.begin("Lars", screens=1)
        self.assertIn(("curtain up", "Lars' turn"), self.music.log)

    def test_a_cover_that_fails_is_logged_and_the_song_still_plays(self):
        self.music.curtain_error = "ReferenceError: $ is not defined"
        self.begin(screens=1)
        self.heard_right_song()
        self.assertIn("curtain failed | ReferenceError", self.read("game_log.txt"))

    def test_two_screens_need_no_cover(self):
        self.begin()
        self.assertNotIn("curtain up", [do for do, _ in self.music.log])


class Library(Sound):
    clicking = False

    def setUp(self):
        super().setUp()
        self.g.shutil = type("", (), {"which": staticmethod(lambda x: "/usr/bin/osascript")})
        for n, s in enumerate(list(self.g.SONGS.values())[:60]):
            self.music.library["T%d" % n] = (s["title"], s["artist"])
        self.player.scan(self.g.SONGS)

    def test_scan_finds_the_songs(self):
        self.assertGreaterEqual(len(self.player.tracks), 55)
        self.assertEqual(self.player.setup_message, "")

    def test_library_songs_play_without_clicking(self):
        self.begin()
        self.heard_right_song()
        self.assertNotIn("search", [do for do, _ in self.music.log])

    def test_other_songs_are_not_drawn(self):
        self.begin()
        self.assertIn(self.song["id"], self.player.tracks)

    def test_scan_problems_are_told(self):
        self.music.error = "Not authorized (-1743)"
        self.player.scan(self.g.SONGS)
        self.assertIn("Automation", self.player.setup_message)
        self.assertFalse(self.player.scanning)

    def test_not_a_mac(self):
        self.g.shutil.which = staticmethod(lambda x: None)
        self.player.scan(self.g.SONGS)
        self.assertIn("needs a Mac", self.player.setup_message)


class Controls(Sound):
    def press(self, what):
        self.g.control_sound(what)
        self.obey()

    def setUp(self):
        super().setUp()
        self.begin()

    def test_music_stops_before_the_song_ends(self):
        """Otherwise Music goes on to another song."""
        self.player.order = lambda *command: self.player.obey(command)  # at once
        self.g.control_sound("restart")
        self.clock.sleep(500)
        self.assertNotIn("AUTOPLAY", self.music.songs_heard())
        self.assertEqual(self.player.state, "paused")

    def test_pause_and_play(self):
        self.press("pause")
        self.assertEqual((self.music.playing, self.player.state), (False, "paused"))
        self.press("play")
        self.assertEqual((self.music.playing, self.player.state), (True, "playing"))

    def test_from_the_start_and_ahead(self):
        self.clock.sleep(50)
        self.press("ahead")
        self.assertAlmostEqual(self.music.position(), 80, delta=2)
        self.press("restart")
        self.assertAlmostEqual(self.music.position(), 0, delta=1)

    def test_ahead_near_the_end_goes_round(self):
        places = []
        for _ in range(12):
            self.press("ahead")
            places.append(self.music.position())
            self.assertEqual(self.music.now, self.music.songs_heard()[0])
        self.assertLess(max(places), 181)
        self.assertGreater(max(places), 140)
        self.assertLess(min(places[3:]), 40)

    def test_the_last_songs_stop_does_not_cut_off_the_next_song(self):
        self.player.order = lambda *command: self.player.obey(command)
        self.clock.sleep(150)
        self.game.swap({})
        self.player.start(self.song, self.game.d["settings"])
        self.obey()
        self.clock.sleep(100)                 # the first song would have ended here
        self.assertEqual(self.player.state, "playing")
        self.player.obey(("pause",))
        self.clock.sleep(20)
        self.player.obey(("resume",))
        self.clock.sleep(75)                  # past the moment before the pause
        self.assertEqual(self.player.state, "playing")

    def test_the_stop_is_moved_after_a_jump(self):
        self.player.order = lambda *command: self.player.obey(command)
        self.player.obey(("move", 100))
        self.clock.sleep(90)
        self.assertEqual(self.player.state, "playing")
        self.clock.sleep(200)
        self.assertEqual(self.player.state, "paused")
        self.assertNotIn("AUTOPLAY", self.music.songs_heard())

    def test_buttons_of_the_last_song_do_nothing_while_the_next_is_searched(self):
        self.player.wanted = "the next song"
        self.music.log.clear()
        self.player.obey(("move", 30))
        self.player.obey(("resume",))
        self.assertEqual(self.music.log, [])

    def test_a_song_that_starts_too_late_does_not_start_the_clock(self):
        self.game.d["deadline"] = None
        self.g.song_started("another song", 100, "Name (feat. Guest)", "X")
        self.assertIsNone(self.game.d["deadline"])
        self.assertNotIn("Guest", self.song["also_artists"])

    def test_the_turn_clock_is_not_started_again(self):
        self.clock.sleep(30)
        self.press("restart")
        self.assertLess(self.game.view()["left"], 91)

    def test_unknown_button_and_silent_game(self):
        self.refuses("Not found", self.g.control_sound, "louder")
        self.g.GAME = self.g.Game.new(self.settings())
        self.refuses("without sound", self.g.control_sound, "play")

    def test_a_break_stops_the_music_too(self):
        self.game.freeze({})
        self.obey()
        self.assertFalse(self.music.playing)
        self.refuses("paused", self.g.control_sound, "play")
        self.game.unfreeze({})
        self.obey()
        self.assertTrue(self.music.playing)

    def test_a_break_keeps_music_that_was_paused_quiet(self):
        self.press("pause")
        self.game.freeze({})
        self.game.unfreeze({})
        self.obey()
        self.assertFalse(self.music.playing)

    def test_two_quick_skips_play_only_the_last_song(self):
        self.music.log.clear()
        for _ in range(3):
            self.game.swap({})
            self.player.start(self.song, self.game.d["settings"])
        self.obey()
        self.assertEqual(len(self.music.songs_heard()), 1)
        self.heard_right_song()

    def test_ending_the_game_during_a_search(self):
        self.player.start(self.song, self.game.d["settings"])
        self.g.GAME, self.player.wanted = None, None
        self.obey()
        self.assertEqual(self.player.state, "idle")

    def test_next_song_during_a_search_stops_the_old_one(self):
        """The game moves on in the middle of the clicking."""
        old, real = dict(self.song), self.player.clicker.play

        def play(song):
            out = real(song)
            self.player.wanted = "something else"
            return out
        self.player.clicker.play = play
        self.player.start(old, self.game.d["settings"])
        self.obey()
        self.assertFalse(self.music.playing)
        self.assertIsNone(self.player.loaded)


class RealPackage(Case):
    """The game's click functions against the real applemusic-mcp, when it is here."""

    def setUp(self):
        super().setUp()
        import os
        import sys
        from helpers import ROOT
        for path in (os.path.join(ROOT, "lib"), os.path.join(ROOT, "ref", "am", "src")):
            if os.path.isdir(os.path.join(path, "applemusic_mcp")):
                sys.path.insert(0, path)
                self.addCleanup(sys.path.remove, path)
                from applemusic_mcp import applescript, macperms
                if not hasattr(applescript, "_PARSE_TOP_RESULTS_QUERY"):
                    self.skipTest("the lib folder has the system tests' stand-in")
                self.real, self.permissions = applescript, macperms
                return
        self.skipTest("the lib folder isn't here")

    def test_it_has_every_function_the_game_calls(self):
        import inspect
        from helpers import FakeMusic
        for name in ("ui_search_catalog", "_wait_for_top_results", "_parse_top_results",
                     "_ensure_music_frontmost", "_hover_with_nudge", "_jxa_mouse_click",
                     "_jxa_mouse_double_click", "run_applescript", "_play_search_card"):
            real = inspect.signature(getattr(self.real, name))
            fake = inspect.signature(getattr(FakeMusic(self.g, self.clock), name))
            need = [p for p in real.parameters.values() if p.default is p.empty]
            self.assertEqual(len(need), len([p for p in fake.parameters.values()
                                             if p.default is p.empty]), name)
        self.assertIsInstance(self.real._SCROLL_AREA, str)
        self.assertTrue(callable(self.permissions.accessibility))
        self.assertTrue(callable(self.permissions.ui_permission))

    def test_the_game_understands_its_results(self):
        song = {"artist": "Bon Jovi", "title": "It's My Life", "genre": "rock"}
        clicker = self.g.Clicker.__new__(self.g.Clicker)
        old = ("1|||It's My Life|||Song\u2004·\u2004Dr. Alban\r2|||It's My Life|||"
               "Song\u2004·\u2004Bon Jovi\r").replace("\r", "\n")
        new = ("1|||It's My Life, Song · Dr. Alban||||||x\n"
               "2|||It's My Life, Song · Bon Jovi||||||x\n")
        for raw in (old, new):
            found = clicker.matches(self.real._parse_top_results(raw), song)
            self.assertEqual([r["index"] for r in found], [2], raw)


class Stopping(Sound):
    def test_ctrl_c_stops_the_music_for_good(self):
        """Continue was pressed just before Ctrl + C: the music must not start again."""
        self.begin()
        self.heard_right_song()
        self.player.obey(("pause",))
        self.player.order("resume")
        self.player.close()
        self.obey()                                    # what the background thread had left
        self.assertFalse(self.music.playing)
        self.player.order("start", self.song, self.game.d["settings"])
        self.obey()
        self.assertFalse(self.music.playing)


class Anime(Sound):
    def test_found_by_the_name_that_music_gives_it(self):
        """Itsumo Nando Demo is "Always With Me" by 木村弓 in Apple Music."""
        g = self.g
        g.GAME = g.Game.new(self.settings(sound=True, finnish=0, genres={g.ANIME: 1}))
        song = g.card(g.SONGS["Youmi Kimura - Itsumo Nando Demo"])
        typed = lambda title: g.Clicker.typeable("Youmi Kimura " + g.plain_title(title))
        self.music.catalogue[typed("Itsumo Nando Demo")] = []
        self.music.catalogue[typed("Always With Me")] = [
            ("Always With Me", "Song", "Cover Kids"), ("Always With Me", "Song", "木村弓")]
        self.player.start(song, g.GAME.d["settings"])
        self.obey()
        self.assertEqual(self.music.songs_heard()[-1], "Always With Me")
        self.assertEqual(self.player.loaded, song["id"])

    def test_a_song_stuck_at_zero_is_not_playing(self):
        """Music says it plays, but the position stays at 0:00: try another, then give up."""
        g = self.g
        g.GAME = g.Game.new(self.settings(sound=True, finnish=0, genres={g.ANIME: 1}))
        song = g.card(g.SONGS["TUYU - Loser Girl"])
        self.music.catalogue[g.Clicker.typeable("TUYU Loser Girl")] = [
            ("Loser Girl", "Song", "TUYU"), ("Loser Girl", "Song", "TUYU")]
        self.music.stuck.add("Loser Girl")
        self.player.start(song, g.GAME.d["settings"])
        self.obey()
        self.assertNotEqual(self.player.loaded, song["id"])
        self.assertEqual(self.read("game_log.txt").count("click failed | TUYU - Loser Girl"), 2)
        self.assertIn("didn't start (Music showed 'Loser Girl', playing, at 0.0 s)",
                      self.read("game_log.txt"))

    def test_the_full_song_before_a_tv_size_or_a_new_recording(self):
        g = self.g
        clicker = g.Clicker.__new__(g.Clicker)
        row = lambda name, artist: {"name": name, "type": "Song · " + artist, "artist": ""}
        for song_id, other, right in (
                ("SiM - The Rumbling", "The Rumbling (TV Size)", "The Rumbling"),
                ("Azumi Inoue - Tonari no Totoro", "TONARI NO TOTORO (2023)", "Tonari no Totoro"),
                ("RADWIMPS - Zenzenzense", "Zenzenzense - Movie Ver.", "Zenzenzense")):
            artist = g.SONGS[song_id]["artist"]
            found = clicker.matches([row(other, artist), row(right, artist)], g.SONGS[song_id])
            self.assertEqual(found[0]["name"], right, song_id)

    def test_music_spells_the_jojo_singer_its_own_way(self):
        g = self.g
        clicker = g.Clicker.__new__(g.Clicker)
        right = {"name": "Jojo Sono Chino Sadame", "type": "Song · tominaga tommy hiroaki", "artist": ""}
        self.assertEqual(clicker.matches([right], g.SONGS["Hiroaki Tominaga - JoJo ~Sono Chi no Sadame~"]),
                         [right])


class PlayerApps(Sound):
    """The game asks its player app by meaning; Music and Spotify offer the same."""
    METHODS = ("problem", "trouble", "library", "play_track", "pause", "resume", "duration", "position",
               "seek", "now_playing", "is_playing", "searcher", "cover")

    def test_both_apps_offer_the_same(self):
        for app in (self.g.MusicApp, self.g.SpotifyApp):
            self.assertEqual([m for m in self.METHODS if not callable(getattr(app, m, None))], [],
                             app.__name__)

    def test_windows_gets_spotify_and_is_told_what_is_missing(self):
        from unittest import mock
        with mock.patch.object(self.g.sys, "platform", "win32"):
            app = self.g.player_app()
            self.assertIsInstance(app, self.g.SpotifyApp)
            player = self.g.Player(app)
            player.scan(self.g.SONGS)
            self.assertIn("Run setup_wizard.bat", player.setup_message)
            self.assertIsNone(app.searcher())
            self.assertFalse(player.can_play(next(iter(self.g.SONGS))))
        with mock.patch.object(self.g.sys, "platform", "darwin"):
            self.assertIsInstance(self.g.player_app(), self.g.MusicApp)

    def test_the_game_goes_through_the_app(self):
        """Pausing, jumping and resuming reach Music only through MusicApp."""
        self.begin()
        calls = []
        app = self.player.app
        for name in ("pause", "resume", "seek", "position", "duration"):
            real = getattr(app, name)
            setattr(app, name, lambda *a, _n=name, _r=real: calls.append(_n) or _r(*a))
        self.player.obey(("move", 30))
        self.player.obey(("pause",))
        self.assertEqual(calls[:4], ["duration", "position", "seek", "resume"])
        self.assertIn("pause", calls)

