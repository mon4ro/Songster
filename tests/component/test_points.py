"""Pistemoodi: everyone places every song on a shared timeline, for points."""
import json
import random

from helpers import Case, ServerCase


class Points(Case):
    def setUp(self):
        super().setUp()
        self.silent_player()

    def game(self, *teams, line=(1970, 1980, 1990), year=1985, **changes):
        game = self.g.Game.new(self.settings(*(teams or "ABC"), **dict(
            {"sound": True, "game": "points", "goal": 10}, **changes)))
        game.d["line"] = [dict(game.d["song"], id=str(y), year=y) for y in line]
        game.d["song"].update(artist="Dingo", title="Autiotalo", year=year, also_artists=[],
                              also_titles=[])
        return game

    def test_it_starts_with_one_tile_to_compare_with(self):
        game = self.g.Game.new(self.settings("A", "B", game="points", goal=10))
        self.assertIsInstance(game, self.g.PointsGame)
        self.assertEqual((len(game.d["line"]), game.d["phase"]), (1, "guess"))
        self.assertEqual(game.view()["locked"], [False, False])

    def test_points(self):
        game = self.game()
        game.place({"team": 0, "gap": 2})
        game.lock({"team": 0, "artist": "dingo", "title": "autiotalo"})
        game.place({"team": 1, "gap": 1})
        game.lock({"team": 1, "artist": "Dingo", "title": "?"})
        self.assertEqual(game.d["phase"], "guess")
        game.place({"team": 2, "gap": 0})
        game.lock({"team": 2, "artist": "", "title": "Autiotalo"})
        self.assertEqual(game.d["phase"], "revealed")        # everyone is ready
        self.assertEqual([x["points"] for x in game.d["scores"]], [5, 2, 1])
        self.assertEqual([t["points"] for t in game.d["teams"]], [5, 2, 1])
        self.assertEqual([c["year"] for c in game.d["line"]], [1970, 1980, 1985, 1990])
        self.assertEqual([[t["stats"][k] for k in ("turns", "placed", "named")]
                          for t in game.d["teams"]], [[1, 1, 1], [1, 0, 0], [1, 0, 0]])
        self.refuses("right now", game.reveal, {})

    def test_the_same_year_counts_on_both_sides(self):
        for gap, points in ((0, 1), (1, 3), (2, 3), (3, 1)):
            game = self.game("A", year=1980)
            game.place({"team": 0, "gap": gap})
            game.lock({"team": 0})
            self.assertEqual(game.d["scores"][0]["points"], points, gap)

    def test_time_runs_out(self):
        game = self.game()
        game.place({"team": 0, "gap": 2})                    # chosen but not locked: it counts
        game.name({"team": 1, "artist": "dingo", "title": "autiotalo"})
        self.g.GAME = game
        game.d["deadline"] = self.clock.now
        self.clock.now += 5
        self.g.check_time()
        d = self.g.GAME.d
        self.assertEqual([x["points"] for x in d["scores"]], [3, 2, 0])

    def test_locked_and_changed_again(self):
        game = self.game()
        self.refuses("place first", game.lock, {"team": 0})
        game.place({"team": 0, "gap": 1})
        game.lock({"team": 0})
        self.refuses("locked", game.place, {"team": 0, "gap": 2})
        self.refuses("locked", game.name, {"team": 0, "artist": "x"})
        game.unlock({"team": 0})
        game.place({"team": 0, "gap": 2})
        self.assertEqual(game.d["answers"][0]["gap"], 2)
        self.refuses("No such place", game.place, {"team": 0, "gap": 4})
        self.refuses("No such player", game.place, {"team": 3, "gap": 0})

    def test_nobody_sees_the_answers_of_others(self):
        game = self.game()
        game.place({"team": 0, "gap": 2})
        game.name({"team": 0, "artist": "dingo", "title": "autiotalo"})
        text = json.dumps(game.view())
        self.assertNotIn("autiotalo", text.lower())
        self.assertIsNone(game.view()["answers"])

    def test_length_and_shared_places(self):
        game = self.game(goal=2)
        for points in ([3, 0, 3], [0, 3, 0]):
            year = game.d["song"]["year"]
            line = game.d["line"]
            right = next(i for i in range(len(line) + 1) if self.g.fits(line, i, year))
            for i, p in enumerate(points):
                if p:
                    game.place({"team": i, "gap": right})
            game.lock({}, time_up=True)
            if game.d["phase"] != "won":
                game.next({})
        self.assertEqual(game.d["phase"], "won")
        self.assertEqual(game.view()["standings"], {0: 1, 1: 1, 2: 1})
        result = game.result()
        self.assertEqual(result["winner"], "A & B & C")
        self.assertEqual([p["points"] for p in result["players"]], [3, 3, 3])
        self.assertFalse(game.can_go_on())

    def test_a_bad_song_takes_the_points_back(self):
        game = self.game()
        game.place({"team": 0, "gap": 2})
        game.lock({}, time_up=True)
        game.bad({})
        self.assertEqual([t["points"] for t in game.d["teams"]], [0, 0, 0])
        self.assertEqual((len(game.d["line"]), game.d["phase"]), (3, "guess"))

    def test_moves_of_the_ordinary_game_are_not_known(self):
        for name in ("skip", "buy", "bonus", "no_steal", "unsteal", "go_on"):
            self.assertNotIn(name, self.g.PointsGame.ACTIONS)

    def test_whole_games(self):
        self.g.write_json = lambda *a: None
        for seed in range(40):
            luck = random.Random(seed)
            game = self.g.Game.new(self.settings(*"ABCDEFGH"[:luck.randint(1, 8)], sound=True,
                                                 game="points", goal=luck.choice([10, 15, 20])))
            songs = 0
            while game.d["phase"] != "won":
                for i in range(len(game.d["teams"])):
                    if game.d["phase"] == "guess" and luck.random() < 0.9:
                        game.place({"team": i, "gap": luck.randint(0, len(game.d["line"]))})
                        if luck.random() < 0.9:
                            game.lock({"team": i, "artist": game.d["song"]["artist"], "title": "x"})
                if game.d["phase"] == "guess":
                    game.lock({}, time_up=True)
                songs += 1
                years = [c["year"] for c in game.d["line"]]
                self.assertEqual(years, sorted(years))
                json.dumps([game.d, game.view(), game.result()])
                if game.d["phase"] == "revealed":
                    game.next({})
            self.assertEqual(songs, game.d["settings"]["goal"])
            self.assertEqual(len(game.d["line"]), songs + 1)


class OverTheNetwork(ServerCase):
    def test_a_song_from_two_phones(self):
        self.ask("/api/new", self.settings("A", "B", game="points", goal=10))
        self.assertEqual(self.phone("/api/buy", {})[0], 400)
        for team in (0, 1):
            self.assertEqual(self.phone("/api/place", {"team": team, "gap": 0})[0], 200)
            status, answer = self.phone("/api/lock", {"team": team})
        self.assertEqual(answer["game"]["phase"], "revealed")
        self.assertEqual(len(answer["game"]["scores"]), 2)
        self.assertEqual(self.phone("/api/next", {})[1]["game"]["number"], 2)
        self.assertEqual(self.read("played.json")[0]["points"].keys(), {"A", "B"})


class PointsGaps(Points):
    """Points mode's rules that bug planting on 2027-01-01 showed untested."""

    def test_answers_only_while_guessing_and_next_only_after(self):
        game = self.game("A", "B")
        with self.assertRaises(self.g.Oops):
            game.next({})
        for i in (0, 1):
            game.place({"team": i, "gap": 2})
            game.lock({"team": i})
        self.assertEqual(game.d["phase"], "revealed")
        with self.assertRaises(self.g.Oops):
            game.place({"team": 0, "gap": 1})
        songs = game.d.get("songs", 0)
        game.next({})
        self.assertEqual(game.d.get("songs", 0), songs)             # counted at the reveal

    def test_places_share_and_count(self):
        game = self.game("A", "B", "C")
        for t, p in zip(game.d["teams"], (5, 9, 5)):
            t["points"] = p
        game.d["places"] = [0, 1, 2]
        self.assertEqual(game.standings(), {0: 2, 1: 1, 2: 2})


for _name in [n for n in dir(Points) if n.startswith("test_") and n not in PointsGaps.__dict__]:
    setattr(PointsGaps, _name, None)
