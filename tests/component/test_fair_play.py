"""Fair play: each phone plays for one player; overruling the check is for the main screen."""
from helpers import ServerCase


class FairPlay(ServerCase):
    def setUp(self):
        super().setUp()
        code, answer = self.ask("/api/new", self.settings("Aino", "Mikko", "Liisa", phones="own",
                                                          order="listed", steal=0))
        self.assertEqual(code, 200, answer)
        self.game = self.g.GAME

    def from_phone(self, phone, action, body=None):
        return self.ask("/api/" + action, dict(body or {}, round=self.g.GAME.d["round"]),
                        key="abc234", headers={"X-Phone": phone})

    def turn(self):
        return self.g.GAME.d["teams"][self.g.GAME.d["turn"]]["name"]

    def test_every_action_has_a_rule(self):
        for rules, game in (("classic", self.g.Game), ("points", self.g.PointsGame)):
            self.assertEqual(set(self.g.PHONE_RULES[rules]), set(game.ACTIONS), rules)

    def test_a_phone_plays_only_its_own_turn(self):
        self.assertEqual(self.from_phone("p-aino", "join", {"team": "Aino"})[0], 200)
        self.assertEqual(self.from_phone("p-mikko", "join", {"team": "Mikko"})[0], 200)
        self.assertEqual(self.turn(), "Aino")
        code, answer = self.from_phone("p-mikko", "place", {"gap": 0})
        self.assertEqual((code, answer["error"]), (400, "That is for Aino's phone."))
        self.assertEqual(self.from_phone("p-aino", "place", {"gap": 0})[0], 200)
        self.assertEqual(self.from_phone("p-mikko", "lock", {})[0], 400)
        self.assertEqual(self.from_phone("p-aino", "lock", {})[0], 200)

    def test_a_phone_that_hasnt_chosen_can_only_look(self):
        code, answer = self.from_phone("p-new", "place", {"gap": 0})
        self.assertEqual(answer["error"], "Choose your name on this phone first.")
        self.assertEqual(self.from_phone("p-new", "freeze", {})[0], 200)   # a pause gives nothing
        self.assertEqual(self.from_phone("p-new", "unfreeze", {})[0], 200)

    def test_one_phone_per_player_and_no_switching_later(self):
        self.from_phone("p-aino", "join", {"team": "Aino"})
        code, answer = self.from_phone("p-other", "join", {"team": "Aino"})
        self.assertEqual(answer["error"], "Another phone plays as Aino already.")
        self.assertEqual(self.from_phone("p-aino", "join", {"team": "Liisa"})[0], 200)  # a wrong tap
        self.assertEqual(self.from_phone("p-aino", "join", {"team": "Aino"})[0], 200)   # put right
        self.g.GAME.d["round"] = 2                                                     # later on
        code, answer = self.from_phone("p-aino", "join", {"team": "Mikko"})
        self.assertEqual(answer["error"], "This phone plays as Aino in this game.")

    def test_the_overrule_button_is_on_the_main_screen_only(self):
        self.from_phone("p-aino", "join", {"team": "Aino"})
        g = self.g.GAME
        g.d["phase"] = "revealed"
        for action in ("bonus", "award"):
            code, answer = self.from_phone("p-aino", action, {})
            self.assertEqual((code, answer["error"]), (400, "That is done on the main screen."), action)

    def test_the_phone_is_told_who_it_is(self):
        self.from_phone("p-aino", "join", {"team": "Aino"})
        state = self.ask("/api/state", key="abc234", headers={"X-Phone": "p-aino"})[1]
        self.assertEqual((state["me"], state["may_change"], state["dev"]), ("Aino", True, False))
        self.assertNotIn("phones_tied", state["game"])               # no phone sees another's id
        other = self.ask("/api/state", key="abc234", headers={"X-Phone": "p-x"})[1]
        self.assertIsNone(other["me"])

    def test_a_rematch_keeps_the_phones(self):
        self.from_phone("p-aino", "join", {"team": "Aino"})
        self.g.GAME.d["phase"] = "won"
        self.assertEqual(self.ask("/api/rematch", {})[0], 200)
        self.assertEqual(self.g.phone_player(self.g.GAME, "p-aino"), 0)

    def test_the_main_screen_may_do_everything(self):
        self.assertEqual(self.ask("/api/place", {"gap": 0, "round": self.g.GAME.d["round"]})[0], 200)

    def test_developer_mode(self):
        self.g.DEV["on"] = True
        self.addCleanup(self.g.DEV.update, on=False)
        self.assertEqual(self.from_phone("p-any", "place", {"gap": 0})[0], 200)
        self.g.GAME.d["phase"] = "revealed"
        code, answer = self.from_phone("p-any", "bonus", {})
        self.assertNotEqual(answer.get("error"), "That is done on the main screen.")
        self.assertTrue(self.ask("/api/state", key="abc234")[1]["dev"])

    def test_one_phone_passed_around_plays_for_anybody(self):
        self.ask("/api/new", self.settings("Aino", "Mikko", phones="passed", order="listed"))
        self.assertEqual(self.from_phone("p-shared", "place", {"gap": 0})[0], 200)


class Stealing(ServerCase):
    def test_a_steal_is_only_for_oneself(self):
        self.ask("/api/new", self.settings("Aino", "Mikko", "Liisa", phones="own", order="listed",
                                           tokens=2, steal=30, cards=1))
        g = self.g.GAME
        send = lambda phone, action, body: self.ask(
            "/api/" + action, dict(body, round=g.d["round"]), key="abc234", headers={"X-Phone": phone})
        send("p-a", "join", {"team": "Aino"})
        send("p-m", "join", {"team": "Mikko"})
        send("p-a", "place", {"gap": 0})
        send("p-a", "lock", {})
        g = self.g.GAME
        self.assertEqual(g.d["phase"], "steal")
        code, answer = send("p-m", "place", {"gap": 1, "team": 2})      # for Liisa
        self.assertEqual((code, answer["error"]), (400, "That is for another player's phone."))
        self.assertEqual(send("p-m", "place", {"gap": 1, "team": 1})[0], 200)


class LostPhone(ServerCase):
    """A phone whose browser forgot its id can't join again: the main screen frees the name."""

    def test_the_main_screen_frees_a_lost_phones_name(self):
        self.ask("/api/new", self.settings("Aino", "Mikko", phones="own"))
        send = lambda phone, action, body: self.ask(
            "/api/" + action, dict(body, round=self.g.GAME.d["round"]), key="abc234",
            headers={"X-Phone": phone})
        send("old", "join", {"team": "Aino"})
        self.g.GAME.d["round"] = 3
        self.assertIn("Another phone plays as Aino", send("new", "join", {"team": "Aino"})[1]["error"])
        self.assertEqual(self.phone("/api/free_phone", {"team": "Aino"})[0], 403)  # not from a phone
        self.assertEqual(self.ask("/api/free_phone", {"team": "Aino"})[0], 200)
        self.assertEqual(send("new", "join", {"team": "Aino"})[0], 200)
        self.assertEqual(self.g.phone_player(self.g.GAME, "new"), 0)
        self.assertIsNone(self.g.phone_player(self.g.GAME, "old"))
        self.assertIn("has no phone", self.ask("/api/free_phone", {"team": "Mikko"})[1]["error"])


class PlainRefusals(ServerCase):
    def test_a_request_with_a_missing_field_is_refused_in_plain_words(self):
        self.ask("/api/new", self.settings("Aino", "Mikko"))
        code, answer = self.ask("/api/place", {"round": self.g.GAME.d["round"]})   # no "gap"
        self.assertEqual(code, 400)
        self.assertEqual(answer["error"], "That didn't work. Reload the page and try again.")
        self.assertIn("refused | place | KeyError('gap')", self.read("game_log.txt"))
