"""Score runs: one player, points per song, a speed bonus, and personal bests."""
from helpers import Case, ServerCase


class ScoreRun(Case):
    def setUp(self):
        super().setUp()
        self.silent_player()

    def run_of(self, name="Aino", goal=10, line=(1970, 1980, 1990), year=1985):
        """A score run with its clock running, as when the song has just started."""
        game = self.g.Game.new(self.settings(name, sound=True, game="solo", goal=goal))
        game.d["line"] = [dict(game.d["song"], id=str(y), year=y) for y in line]
        game.d["song"].update(artist="Dingo", title="Autiotalo", year=year, also_artists=[],
                              also_titles=[])
        game.start_clock(120)
        return game

    def answer(self, game, after, gap=2, artist="Dingo", title="Autiotalo"):
        self.clock.sleep(after)
        game.place({"team": 0, "gap": gap})
        game.lock({"team": 0, "artist": artist, "title": title})
        return game.d["scores"][0]

    def test_it_is_points_mode_for_one_player(self):
        s = self.g.clean_settings(self.settings("Aino", game="solo", goal=15))
        self.assertEqual((s["game"], s["solo"], s["goal"]), ("points", True, 15))
        self.refuses("for one player", self.g.clean_settings,
                     self.settings("Aino", "Mikko", game="solo", goal=10))
        self.assertFalse(self.g.clean_settings(self.settings("A", "B", game="points")).get("solo"))

    def test_quick_and_complete_answers_get_more(self):
        for after, speed in ((5, 2), (15, 2), (16, 1), (30, 1), (31, 0)):
            score = self.answer(self.run_of(), after)
            self.assertEqual((score["seconds"], score["speed"], score["points"]),
                             (after, speed, 5 + speed), after)

    def test_only_a_complete_answer_is_quick(self):
        for kw, points in (({"gap": 1}, 3), ({"artist": "?"}, 4), ({"title": ""}, 4)):
            score = self.answer(self.run_of(), 3, **kw)
            self.assertEqual((score["speed"], score["points"]), (0, points), kw)

    def test_pauses_dont_count(self):
        game = self.run_of()
        self.clock.sleep(10)
        game.freeze({})
        self.clock.sleep(300)
        game.unfreeze({})
        score = self.answer(game, 4)
        self.assertEqual((score["seconds"], score["speed"]), (14, 2))

    def test_a_changed_answer_counts_from_the_start(self):
        game = self.run_of()
        self.clock.sleep(5)
        game.place({"team": 0, "gap": 1})
        game.lock({"team": 0, "artist": "x", "title": "y"})   # alone: locking reveals it
        self.assertEqual(game.d["scores"][0]["seconds"], 5)

    def test_time_up_gets_no_bonus(self):
        game = self.run_of()
        game.place({"team": 0, "gap": 2})
        game.name({"team": 0, "artist": "Dingo", "title": "Autiotalo"})
        self.clock.sleep(120)
        game.lock({}, time_up=True)
        self.assertEqual((game.d["scores"][0]["seconds"], game.d["scores"][0]["speed"],
                          game.d["scores"][0]["points"]), (None, 0, 5))

    def test_the_most_points_and_the_end(self):
        game = self.run_of(goal=10)
        self.assertEqual(game.most(), 70)
        self.assertEqual(game.view()["most"], 70)
        self.assertIsNone(game.view()["best"])
        game.d["number"] = 10
        self.answer(game, 1)
        self.assertEqual(game.d["phase"], "won")
        result = game.result()
        self.assertEqual((result["solo"], result["players"][0]["points"]), (True, 7))
        self.assertEqual(self.g.kind_of(result), "Score run, 10 songs")

    def test_points_mode_for_several_has_no_speed(self):
        game = self.g.Game.new(self.settings("A", "B", sound=True, game="points", goal=10))
        game.start_clock(120)
        game.place({"team": 0, "gap": 0})
        game.lock({"team": 0})
        game.place({"team": 1, "gap": 0})
        game.lock({"team": 1})
        self.assertNotIn("speed", game.d["scores"][0])
        self.assertEqual(game.most(), 50)


def run(name, goal, points, when=1_798_000_000, stopped=False):
    r = {"time": when, "game": "points", "goal": goal, "solo": True, "winner": name, "songs": goal,
         "players": [{"name": name, "points": points, "turns": goal, "placed": 1, "place": 1}]}
    if stopped:
        r["stopped"] = True
    return r


class PersonalBests(ServerCase):
    files = {"results.json": [
        run("Aino", 10, 41), run("Aino", 10, 52, when=1_798_100_000), run("Aino", 15, 60),
        run("Ainoo", 10, 55), run("Mikko", 10, 30), run("Mikko", 10, 69, stopped=True),
        {"time": 1_798_000_000, "game": "lightning", "goal": 5, "winner": "Mikko", "songs": 9,
         "players": [{"name": "Mikko", "turns": 4, "placed": 3}, {"name": "Liisa", "turns": 4, "placed": 2}]}]}

    def board(self):
        return self.ask("/api/state")[1]["setup"]["board"]

    def test_bests_per_length_with_the_runs(self):
        solo = {r["name"]: r["best"] for r in self.board()["solo"]}
        self.assertEqual(solo["Aino"], {"10": {"points": 52, "runs": 2}, "15": {"points": 60, "runs": 1}})
        self.assertEqual(solo["Mikko"], {"10": {"points": 30, "runs": 1}})     # stopped runs don't count

    def test_score_runs_stay_out_of_the_leaderboard(self):
        board = self.board()
        self.assertEqual({r["name"]: (r["games"], r["wins"]) for r in board["rows"]},
                         {"Mikko": (1, 1), "Liisa": (1, 0)})
        self.assertEqual(board["games"], 1)

    def test_merged_names_share_their_best(self):
        self.ask("/api/names", {"merge": "Ainoo", "into": "Aino"})
        solo = {r["name"]: r["best"] for r in self.board()["solo"]}
        self.assertEqual(solo["Aino"]["10"], {"points": 55, "runs": 3})
        self.assertEqual(self.g.solo_best("aino", 10)["points"], 55)
        self.ask("/api/names", {"hide": "Mikko"})
        self.assertNotIn("Mikko", {r["name"] for r in self.board()["solo"]})

    def test_the_previous_best_for_the_end_of_a_run(self):
        import time
        when = time.strftime("%Y-%m-%d", time.localtime(1_798_100_000))  # this computer's day
        self.assertEqual(self.g.solo_best("Aino", 10), {"points": 52, "date": when})
        self.assertIsNone(self.g.solo_best("Aino", 20))
        self.assertIsNone(self.g.solo_best("Liisa", 10))


class TimeTrial(Case):
    def setUp(self):
        super().setUp()
        self.silent_player()

    def trial(self, goal=5):
        game = self.g.Game.new(self.settings("Aino", sound=True, game="trial", goal=goal))
        game.start_clock(120)
        return game

    def turn(self, game, after, right=True):
        """Place the song after so many seconds of play, right or wrong."""
        cards, year = game.active["cards"], game.d["song"]["year"]
        good = [i for i in range(len(cards) + 1) if self.g.fits(cards, i, year)]
        bad = [i for i in range(len(cards) + 1) if i not in good]
        self.clock.sleep(after)
        game.place({"gap": good[0] if right or not bad else bad[0]})
        game.lock({})
        if not right and not bad:      # every place was right: make it wrong by hand
            game.active["cards"].pop()

    def next(self, game):
        game.next({})
        game.start_clock(120)

    def test_it_is_a_tile_game_for_one_player(self):
        s = self.g.clean_settings(self.settings("Aino", game="trial", goal=7, tokens=2))
        self.assertEqual((s["game"], s["trial"], s["goal"], s["tokens"], s["cards"], s["steal"]),
                         ("lightning", True, 7, 0, 1, 0))
        self.refuses("time trial is for one player", self.g.clean_settings,
                     self.settings("Aino", "Mikko", game="trial", goal=5))
        game = self.trial()
        self.assertEqual(len(game.active["cards"]), 1)            # one tile to compare with

    def test_the_time_and_the_cost_of_a_wrong_place(self):
        game = self.trial()
        self.turn(game, 12)
        self.assertEqual(game.view()["trial"], {"seconds": 12.0, "wrong": 0, "total": 12.0, "cost": 20})
        self.next(game)
        self.turn(game, 8, right=False)
        trial = game.view()["trial"]
        self.assertEqual((trial["wrong"], trial["total"]), (1, 40.0))   # 12 + 8 + 20

    def test_time_up_counts_the_whole_turn(self):
        game = self.trial()
        self.clock.sleep(120)
        game.lock({}, time_up=True)
        self.assertEqual(game.view()["trial"]["total"], 140.0)          # 120 + 20

    def test_pauses_and_searches_dont_count(self):
        game = self.trial()
        self.clock.sleep(5)
        game.freeze({})
        self.clock.sleep(600)
        game.unfreeze({})
        self.turn(game, 3)
        game.next({})
        self.clock.sleep(30)                                            # looking for the song
        game.start_clock(120)
        self.turn(game, 4)
        self.assertEqual(game.view()["trial"]["total"], 12.0)

    def test_the_goal_ends_it_with_the_time(self):
        game = self.trial(goal=3)
        for n in range(2):
            if n:
                self.next(game)
            self.turn(game, 10)
        self.assertEqual(game.d["phase"], "won")
        result = game.result()
        self.assertEqual((result["trial"], result["seconds"]), (True, 20.0))
        self.assertEqual(self.g.kind_of(result), "Time trial, 3 tiles")
        self.assertIsNone(game.view()["best"])


def trial_run(name, goal, seconds, when=1_798_000_000, stopped=False):
    r = {"time": when, "game": "lightning", "goal": goal, "trial": True, "seconds": seconds,
         "winner": name, "songs": goal, "players": [{"name": name, "tiles": goal, "turns": goal,
                                                     "placed": goal, "place": 1}]}
    if stopped:
        r["stopped"] = True
    return r


class TrialBests(ServerCase):
    files = {"results.json": [trial_run("Aino", 5, 95.5), trial_run("Aino", 5, 71.0, when=1_798_100_000),
                              trial_run("Aino", 7, 140.0), trial_run("Mikko", 5, 40.0, stopped=True),
                              run("Aino", 10, 41)]}

    def test_the_fewest_seconds_are_the_best(self):
        [aino] = self.ask("/api/state")[1]["setup"]["board"]["solo"]
        self.assertEqual(aino["trial"], {"5": {"seconds": 71.0, "runs": 2},
                                         "7": {"seconds": 140.0, "runs": 1}})
        self.assertEqual(aino["best"], {"10": {"points": 41, "runs": 1}})
        self.assertEqual(self.g.solo_best("Aino", 5, trial=True)["seconds"], 71.0)
        self.assertIsNone(self.g.solo_best("Mikko", 5, trial=True))     # it was stopped

    def test_trials_stay_out_of_the_leaderboard(self):
        board = self.ask("/api/state")[1]["setup"]["board"]
        self.assertEqual((board["rows"], board["games"]), ([], 0))


class TrialCountedAsRight(TimeTrial):
    def test_the_wrong_place_costs_nothing_once_counted_as_right(self):
        game = self.trial()
        self.turn(game, 5)
        self.next(game)
        cards, year = game.active["cards"], game.d["song"]["year"]
        bad = [i for i in range(len(cards) + 1) if not self.g.fits(cards, i, year)]
        if not bad:
            self.skipTest("every place fits this song")
        game.place({"gap": bad[0]})
        game.lock({})
        self.assertEqual(game.d["trial"]["wrong"], 1)
        game.award({})
        self.assertEqual(game.d["trial"]["wrong"], 0)
        game.award({})
        self.assertEqual(game.d["trial"]["wrong"], 1)
