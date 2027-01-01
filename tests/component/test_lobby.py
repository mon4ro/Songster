"""The lobby: phones choose their names before the game, and are tied to them at the start."""
from helpers import ServerCase


class Lobby(ServerCase):
    def setUp(self):
        super().setUp()
        self.silent_player()
        self.g.LOBBY["phones"].clear()

    def phone_says(self, phone, action, body=None):
        return self.ask("/api/" + action, body or {}, key="abc234", headers={"X-Phone": phone})

    def phone_sees(self, phone):
        return self.ask("/api/state", key="abc234", headers={"X-Phone": phone})[1]

    def test_names_come_to_the_main_screen_and_the_phones_are_tied_at_the_start(self):
        self.assertEqual(self.phone_says("p1", "lobby_join", {"name": "  Aino  "})[0], 200)
        self.assertEqual(self.phone_says("p2", "lobby_join", {"name": "Mikko"})[0], 200)
        self.assertEqual(self.phone_sees("p1")["lobby"]["me"], "Aino")
        joined = self.ask("/api/state")[1]["setup"]["lobby"]["joined"]
        self.assertEqual(joined, ["Aino", "Mikko"])
        self.assertEqual(self.ask("/api/new", self.settings("Aino", "Mikko", "Liisa", phones="own"))[0], 200)
        self.assertEqual(self.g.phone_player(self.g.GAME, "p1"), 0)
        self.assertEqual(self.g.phone_player(self.g.GAME, "p2"), 1)
        self.assertEqual(self.g.LOBBY["phones"], {})
        self.assertEqual(self.phone_sees("p1")["me"], "Aino")          # no need to choose again

    def test_one_phone_per_name_and_changing(self):
        self.phone_says("p1", "lobby_join", {"name": "Aino"})
        code, answer = self.phone_says("p2", "lobby_join", {"name": "aino"})
        self.assertEqual((code, answer["error"]), (400, "Another phone is Aino already."))
        self.assertNotIn("Aino", self.phone_sees("p2")["lobby"]["recent"])
        self.phone_says("p1", "lobby_join", {"name": "Liisa"})             # a wrong tap
        self.assertEqual(self.ask("/api/state")[1]["setup"]["lobby"]["joined"], ["Liisa"])
        self.phone_says("p1", "lobby_leave")
        self.assertEqual(self.ask("/api/state")[1]["setup"]["lobby"]["joined"], [])
        self.assertEqual(self.phone_says("p1", "lobby_join", {"name": "  "})[1]["error"], "Write your name first.")

    def test_the_main_screen_takes_a_name_away(self):
        self.phone_says("p1", "lobby_join", {"name": "Aino"})
        self.assertEqual(self.phone_says("p2", "lobby_remove", {"name": "Aino"})[0], 403)
        self.assertEqual(self.ask("/api/lobby_remove", {"name": "aino"})[0], 200)
        self.assertIsNone(self.phone_sees("p1")["lobby"]["me"])

    def test_recent_players_newest_first_merged_and_never_hidden(self):
        g = self.g
        g.RESULTS[:] = [{"players": [{"name": "Old"}, {"name": "Ainoo"}]},
                        {"players": [{"name": "Mikko"}, {"name": "test1"}]}]
        g.NAMES.update(merged={"Ainoo": "Aino"}, hidden=["test1"])
        self.assertEqual(g.recent_players(), ["Mikko", "Old", "Aino"])

    def test_closed_while_a_game_is_on(self):
        self.ask("/api/new", self.settings("Aino", "Mikko"))
        code, answer = self.phone_says("p1", "lobby_join", {"name": "Aino"})
        self.assertIn("The game has started", answer["error"])
        self.assertNotIn("lobby", self.phone_sees("p1"))

    def test_after_a_game_the_phones_stay_in_for_the_next(self):
        self.phone_says("p1", "lobby_join", {"name": "Aino"})
        self.ask("/api/new", self.settings("Aino", "Mikko", phones="own"))
        self.ask("/api/quit", {})
        self.assertEqual(self.phone_sees("p1")["lobby"]["me"], "Aino")
        self.assertEqual(self.ask("/api/state")[1]["setup"]["lobby"]["joined"], ["Aino"])
