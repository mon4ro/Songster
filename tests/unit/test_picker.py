"""Which song comes next: shares, eras, repeats."""
import collections

from helpers import Case


class Drawing(Case):
    def draw(self, n, **changes):
        picker = self.g.Picker(self.g.clean_settings(self.settings(**changes)))
        return [picker.pick() for _ in range(n)]


class Shares(Drawing):
    def test_shares_hold_within_one_game(self):
        credits = {}
        drawn = [self.g.deal(credits, {"a": 3, "b": 1}) for _ in range(40)]
        self.assertAlmostEqual(drawn.count("a"), 30, delta=1.5)
        self.assertAlmostEqual(drawn[:8].count("a"), 6, delta=1.5)

    def test_finnish_share(self):
        for percent, low, high in ((0, 0, 0), (30, 11, 13), (100, 40, 40)):
            n = sum(s["region"] == "FI" for s in self.draw(40, finnish=percent))
            self.assertTrue(low <= n <= high, (percent, n))

    def test_genre_shares(self):
        n = collections.Counter(s["genre"] for s in self.draw(
            30, finnish=0, genres={"metal": 20, "jazz": 10}))
        self.assertEqual(set(n), {"metal", "jazz"})
        self.assertAlmostEqual(n["metal"], 20, delta=2)

    def test_finnish_iskelma_follows_the_pop_slider(self):
        songs = self.draw(20, finnish=100, genres={"rock": 20})
        self.assertEqual({s["genre"] for s in songs}, {"rock"})
        songs = self.draw(20, finnish=100, genres={"pop": 20})
        self.assertEqual({s["genre"] for s in songs}, {"iskelmä", "pop"})

    def test_known_leaves_out_little_known_artists_of_four_genres(self):
        wanted = {"electronic": 1, "punk": 1, "hip-hop": 1, "reggae/reggaeton": 1}
        def artists(**more):
            picker = self.g.Picker(self.g.clean_settings(self.settings(genres=wanted, **more)))
            return {s["artist"] for s in picker.pool()}
        some = {}
        for n, s in enumerate(self.g.SONGS.values()):
            if s["genre"] in wanted:
                s["known"] = bool(n % 2)
                some.setdefault(s["known"], set()).add(s["artist"])
        self.assertTrue(some[False] - some[True])
        self.assertEqual(artists(), some[True] | some[False])
        self.assertEqual(artists(known=True), some[True])

    def test_only_the_chosen_eras(self):
        songs = self.draw(30, eras={"1980s": 10, "1990s": 5})
        self.assertEqual({s["era"] for s in songs}, {"1980s", "1990s"})

    def test_easy_has_only_well_known_songs(self):
        self.assertTrue(all(s["fame"] >= 0.5 for s in self.draw(60, level="easy")))

    def test_no_song_twice_and_then_none(self):
        songs = self.draw(80, finnish=0, genres={"jazz": 1})
        found = [s["id"] for s in songs if s]
        self.assertEqual(len(found), len(set(found)))
        self.assertIsNone(songs[-1])

    def test_no_artist_twice_in_a_short_while(self):
        """Even when half of the songs are by the same artist."""
        for n, s in enumerate(self.g.SONGS.values()):
            if n % 2:
                s["artist"] = "Everywhere"
        artists = [s["artist"] for s in self.draw(14, level="hard")]
        self.assertLessEqual(artists.count("Everywhere"), 3)

    def test_with_sound_only_songs_that_can_play(self):
        some = set(list(self.g.SONGS)[:40])
        self.player.can_play = lambda i: i in some
        self.assertTrue({s["id"] for s in self.draw(5, sound=True)} <= some)

    def test_thrown_out_songs_stay_out(self):
        jazz = [i for i, s in self.g.SONGS.items() if s["genre"] == "jazz"]
        self.g.BAD.update(dict.fromkeys(jazz[1:], "bad"))
        songs = self.draw(3, finnish=0, genres={"jazz": 1})
        self.assertEqual([s and s["id"] for s in songs], [jazz[0], None, None])


class Kids(Drawing):
    """The children's game, and children's songs in other games."""

    def test_nothing_but_childrens_songs(self):
        songs = self.draw(50, kids=True)
        self.assertTrue(all(s["kids"] for s in songs))
        self.assertEqual(len({s["id"] for s in songs}), 50)

    def test_none_in_other_games(self):
        self.assertFalse([s for s in self.draw(150, finnish=100) if s and s["kids"]])

    def test_some_with_the_slider(self):
        songs = self.draw(40, finnish=50, genres={"rock": 10, "indie": 4, "lastenlaulut": 25})
        n = sum(s["kids"] for s in songs)
        self.assertAlmostEqual(n, 20 * 25 / 37.5, delta=1.7)

    def test_a_song_that_is_both_is_in_both_games(self):
        both = next(s for s in self.g.SONGS.values() if s["kids"])
        both["genre"] = "iskelmä"
        self.assertIn(both, self.draw(50, kids=True))
        self.g.SONGS = {both["id"]: both}
        self.assertEqual(self.draw(1, finnish=100, genres={"pop": 10}), [both])


class Dealing(Case):
    def test_the_first_songs_are_not_always_the_same_kind(self):
        first = [self.g.deal({}, {"a": 1, "b": 1}) for _ in range(60)]
        self.assertAlmostEqual(first.count("a"), 30, delta=14)

    def test_a_small_share_is_never_first_by_much(self):
        """Credits start within half a turn, so nothing comes three times in a row by luck."""
        for _ in range(40):
            credits = {}
            drawn = [self.g.deal(credits, {"a": 9, "b": 1}) for _ in range(10)]
            self.assertLessEqual(drawn.count("b"), 2)
            self.assertTrue(all(abs(c) < 1.6 for c in credits.values()), credits)


class PlayedBefore(Case):
    """The setting "Songs played before"."""

    def setUp(self):
        super().setUp()
        self.rock = [i for i, s in self.g.SONGS.items()
                     if s["genre"] == "rock" and s["region"] == "INT"]
        self.old, self.new = self.rock[:20], self.rock[20:]

    def played(self, songs, by=("aino",), others_since=200):
        """These songs were played, and then many others."""
        self.g.HISTORY.update({i: 1000 + n for n, i in enumerate(songs)})
        self.g.HEARD.update({i: list(by) for i in songs})
        self.g.HISTORY.update({"other %d" % n: 5000 + n for n in range(others_since)})

    def draw(self, n, history, *teams):
        picker = self.g.Picker(self.g.clean_settings(self.settings(
            *teams, history=history, finnish=0, genres={"rock": 1}, level="hard")))
        return {picker.pick()["id"] for _ in range(n)}

    def test_avoid_all(self):
        self.played(self.old)
        self.assertFalse(self.draw(12, "never", "New") & set(self.old))

    def test_avoid_what_a_player_has_heard(self):
        self.played(self.old, by=("aino",))
        self.assertFalse(self.draw(12, "players", "AINO", "New") & set(self.old))
        self.assertTrue(self.draw(12, "players", "New", "Group") & set(self.old))

    def test_include_all(self):
        self.played(self.old)
        self.assertTrue(self.draw(12, "all", "Aino") & set(self.old))

    def test_the_last_games_songs_never_come_right_back(self):
        self.played(self.old, others_since=0)
        for history in ("never", "players", "all"):
            self.assertFalse(self.draw(5, history, "New") & set(self.old), history)

    def test_a_small_genre_that_runs_out_is_left_out(self):
        """There are few Finnish electronic songs; when all are heard, play something else."""
        small = [i for i, s in self.g.SONGS.items()
                 if s["region"] == "FI" and s["genre"] in ("electronic", "hip-hop", "classical")]
        self.played(small)
        for history in ("never", "players"):
            picker = self.g.Picker(self.g.clean_settings(self.settings(
                "Aino", history=history, finnish=100)))
            drawn = {picker.pick()["id"] for _ in range(25)}
            self.assertFalse(drawn & set(small), history)

    def test_nothing_unheard_is_left_out_before_songs_come_again(self):
        few = self.rock[:12]
        only = [self.g.SONGS[i] for i in few]
        self.played(few[:9])
        picker = self.g.Picker(self.g.clean_settings(self.settings(finnish=0)))
        self.assertEqual({picker.pick(only)["id"] for _ in range(3)}, set(few[9:]))
        self.assertIn(picker.pick(only)["id"], few[:4])

    def test_when_all_are_heard_the_oldest_come_first(self):
        self.played(self.rock)
        third = set(self.rock[:len(self.rock) // 3 + 1])
        self.assertTrue(self.draw(1, "never", "New") <= third)

    def test_a_cover_of_a_song_just_played_waits(self):
        a, b = self.new[0], self.new[1]
        self.g.SONGS[b]["title"] = self.g.SONGS[a]["title"] + " (Live)"
        self.g.HISTORY[a] = 1.0
        self.assertNotIn(b, self.draw(15, "never", "New"))
