"""The record of every action (src/62_record.py): a game played again from it is the same game."""
import importlib.util
import json
import os
import random
import shutil
import tempfile
import time
import types
from helpers import ROOT, Case, ServerCase, load

spec = importlib.util.spec_from_file_location("replay_record", os.path.join(ROOT, "dev", "replay_record.py"))
again = importlib.util.module_from_spec(spec)
spec.loader.exec_module(again)

FOLDER = "game_records"


def alike(test, a, b, where="game"):
    """The same, but for the milliseconds between an action and its line in the record."""
    if isinstance(a, dict) and isinstance(b, dict):
        test.assertEqual(sorted(a), sorted(b), where)
        for k in a:
            alike(test, a[k], b[k], "%s.%s" % (where, k))
    elif isinstance(a, list) and isinstance(b, list):
        test.assertEqual(len(a), len(b), where)
        for i, (x, y) in enumerate(zip(a, b)):
            alike(test, x, y, "%s[%d]" % (where, i))
    elif isinstance(a, float) or isinstance(b, float):
        test.assertAlmostEqual(a, b, delta=0.5, msg=where)
    else:
        test.assertEqual(a, b, where)


class Recorded:
    def record_files(self):
        folder = self.path(FOLDER)
        return sorted(os.listdir(folder)) if os.path.isdir(folder) else []

    def lines(self, name=None):
        return again.read_record(os.path.join(self.path(FOLDER), name or self.record_files()[-1]))

    def replayed(self, lines):
        folder = tempfile.mkdtemp(prefix="songster")
        self.addCleanup(shutil.rmtree, folder, True)
        return again.replay(load("songster", folder), lines)

    def same_game(self, lines=None):
        game, different = self.replayed(lines or self.lines())
        self.assertEqual(different, [])
        now = {k: v for k, v in self.g.GAME.d.items() if k not in self.g.NOT_RECORDED}
        alike(self, json.loads(json.dumps(now)), json.loads(json.dumps(game.d)))


class PlayedAgain(Recorded, ServerCase):
    def setUp(self):
        super().setUp()
        self.silent_player()

    def test_random_games_are_the_same_when_played_again(self):
        """Every kind of game and every action, pressed at random, also the clock running out,
        a song that begins to play and one that can't be found."""
        self.one_link = []
        seen, g, ahead = set(), self.g, [0]
        g.time = types.SimpleNamespace(time=lambda: time.time() + ahead[0], sleep=time.sleep,
                                       strftime=time.strftime, localtime=time.localtime)
        for seed in range(24):
            luck = random.Random(seed)
            kind = ["classic", "lightning", "points", "solo", "trial", "lightning"][seed % 6]
            n = 1 if kind in ("solo", "trial") else luck.randint(2, 4)
            code, answer = self.ask("/api/new", self.settings(
                *["Aino", "Mikko", "Liisa", "Pekka"][:n], game=kind, sound=True, goal=luck.choice([2, 3]),
                tokens=2, cards=luck.choice([0, 1]), everyone=luck.random() < .5, steal=15,
                equal=luck.random() < .5, partial=luck.choice(["", "half"])))
            self.assertEqual(code, 200, answer)
            g.GAME.d["began"] = 1000 + seed  # many games in one second: each in its own file
            for team in g.GAME.d["teams"]:
                team["tokens"] = 4 if kind in ("classic", "lightning") else 0  # enough to buy and steal
            g.record_begins(g.GAME)
            for _ in range(100):
                d = g.GAME.d
                what = luck.choice(sorted(g.GAME.ACTIONS) + ["lock", "place", "next", "time", "heard", "missing"])
                right = sum(c["year"] <= d["song"]["year"] for c in g.GAME.active["cards"])
                if d["phase"] == "steal" and luck.random() < .7:
                    what = luck.choice(["place", "unsteal", "no_steal"])
                elif d["phase"] == "won" and luck.random() < .7:
                    what = "go_on"
                if what == "time":
                    if d["deadline"] and not d.get("paused"):
                        ahead[0] += d["deadline"] - g.time.time() + 1
                        g.check_time()
                elif what == "heard":
                    g.song_started(d["song"]["id"], 30, d["song"]["title"], "Somebody Else")
                elif what == "missing":
                    g.replace_missing(d["song"]["id"], "not found", remember=False)
                else:
                    self.ask("/api/" + what, {
                        "round": d["round"], "reason": "x",
                        "gap": luck.choice([right, right, luck.randint(0, 3)]),
                        "artist": luck.choice(["", d["song"]["artist"], "x"]),
                        "title": luck.choice(["", d["song"]["title"], "y"]), "half": luck.random() < .3,
                        **({"team": luck.randrange(n)} if kind in ("points", "solo") or luck.random() < .4
                            or what in ("unsteal", "no_steal") else {})})
            lines = again.read_record(g.RECORD["file"])
            seen |= {x["do"] for x in lines}
            with self.subTest(seed=seed, kind=kind):
                self.same_game(lines)
        self.assertEqual((g.Game.ACTIONS | g.PointsGame.ACTIONS | {"time up", "heard", "missing"}) - seen,
                         {"go_on"})  # it has a test of its own below

    def test_playing_on_for_the_next_places(self):
        self.ask("/api/new", self.settings("Aino", "Mikko", "Liisa", goal=2, cards=1))
        for action in ("place", "lock", "go_on"):
            d = self.g.GAME.d
            self.assertEqual(self.ask("/api/" + action, {
                "gap": sum(c["year"] <= d["song"]["year"] for c in self.g.GAME.active["cards"])})[0], 200)
        self.assertEqual((self.g.GAME.d["places"], self.g.GAME.d["phase"]), ([0], "guess"))
        self.assertEqual(self.lines()[-1]["do"], "go_on")
        self.same_game()

    def test_a_replay_that_goes_differently_says_where(self):
        self.ask("/api/new", self.settings(cards=1))
        self.ask("/api/place", {"gap": 1})
        self.ask("/api/lock", {})
        lines = self.lines()
        lines[1]["after"]["gap"] = 0
        _, different = self.replayed(lines)
        self.assertEqual(different, ["line 2: after place, gap is 1, it was 0"])

    def test_whose_phone_and_no_ids_or_keys(self):
        self.ask("/api/new", self.settings("Aino", "Mikko", phones="own", cards=1))
        phone = {"key": "abc234", "headers": {"X-Phone": "secret-id-1"}}
        self.assertEqual(self.ask("/api/join", {"team": "Mikko", "key": "abc234"}, **phone)[0], 200)
        self.g.GAME.d["turn"] = 1
        self.assertEqual(self.ask("/api/place", {"gap": 0, "junk": "x"}, **phone)[0], 200)
        self.ask("/api/place", {"gap": 1})
        self.assertEqual([(x["do"], x.get("by"), x.get("with")) for x in self.lines()[1:]],
                         [("join", 1, {"team": "Mikko"}), ("place", 1, {"gap": 0}),
                          ("place", "screen", {"gap": 1})])
        with open(self.g.RECORD["file"], encoding="utf-8") as f:
            text = f.read()
        self.assertNotIn("secret-id-1", text)
        self.assertNotIn("abc234", text)

    def test_a_game_saved_for_later_goes_on_in_its_own_record(self):
        """Its actions went into the record of the game that was played in between."""
        self.ask("/api/new", self.settings("Aino", "Mikko", cards=1))
        self.g.GAME.d["began"] = 1000
        self.g.record_begins(self.g.GAME)
        self.ask("/api/place", {"gap": 0})
        self.ask("/api/save_game", {})
        self.ask("/api/new", self.settings("Liisa", "Pekka", cards=1))
        between = os.path.basename(self.g.RECORD["file"])
        self.ask("/api/quit", {})
        self.ask("/api/continue_game", {"id": self.g.saved_games()[0]["id"]})
        self.ask("/api/place", {"gap": 1})
        self.ask("/api/lock", {})
        self.assertEqual([x["do"] for x in self.lines("game-1000.jsonl")],
                         ["new", "place", "saved", "open", "place", "lock"])
        self.assertEqual([x["do"] for x in self.lines(between)], ["new", "quit"])
        self.same_game(self.lines("game-1000.jsonl"))

    def test_a_game_thrown_away_ends_its_record(self):
        self.ask("/api/new", self.settings(cards=1))
        self.ask("/api/discard_game", {})
        self.assertEqual([x["do"] for x in self.lines()], ["new", "thrown away"])
        self.assertIsNone(self.g.RECORD["file"])

    def test_what_was_refused_is_not_there(self):
        self.ask("/api/new", self.settings(cards=1))
        self.assertEqual(self.ask("/api/reveal", {})[0], 400)
        self.assertEqual(self.ask("/api/place", {"gap": 99})[0], 400)
        self.assertEqual([x["do"] for x in self.lines()], ["new"])

    def test_the_game_goes_on_when_the_record_cant_be_written(self):
        with open(self.path(FOLDER), "w") as f:
            f.write("a file where the folder should be")
        self.assertEqual(self.ask("/api/new", self.settings(cards=1))[0], 200)
        self.assertEqual(self.ask("/api/place", {"gap": 0})[0], 200)


class Files(Recorded, Case):
    def test_the_newest_ten_games_stay(self):
        for n in range(12):
            game = self.g.Game.new(self.settings())
            game.d["began"] = 1000 + n
            self.g.record_begins(game)
            os.utime(self.g.RECORD["file"], (1000 + n, 1000 + n))
        self.assertEqual(self.record_files(), ["game-%d.jsonl" % n for n in range(1002, 1012)])

    def test_a_restart_goes_on_in_the_same_file(self):
        game = self.g.GAME = self.g.Game.new(self.settings(cards=1))
        self.g.record_begins(game)
        self.g.record_begins(self.g.open_game(json.loads(json.dumps(game.d))), "open")
        self.assertEqual([x["do"] for x in self.lines()], ["new", "open"])
        self.same_game()
