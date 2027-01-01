"""Each player's decades, genres, streaks and head to head (src/72_player_stats.py)."""
from helpers import Case, ServerCase


def song(player, right, era="1980s", genre="pop", **more):
    return dict({"game": 1, "round": 1, "time": 1, "player": player, "right": right, "era": era,
                 "genre": genre, "bought": False}, **more)


def game(*players, **more):
    """players: (name, place, tiles)"""
    return dict({"time": 1, "game": "classic", "goal": 7, "winner": players[0][0], "players": [
        {"name": n, "place": p, "tiles": t, "points": t, "turns": 5, "placed": 3, "named": 0,
         "stolen": 0, "knew": 0} for n, p, t in players]}, **more)


class Players(Case):
    def of(self, name):
        return next(p for p in self.g.player_statistics() if p["name"] == name)

    def test_decades_genres_and_the_strongest(self):
        self.g.PLAYED[:] = ([song("Aino", True)] * 4 + [song("Aino", False)]
                            + [song("Aino", False, "1960s", "jazz")] * 4 + [song("Aino", True, "1960s", "jazz")]
                            + [song("Aino", True, "2010s", "rock")] * 4)           # too few to say
        p = self.of("Aino")
        self.assertEqual((p["turns"], p["placed"]), (14, 9))
        self.assertEqual(p["eras"], [["1960s", 1, 5], ["1980s", 4, 5], ["2010s", 4, 4]])   # in order of time
        self.assertEqual(p["strong"], [["1980s", 4, 5], ["pop", 4, 5]])
        self.assertEqual(p["weak"], [["1960s", 1, 5], ["jazz", 1, 5]])

    def test_no_strongest_when_all_are_the_same(self):
        self.g.PLAYED[:] = [song("Aino", True)] * 6
        self.assertEqual((self.of("Aino")["strong"], self.of("Aino")["weak"]), ([], []))

    def test_streaks(self):
        self.g.PLAYED[:] = [song("Aino", r) for r in (1, 1, 1, 0, 1, 1)] + [song("Mikko", False)]
        self.assertEqual((self.of("Aino")["best_run"], self.of("Aino")["run"]), (3, 2))
        self.assertEqual((self.of("Mikko")["best_run"], self.of("Mikko")["run"]), (0, 0))
        self.g.RESULTS[:] = [game(("Aino", 1, 7), ("Mikko", 2, 5))] * 2 + [game(("Mikko", 1, 7), ("Aino", 2, 5))]
        self.assertEqual((self.of("Aino")["best_wins"], self.of("Aino")["wins_run"]), (2, 0))
        self.assertEqual((self.of("Mikko")["wins"], self.of("Mikko")["wins_run"]), (1, 1))

    def test_head_to_head(self):
        self.g.RESULTS[:] = [
            game(("Aino", 1, 7), ("Mikko", None, 5), ("Liisa", None, 5)),   # only the winner has a place
            game(("Mikko", 1, 7), ("Aino", 2, 6)),
            game(("Aino", 1, 9), ("Mikko", 1, 9), game="points"),           # level on points
            game(("Aino", 1, 7), ("Mikko", 2, 1), stopped=True),            # not finished: not counted
            game(("Aino", 1, 7), solo=True)]
        self.assertEqual(self.of("Aino")["against"], [["Mikko", 3, 1, 1, 1], ["Liisa", 1, 1, 0, 0]])
        self.assertEqual(self.of("Liisa")["against"], [["Aino", 1, 0, 1, 0], ["Mikko", 1, 0, 0, 1]])

    def test_merged_and_hidden_names(self):
        self.g.PLAYED[:] = [song("Aino", True), song("Aimo", True), song("Testi", True)]
        self.g.RESULTS[:] = [game(("Aimo", 1, 7), ("Aino", 2, 6), ("Mikko", 3, 2), ("Testi", 4, 1))]
        self.g.NAMES["merged"]["Aimo"] = "Aino"
        self.g.NAMES["hidden"].append("Testi")
        self.assertEqual([p["name"] for p in self.g.player_statistics()], ["Aino", "Mikko"])
        self.assertEqual(self.of("Aino")["turns"], 2)
        self.assertEqual(self.of("Aino")["against"], [["Mikko", 1, 1, 0, 0]])      # never oneself

    def test_bought_tiles_and_old_or_damaged_songs_are_passed_over(self):
        self.g.PLAYED[:] = [song("Aino", True, bought=True), {"game": 1, "round": 1, "winner": "Aino"},
                            {"game": 1, "points": {"Aino": 5}}, song("Aino", True, None, "salsa")]
        p = self.of("Aino")
        self.assertEqual((p["turns"], p["eras"], p["genres"]), (1, [["?", 1, 1]], [["salsa", 1, 1]]))

    def test_naming_and_steals(self):
        named = lambda who, artist, title, game=1: song(who, True, game=game, typed=artist or title,
                                                        artist_ok=artist, title_ok=title)
        self.g.PLAYED[:] = [named("Aino", True, True), named("Aino", True, False), named("Aino", False, False),
                            named("Mikko", False, False),
                            named("Aino", False, False, game=2),        # said aloud: nobody typed
                            song("Aino", True, game=1, typed=True, artist_ok=True, title_ok=True, bought=True),
                            song("Aino", True),                          # from before this was saved
                            song("Aino", False, steals=[{"player": "Mikko", "right": True},
                                                        {"player": "Liisa", "right": False}]),
                            song("Aino", False, steals=[{"player": "Mikko", "right": False}])]
        self.assertEqual((self.of("Aino")["naming"], self.of("Aino")["steals"]), ([3, 2, 1], [0, 0]))
        self.assertEqual((self.of("Mikko")["naming"], self.of("Mikko")["steals"]), ([1, 0, 0], [2, 1]))
        self.assertEqual(self.of("Liisa")["steals"], [1, 0])

    def test_nobody(self):
        self.assertEqual(self.g.player_statistics(), [])


class FromAGame(ServerCase):
    def three_songs(self):
        """A game that has gone on for three songs: two are in played.json, one on the screen."""
        self.ask("/api/new", self.settings("Aino", "Mikko", cards=1, goal=20))
        for n in range(3):
            self.ask("/api/place", {"gap": 0})
            self.ask("/api/lock", {})
            if n < 2:
                self.ask("/api/next", {})

    def test_a_game_thrown_away_or_deleted_isnt_counted(self):
        self.g.PLAYED[:] = [song("Liisa", True)]                       # another game's song stays
        self.three_songs()
        self.assertEqual(len(self.g.PLAYED), 3)
        self.assertEqual(self.ask("/api/discard_game", {})[0], 200)
        self.assertEqual([p["player"] for p in self.g.PLAYED], ["Liisa"])
        self.assertEqual(self.read("played.json"), self.g.PLAYED)
        self.three_songs()
        self.ask("/api/save_game", {})
        self.assertEqual(self.ask("/api/delete_saved", {"id": self.g.saved_games()[0]["id"]})[0], 200)
        self.assertEqual([p["name"] for p in self.g.player_statistics()], ["Liisa"])

    def test_points_mode_tells_who_placed_it_right(self):
        self.ask("/api/new", self.settings("Aino", "Mikko", game="points", goal=10))
        d = self.g.GAME.d
        right = sum(c["year"] <= d["song"]["year"] for c in d["line"])
        self.ask("/api/place", {"gap": right, "team": 0})
        self.ask("/api/reveal", {})
        self.ask("/api/quit", {})
        found = {p["name"]: (p["placed"], p["turns"]) for p in self.ask("/api/statistics")[1]["players"]}
        self.assertEqual(found, {"Aino": (1, 1), "Mikko": (0, 1)})

    def test_points_mode_tells_who_named_it(self):
        self.silent_player()
        self.ask("/api/new", self.settings("Aino", "Mikko", game="points", goal=10, sound=True))
        d = self.g.GAME.d
        self.ask("/api/name", {"team": 0, "artist": d["song"]["artist"], "title": "something else"})
        self.ask("/api/reveal", {})
        self.ask("/api/quit", {})
        found = {p["name"]: p["naming"] for p in self.ask("/api/statistics")[1]["players"]}
        self.assertEqual(found, {"Aino": [1, 1, 0], "Mikko": [1, 0, 0]})
