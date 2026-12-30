"""Hundreds of whole games with random moves: things that must always hold."""
import json
import random

from helpers import Case


class RandomGames(Case):
    def setUp(self):
        super().setUp()
        self.silent_player()

    def test_always_true(self):
        for seed in range(150):
            with self.subTest(seed=seed):
                self.play(random.Random(seed))

    def play(self, luck):
        g = self.g
        g.HISTORY.clear()
        g.BAD.clear()
        g.write_json = lambda *a: None
        game = g.Game.new(self.settings(*"ABCDE"[:luck.randint(1, 5)], sound=True,
                                        tokens=luck.randint(0, 2), cards=luck.randint(0, 1),
                                        goal=luck.choice([3, 5, 10])))
        seen, turns = {game.d["song"]["id"]}, 0
        while game.d["phase"] != "won":
            turns += 1
            self.assertLess(turns, 2000, "the game never ends")
            n, year = len(game.active["cards"]), game.d["song"]["year"]
            right = [i for i in range(n + 1) if g.fits(game.active["cards"], i, year)]
            roll = luck.random()
            if roll < 0.05:
                game.swap({})
                continue
            if roll < 0.15:
                game.freeze({})
                game.unfreeze({})
            if roll > 0.9 and n:
                game.lock({}, time_up=True)
            else:
                game.place({"gap": luck.choice(right) if luck.random() < 0.6 else
                            luck.randint(0, n)})
                game.lock({"artist": luck.choice([game.d["song"]["artist"], "x", ""]),
                           "title": game.d["song"]["title"]})
            while game.d["phase"] == "steal":
                who = luck.choice(game.thieves())
                try:
                    if luck.random() < 0.4:
                        game.place({"gap": luck.randint(0, n), "team": who})
                    else:
                        game.no_steal({"team": who})
                except g.Oops:
                    pass
            for t in game.d["teams"]:
                years = [c["year"] for c in t["cards"]]
                self.assertEqual(years, sorted(years))
                self.assertTrue(0 <= t["tokens"] <= 5)
                self.assertLessEqual(len(years), game.d["settings"]["goal"])
            ids = [c["id"] for t in game.d["teams"] for c in t["cards"]]
            self.assertEqual(len(ids), len(set(ids)))
            json.dumps([game.d, game.view()])
            if game.d["phase"] == "revealed":
                if luck.random() < 0.03:
                    before = json.dumps(game.d["before"])
                    game.bad({"reason": "x"})
                    self.assertEqual(json.dumps(game.d["teams"]), before)
                else:
                    game.next({})
                self.assertNotIn(game.d["song"]["id"], seen)
                seen.add(game.d["song"]["id"])
        result = game.result()
        self.assertIn(result["winner"], [p["name"] for p in result["players"]])
        self.assertEqual(max(p["tiles"] for p in result["players"]), game.d["settings"]["goal"])

    def test_childrens_games_come_to_an_end(self):
        """Many games in a row, so that all 50 songs run out and come again."""
        luck = random.Random(5)
        for n in range(12):
            game = self.g.Game.new(self.settings("Aino", "Mikko", "Liisa", sound=True, kids=True,
                                                 goal=luck.choice([3, 5, 15])))
            for _ in range(200):
                if game.d["phase"] == "won":
                    break
                self.assertTrue(self.g.SONGS[game.d["song"]["id"]]["kids"])
                if game.active["cards"]:
                    game.place({"gap": luck.randint(0, len(game.active["cards"]))})
                game.lock({})
                if game.d["phase"] == "steal":
                    game.reveal({})
                if game.d["phase"] == "revealed":
                    game.next({})
            self.assertEqual(game.d["phase"], "won")
            self.assertLessEqual(max(len(t["cards"]) for t in game.d["teams"]), 5)

    def test_playing_on_always_ends_with_everyone_placed(self):
        for seed in range(60):
            with self.subTest(seed=seed):
                luck = random.Random(seed)
                self.g.HISTORY.clear()
                names = "ABCDEF"[:luck.randint(2, 6)]
                game = self.g.Game.new(self.settings(*names, sound=True, goal=luck.choice([3, 5]),
                                                     tokens=luck.randint(0, 2), cards=luck.randint(0, 1),
                                                     earn="names"))
                self.g.write_json = lambda *a: None
                for _ in range(3000):
                    if game.d["phase"] == "won":
                        if not game.can_go_on():
                            break
                        game.go_on({})
                    self.assertNotIn(game.d["turn"], game.d["places"])
                    if game.active["tokens"] > 2 and luck.random() < 0.5:
                        game.buy({})
                    else:
                        if game.active["cards"]:
                            game.place({"gap": luck.randint(0, len(game.active["cards"]))})
                        song = game.d["song"]
                        game.lock({"artist": song["artist"], "title": song["title"]})
                        while game.d["phase"] == "steal":
                            who = luck.choice(game.thieves())
                            self.assertNotIn(who, game.d["places"])
                            try:
                                game.place({"team": who, "gap": luck.randint(
                                    0, len(game.active["cards"]))})
                            except self.g.Oops:
                                game.no_steal({"team": who})
                    if game.d["phase"] == "revealed":
                        game.next({})
                    self.assertTrue(all(0 <= t["tokens"] <= 5 for t in game.d["teams"]))
                self.assertEqual(sorted(game.d["places"]), list(range(len(names))))
                for i, t in enumerate(game.d["teams"]):
                    if i != game.d["places"][-1]:
                        self.assertEqual(len(t["cards"]), game.d["settings"]["goal"])

    def test_no_repeats_over_five_evenings_games(self):
        ids = []
        for _ in range(5):
            game = self.g.Game.new(self.settings("A", "B", sound=True))
            for _ in range(12):
                ids.append(game.d["song"]["id"])
                game.swap({})
        self.assertEqual(len(ids), len(set(ids)))

    def test_equal_turns_with_steals_and_know_it_alls(self):
        """The new default rules, to the last place: everyone gets as many turns, and it ends."""
        self.g.write_json = lambda *a: None
        for seed in range(150):
            with self.subTest(seed=seed):
                luck = random.Random(seed)
                self.g.HISTORY.clear()
                game = self.g.Game.new(self.settings(
                    *"ABCDEF"[:luck.randint(2, 6)], sound=True, goal=luck.choice([3, 5]), equal=True,
                    order="start", everyone=True, tokens=2, cards=1))
                played_on = False
                playing = lambda: [t["stats"]["turns"] for i, t in enumerate(game.d["teams"])
                                   if i not in game.d["places"]]
                for _ in range(3000):
                    if game.d["phase"] == "won":
                        tiles = [len(t["cards"]) for t in game.d["teams"]]
                        if not played_on:  # the winner has more than anybody else
                            self.assertEqual(tiles.count(max(tiles)), 1)
                            self.assertEqual(max(tiles), tiles[game.d["places"][0]])
                        if not game.can_go_on():
                            break
                        game.go_on({})
                        played_on = True
                    song, n = game.d["song"], len(game.active["cards"])
                    self.assertNotIn(game.d["turn"], game.d["places"])
                    if not game.d["lap"] and not game.d["tied"] and not game.d["places"]:
                        self.assertLessEqual(max(playing()) - min(playing()), 1)
                    for i in range(len(game.d["teams"])):
                        if i != game.d["turn"] and luck.random() < 0.3:
                            game.name({"team": i, "artist": song["artist"], "title": song["title"]})
                    game.place({"gap": luck.randint(0, n)})
                    game.lock({"artist": song["artist"], "title": song["title"]})
                    while game.d["phase"] == "steal":
                        who = luck.choice(game.thieves())
                        try:
                            game.place({"team": who, "gap": luck.randint(0, n)})
                        except self.g.Oops:
                            game.no_steal({"team": who})
                    json.dumps([game.d, game.view(), game.result()])
                    if luck.random() < 0.05:
                        game.bad({})
                    elif game.d["phase"] == "revealed":
                        game.next({})
                self.assertEqual(sorted(game.d["places"]), list(range(len(game.d["teams"]))))
