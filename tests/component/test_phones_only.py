"""Two to four phones, each its own player, and no main screen: every game can be played on."""
import collections, random
from helpers import ServerCase


class PhonesOnly(ServerCase):
    def setUp(self):
        super().setUp()
        self.silent_player()
    def test_games_finish_from_phones_alone(self):
        refused, stuck = collections.Counter(), []
        for seed in range(8):
            luck = random.Random(seed)
            names = ["Aino", "Mikko", "Liisa", "Pekka"][:luck.randint(2, 4)]
            game_kind = luck.choice(["lightning", "points"])
            code, a = self.ask("/api/new", self.settings(*names, phones="own", tokens=2, cards=1,
                                                          steal=15, goal=3, sound=True,
                                                          everyone=luck.random() < 0.5, game=game_kind))
            assert code == 200, a
            def send(i, action, body=None):
                g = self.g.GAME
                return self.ask("/api/" + action, dict(body or {}, round=g.d["round"]),
                                key="abc234", headers={"X-Phone": "p%d" % i})
            for i, n in enumerate(names):
                assert send(i, "join", {"team": n})[0] == 200
            for step in range(1500):
                g = self.g.GAME
                if g.d["phase"] == "won":
                    break
                i = luck.randrange(len(names))
                ph = g.d["phase"]
                n_cards = len(g.active["cards"])
                if game_kind == "points":
                    choices = [("place", {"gap": luck.randint(0, n_cards), "team": i}),
                               ("lock", {"team": i}), ("name", {"team": i, "artist": "x", "title": "y"}),
                               ("reveal", {}), ("next", {})]
                else:
                    choices = [("place", {"gap": luck.randint(0, n_cards)}),
                               ("place", {"gap": luck.randint(0, n_cards), "team": i}),
                               ("lock", {}), ("no_steal", {"team": i}), ("reveal", {}), ("next", {}),
                               ("go_on", {}), ("name", {"artist": "x", "title": "y"})]
                action, body = luck.choice(choices)
                code, answer = send(i, action, body)
                if code != 200:
                    refused[(action, answer.get("error", "")[:60])] += 1
            else:
                stuck.append((seed, game_kind, self.g.GAME.d["phase"]))
        self.assertEqual(stuck, [])
