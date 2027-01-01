"""Ending a game early: save it for later, continue it, or delete it."""
import os

from helpers import ServerCase


class SavedGames(ServerCase):
    def setUp(self):
        super().setUp()
        self.silent_player()
        self.g.LOBBY["phones"].clear()
        self.ask("/api/new", self.settings("Aino", "Mikko", cards=1, phones="own"))
        self.game = self.g.GAME

    def saved(self):
        return self.ask("/api/state")[1]["setup"]["saved"]

    def test_saved_not_counted_and_continued_where_it_was(self):
        teams = [[c["id"] for c in t["cards"]] for t in self.g.GAME.d["teams"]]
        song = self.g.GAME.d["song"]["id"]
        results = len(self.g.RESULTS)
        self.assertEqual(self.ask("/api/save_game", {})[0], 200)
        self.assertIsNone(self.g.GAME)
        self.assertEqual(len(self.g.RESULTS), results)                 # not counted
        [entry] = self.saved()
        self.assertEqual((entry["players"], entry["how_far"]), (["Aino", "Mikko"], "1 of 5 tiles"))
        self.assertEqual(self.ask("/api/continue_game", {"id": entry["id"]})[0], 200)
        d = self.g.GAME.d
        self.assertEqual([[c["id"] for c in t["cards"]] for t in d["teams"]], teams)
        self.assertEqual(d["song"]["id"], song)
        self.assertEqual(self.saved(), [])                              # it is the game again

    def test_the_phones_choose_again_on_continue(self):
        self.ask("/api/join", {"team": "Aino", "round": self.g.GAME.d["round"]}, key="abc234",
                 headers={"X-Phone": "p1"})
        self.assertEqual(self.g.phone_player(self.g.GAME, "p1"), 0)
        self.ask("/api/save_game", {})
        self.ask("/api/lobby_leave", {}, key="abc234", headers={"X-Phone": "p1"})
        self.ask("/api/continue_game", {"id": self.saved()[0]["id"]})
        self.assertIsNone(self.g.phone_player(self.g.GAME, "p1"))
        self.g.GAME.d["round"] = 5                                      # later in the game
        code, _ = self.ask("/api/join", {"team": "Mikko", "round": 5}, key="abc234",
                           headers={"X-Phone": "p1"})
        self.assertEqual(code, 200)                                     # a fresh choice

    def test_not_while_another_game_is_on(self):
        self.ask("/api/save_game", {})
        saved = self.saved()[0]["id"]
        self.ask("/api/new", self.settings("Liisa", "Pekka"))
        self.assertEqual(self.ask("/api/continue_game", {"id": saved})[1]["error"],
                         "Finish or end the game first.")

    def test_delete_keep_ten_and_only_the_main_screen(self):
        self.assertEqual(self.phone("/api/save_game", {})[0], 403)
        self.ask("/api/save_game", {})
        saved = self.saved()[0]["id"]
        self.assertEqual(self.phone("/api/delete_saved", {"id": saved})[0], 403)
        self.assertEqual(self.ask("/api/continue_game", {"id": "../../results.json"})[1]["error"],
                         "No such saved game.")
        self.ask("/api/delete_saved", {"id": saved})
        self.assertEqual(self.saved(), [])
        folder = os.path.join(self.folder, "data", "saved_games")
        for n in range(12):
            with open(os.path.join(folder, "2026010%d-%06d.json" % (1, n)), "w") as f:
                f.write("{}")
        self.ask("/api/new", self.settings("Aino", "Mikko"))
        self.ask("/api/save_game", {})
        self.assertEqual(len(os.listdir(folder)), 10)

    def test_nothing_to_save(self):
        self.ask("/api/quit", {})
        self.assertIn("no game in progress", self.ask("/api/save_game", {})[1]["error"])

    def test_thrown_away_not_counted_nor_saved(self):
        self.g.GAME.d["songs"] = 3                                      # it had got going
        results = len(self.g.RESULTS)
        self.assertEqual(self.phone("/api/discard_game", {})[0], 403)  # the main screen only
        self.assertEqual(self.ask("/api/discard_game", {})[0], 200)
        self.assertIsNone(self.g.GAME)
        self.assertEqual(len(self.g.RESULTS), results)
        self.assertEqual(self.saved(), [])
        self.assertIn("thrown away | Aino, Mikko", self.read("game_log.txt"))
        self.assertIn("no game to throw away", self.ask("/api/discard_game", {})[1]["error"])
