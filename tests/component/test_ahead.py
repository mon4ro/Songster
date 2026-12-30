"""The next song is looked for while the answer is on the screen."""
import json

from component.test_playback import Sound


class Ahead(Sound):
    def setUp(self):
        super().setUp()
        self.g.PHONE_SEEN = self.clock.now

    def press(self, action, r=None):
        """What the server does with a button."""
        handler = self.g.Handler.__new__(self.g.Handler)
        handler.state = lambda: {}
        handler.do(action, r or {})

    def answer(self, **changes):
        """A game whose first answer is on the screen, and the next song looked for."""
        self.begin("Aino", "Mikko", **changes)
        self.music.log.clear()
        self.press("lock")
        self.assertEqual(self.game.d["phase"], "revealed")

    def steps(self):
        return [do for do, _ in self.music.log]

    def test_only_a_click_is_left_when_the_turn_begins(self):
        self.answer()
        song = self.game.d["queued"]["id"]
        self.obey()
        self.assertEqual(self.steps(), ["search"])
        self.assertTrue(self.music.playing)                # the old song still plays
        self.press("next")
        self.obey()
        self.assertEqual(self.song["id"], song)
        self.assertEqual(self.steps().count("search"), 1)
        self.heard_right_song()
        self.assertIn("found in advance", self.read("game_log.txt").splitlines()[-1])

    def test_it_is_faster(self):
        waits = []
        for early in (False, True):
            self.answer()
            if early:
                self.obey()
            else:
                self.player.commands.queue.clear()
            self.press("next")
            self.obey()
            waits.append(self.song["wait"])
        self.assertLess(waits[1], waits[0] - 1.5, waits)

    def test_the_next_song_is_a_secret(self):
        self.answer()
        view = json.dumps(self.game.view(), ensure_ascii=False)
        self.assertNotIn("queued", view)
        self.assertNotIn(self.game.d["queued"]["title"], view)

    def test_a_song_nobody_heard_is_not_used_up(self):
        self.answer()
        waiting = self.game.d["queued"]["id"]
        self.obey()
        self.assertNotIn(waiting, self.g.HISTORY)
        self.press("quit")
        self.assertNotIn(waiting, self.g.HISTORY)
        self.assertNotIn(waiting, self.read("game_history.json"))

    def test_a_missing_song_is_replaced_before_anyone_notices(self):
        self.answer(finnish=0, genres={"rock": 1})
        gone = self.game.d["queued"]["id"]
        self.music.missing.add(gone)
        self.obey()
        self.assertNotEqual(self.game.d["queued"]["id"], gone)
        self.assertIn(gone, self.read("not_found_songs.json"))
        self.press("next")
        self.obey()
        self.heard_right_song()
        self.assertEqual(self.steps().count("search"), 2)

    def test_offline_songs_are_not_blamed(self):
        self.answer(finnish=0, genres={"rock": 1})
        self.music.missing = set(self.g.SONGS)
        for _ in range(3):
            self.obey()
            self.press("next")
            self.obey()
            if self.player.state == "error":
                break
        self.assertEqual(self.player.state, "error")
        self.assertEqual(self.g.MISSING, {})

    def test_if_music_shows_something_else_by_then_it_searches_again(self):
        self.answer()
        self.obey()
        self.music.rows = [("Something Else", "Song", "Nobody")]
        self.press("next")
        self.obey()
        self.assertEqual(self.steps().count("search"), 2)
        self.heard_right_song()
        self.assertNotIn("Something Else", self.music.songs_heard())

    def test_a_search_that_fails_now_is_tried_again_later(self):
        self.answer()
        self.music.search_problem = "no answer"
        self.obey()
        self.music.search_problem = ""
        self.press("next")
        self.obey()
        self.heard_right_song()

    def test_a_hurried_player(self):
        """Next song is pressed before the search has begun."""
        self.answer()
        self.press("next")
        self.obey()
        self.heard_right_song()

    def test_a_reported_song_takes_the_one_that_is_ready(self):
        self.answer()
        song = self.game.d["queued"]["id"]
        self.obey()
        self.press("bad")
        self.obey()
        self.assertEqual((self.song["id"], self.game.active["name"]), (song, "Aino"))
        self.heard_right_song()

    def test_not_when_somebody_has_won(self):
        self.begin("Aino", "Mikko", goal=2)
        self.game.active["cards"] = [dict(self.song, id="x", year=1900)]
        self.game.d["gap"] = 1
        self.press("lock")
        self.assertEqual(self.game.d["phase"], "won")
        self.assertNotIn("queued", self.game.d)

    def test_points(self):
        self.begin("Aino", game="points", goal=10)
        self.press("place", {"team": 0, "gap": 0})
        self.press("lock", {"team": 0})
        self.obey()
        self.press("next")
        self.obey()
        self.heard_right_song()
        self.assertTrue(self.read("game_log.txt").splitlines()[-1].endswith("advance"))

    def test_time_running_out_also_starts_the_search(self):
        self.begin("Aino")
        self.clock.sleep(130)
        self.g.PHONE_SEEN = self.clock.now
        self.g.check_time()
        self.assertEqual(self.game.d["phase"], "revealed")
        self.assertTrue(self.game.d["queued"])


class OneScreen(Ahead):
    """The tests above hold with one screen too; and the cover shows the answer meanwhile."""

    def begin(self, *teams, **changes):
        super().begin(*teams, **dict({"screens": 1}, **changes))

    def steps(self):
        return [do for do, _ in self.music.log if do == "search"]

    def test_the_cover_shows_the_answer(self):
        self.answer()
        song = self.song
        began = self.clock.now
        self.obey()
        up = next(what for do, what in self.music.log if do == "curtain up")
        self.assertEqual(up, str(song["year"]))
        self.assertGreater(self.clock.now - began, 5)          # first a look at the page itself
        self.assertFalse(self.music.curtain_up)
        self.assertEqual((self.music.front, self.music.visible), ("Google Chrome", False))

    def test_never_without_phones(self):
        """The cover would hide the buttons from those who play with the Mac only."""
        self.begin("Aino")
        self.g.PHONE_SEEN = 0
        self.press("lock")
        self.assertNotIn("queued", self.game.d)


class FilmMusic(Sound):
    def test_the_piece_is_searched_and_the_composer_must_be_right(self):
        for _ in range(12):
            self.begin(film=True)
            self.assertEqual(self.song["genre"], self.g.FILM)
            piece, composer = self.player.clicker.label
            self.assertEqual(composer, self.song["artist"])
            self.assertTrue(self.g.is_film_piece(self.song, self.music.now, composer))
            self.assertNotIn("track", self.game.view()["song"] or {})

    def test_what_counts_as_the_piece(self):
        g = self.g
        def film(name):
            return next(s for s in g.SONGS.values() if s["genre"] == g.FILM and s["title"] == name)
        yes = [("Jaws", "Main Title (Theme From \"Jaws\")", "John Williams"),
               ("Gladiator", "Now We Are Free", "Lisa Gerrard & Gavin Greenaway"),
               ("The Social Network", "Hand Covers Bruise", "Trent Reznor & Atticus Ross"),
               ("Amélie", "Comptine d'un autre été, l'après-midi", "Yann Tiersen")]
        no = [("Jaws", "Theme from Jaws", "City of Prague Philharmonic"),
              ("Jaws", "Star Wars", "John Williams"),
              ("Inception", "Dream Is Collapsing", "Hans Zimmer")]
        for name, piece, who in yes:
            self.assertTrue(g.is_film_piece(film(name), piece, who), piece)
        for name, piece, who in no:
            self.assertFalse(g.is_film_piece(film(name), piece, who), piece)

    def test_a_film_piece_in_the_library(self):
        rows = [[1, "", "Theme From Jaws", "John Williams", "", "Jaws", 160],
                [2, "", "Theme From Jaws (Live)", "John Williams", "", "Live", 160]]
        found = self.g.match(self.g.SONGS, rows)
        self.assertEqual(found["John Williams - Jaws (film)"][0], 1)
