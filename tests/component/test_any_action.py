"""Random actions at random moments in many settings: the rules always hold, and only refusals fail.
Built from the deep testing of 2027-01-01 (run it with more seeds by hand: SEEDS below)."""
import copy, json, random, traceback
from helpers import Case

SEEDS = 40
PHASES = {"guess", "steal", "revealed", "won"}


class Monkey(Case):
    def setUp(self):
        super().setUp()
        self.silent_player()

    def test_monkey(self):
        g = self.g
        g.write_json = lambda *a: None
        bugs = {}
        for seed in range(SEEDS):
            luck = random.Random(seed)
            game_kind = luck.choice(["classic", "classic", "lightning", "points", "solo", "trial"])
            n = 1 if game_kind in ("solo", "trial") else luck.randint(2, 5)
            raw = dict(self.settings(*"ABCDE"[:n], sound=True, tokens=luck.choice([0, 1, 2]),
                                     cards=luck.choice([0, 1]), goal=luck.choice([2, 3, 5]),
                                     equal=luck.random() < 0.7, everyone=luck.random() < 0.4,
                                     earn=luck.choice(["names", "all"]),
                                     partial=luck.choice(["", "half"]),
                                     steal=luck.choice([0, 15]), rising=luck.choice(["", "grow"])),
                       game=game_kind)
            g.HISTORY.clear(); g.BAD.clear()
            try:
                game = g.Game.new(raw)
            except g.Oops:
                continue
            for step in range(150):
                d = game.d
                if d["phase"] == "won" and luck.random() < 0.7:
                    break
                action = luck.choice(sorted(game.ACTIONS))
                teams = len(d["teams"])
                r = {"gap": luck.randint(-1, 8), "team": luck.choice([None, *range(teams), teams]),
                     "artist": luck.choice(["", d["song"]["artist"], "x"]),
                     "title": luck.choice(["", d["song"]["title"], "y"]),
                     "half": luck.random() < 0.3, "reason": "x"}
                r = {k: v for k, v in r.items() if v is not None or luck.random() < 0.5}
                trial = g.open_game(copy.deepcopy(d))
                try:
                    getattr(trial, action)(r)
                except (g.Oops, KeyError, TypeError, ValueError):
                    continue  # refused; the server turns missing fields into a plain refusal
                except Exception as e:
                    key = "%s %s: %s" % (game_kind, action, repr(e)[:90])
                    bugs.setdefault(key, (seed, step, traceback.format_exc()[-700:]))
                    continue
                game = trial
                d = game.d
                problems = []
                if d["phase"] not in PHASES:
                    problems.append("phase %r" % d["phase"])
                for t in d["teams"]:
                    if not 0 <= t["tokens"] <= 5 or (t["tokens"] * 2) % 1:
                        problems.append("tokens %r" % t["tokens"])
                    ys = [c["year"] for c in t["cards"]]
                    if ys != sorted(ys):
                        problems.append("timeline out of order")
                ids = [c["id"] for t in d["teams"] for c in t["cards"]] + [c["id"] for c in d.get("line", [])]
                if len(ids) != len(set(ids)):
                    problems.append("a card twice")
                try:
                    json.dumps([d, game.view()])
                    g.open_game(json.loads(json.dumps(d))).view()
                    if d["phase"] in ("revealed", "won"):
                        g.played_song(game)
                    if d["phase"] == "won":
                        game.result()
                except Exception as e:
                    problems.append("save/view/result: %r" % e)
                for p in problems:
                    key = "%s after %s: %s" % (game_kind, action, p)
                    bugs.setdefault(key, (seed, step, ""))
        self.assertEqual({k: v[:2] for k, v in bugs.items()}, {})
