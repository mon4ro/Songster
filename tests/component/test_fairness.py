"""Who starts, rounds played to their end, and extra songs when several are level."""
import random
from collections import Counter

from helpers import Case


class Fair(Case):
    def setUp(self):
        super().setUp()
        self.silent_player()

    def game(self, *teams, **changes):
        return self.g.Game.new(self.settings(*teams, **dict(
            {"sound": True, "equal": True, "order": "listed", "goal": 3}, **changes)))

    def turn(self, game, right=True):
        """The one at turn gets the tile, or doesn't."""
        cards, year = game.active["cards"], game.d["song"]["year"]
        if right:
            game.place({"gap": next(i for i in range(len(cards) + 1)
                                    if self.g.fits(cards, i, year))})
        game.lock({}, time_up=True)
        if not right and game.d["result"]["right"]:   # an empty board: any place is right
            game.active["cards"].pop()
        if game.d["phase"] == "steal":
            game.reveal({})

    def tiles(self, game, *counts):
        for t, n in zip(game.d["teams"], counts):
            t["cards"] = [dict(game.d["song"], id="%s%d" % (t["name"], i), year=1950 + i)
                          for i in range(n)]
        game.d["gap"] = None

    def round(self, game, *rights):
        """One turn for each; returns who had them."""
        who = []
        for n, right in enumerate(rights):
            if n:
                game.next({})
            who.append(game.active["name"])
            self.turn(game, right)
        return "".join(who)


class Start(Fair):
    def test_everybody_starts_equally_often(self):
        starts = Counter(self.game("A", "B", "C", "D", order="start").active["name"]
                         for _ in range(400))
        self.assertEqual(set(starts), set("ABCD"))
        self.assertGreater(min(starts.values()), 60)

    def test_turns_follow_the_list_from_the_first_player(self):
        game = self.game("A", "B", "C", order="start", goal=20)
        names = []
        for _ in range(9):
            names.append(game.active["name"])
            self.turn(game)
            game.next({})
        self.assertIn("".join(names), ["ABC" * 3, "BCA" * 3, "CAB" * 3])

    def test_random_order_and_as_listed(self):
        orders = {"".join(t["name"] for t in self.game("A", "B", "C", order="random").d["teams"])
                  for _ in range(60)}
        self.assertEqual(len(orders), 6)
        self.assertEqual({self.game("A", "B", "C").active["name"] for _ in range(20)}, {"A"})


class EqualTurns(Fair):
    def test_the_round_is_played_to_its_end(self):
        """By those who can still reach the goal."""
        game = self.game("A", "B", "C")
        self.tiles(game, 2, 2, 2)
        self.turn(game)                                      # A has 3 tiles
        self.assertEqual(game.d["phase"], "revealed")
        self.assertEqual(game.d["places"], [])
        game.next({})
        self.turn(game, False)
        self.assertEqual(game.d["phase"], "revealed")
        game.next({})
        self.turn(game, False)
        self.assertEqual((game.d["phase"], game.d["places"]), ("won", [0]))
        self.assertEqual([t["stats"]["turns"] for t in game.d["teams"]], [1, 1, 1])

    def test_the_last_player_wins_at_once(self):
        game = self.game("A", "B")
        self.tiles(game, 0, 2)
        self.assertEqual(self.round(game, True, True), "AB")
        self.assertEqual((game.d["phase"], game.d["places"]), ("won", [1, 0]))

    def test_more_tiles_beat_the_goal(self):
        """With steals somebody can go past the goal in the same round."""
        game = self.game("A", "B")
        self.tiles(game, 2, 3)
        self.round(game, True, True)
        self.assertEqual(game.d["places"], [1, 0])

    def test_level_players_get_extra_songs_until_one_leads(self):
        game = self.game("A", "B", "C", "D")
        self.tiles(game, 2, 0, 2, 0)
        self.assertEqual(self.round(game, True, True), "AC")    # B and D can't reach 3
        self.assertEqual((game.d["phase"], game.d["tied"]), ("revealed", [0, 2]))
        for rights in ([True, True], [False, False]):        # still level
            game.next({})
            self.assertEqual(self.round(game, *rights), "AC")
            self.assertEqual(game.d["tied"], [0, 2])
        game.next({})
        self.assertEqual(self.round(game, False, True), "AC")
        # A is still far ahead of B and D, so the second place is clear as well.
        self.assertEqual((game.d["phase"], game.d["places"]), ("won", [2, 0]))
        self.assertTrue(game.can_go_on())

    def test_only_level_players_steal_during_extra_songs(self):
        game = self.game("A", "B", "C", tokens=2)
        self.tiles(game, 2, 0, 2)
        self.round(game, True, True)
        game.next({})
        for t in game.d["teams"]:
            t["tokens"] = 2
        game.lock({}, time_up=True)
        self.assertEqual(game.thieves(), [2])

    def test_playing_on_after_the_winner(self):
        game = self.game("A", "B", "C", "D")
        self.tiles(game, 2, 0, 0, 0)
        self.round(game, True)                               # nobody else can reach 3
        self.assertEqual((game.d["places"], game.d["phase"]), ([0], "won"))
        self.assertTrue(game.can_go_on())
        game.go_on({})
        self.assertEqual(self.round(game, True, True, True), "BCD")
        self.assertFalse(game.d["phase"] == "won")
        self.tiles(game, 3, 2, 1, 1)
        game.next({})
        self.round(game, True, True, True)
        self.assertEqual((game.d["places"], game.d["phase"]), ([0, 1], "revealed"))

    def test_a_bad_song_gives_the_same_turn_again(self):
        game = self.game("A", "B")
        self.tiles(game, 2, 2)
        self.turn(game)
        game.next({})
        self.turn(game, False)
        self.assertEqual(game.d["phase"], "won")
        game.bad({"reason": "x"})
        self.assertEqual((game.d["phase"], game.active["name"], game.d["places"]), ("guess", "B", []))
        self.assertEqual(game.d["songs"], 1)
        self.turn(game, False)
        self.assertEqual(game.d["places"], [0, 1])

    def test_no_turn_without_a_chance(self):
        """Two reached 5 tiles in one round; the third had 3 and used to play alone."""
        game = self.game("Aino", "Mikko", "Liisa", goal=5)
        self.tiles(game, 4, 4, 3)
        self.assertEqual(self.round(game, True, True), "AinoMikko")
        self.assertEqual(game.d["tied"], [0, 1])             # a tie-break between the two
        self.assertEqual([t["stats"]["turns"] for t in game.d["teams"]], [1, 1, 0])
        self.assertEqual(game.d["no_turn"], [2])                     # told on the screens
        self.assertIn("no turn | Liisa", self.read("game_log.txt"))

    def test_a_steal_on_an_earlier_turn_is_a_chance(self):
        game = self.game("A", "B", "C")
        self.tiles(game, 2, 2, 1)
        self.turn(game)                                      # A has 3
        self.assertEqual(game.d["lap"], [1, 2])              # C could steal on B's turn
        game.next({})
        self.turn(game, False)                               # nobody stole
        self.assertEqual((game.d["phase"], game.d["places"][0]), ("won", 0))
        self.assertEqual(game.d["teams"][2]["stats"]["turns"], 0)

    def test_nobody_is_left_out_before_somebody_has_enough(self):
        game = self.game("A", "B", "C", goal=5)
        self.tiles(game, 3, 0, 0)
        self.assertEqual(self.round(game, True, True, True), "ABC")

    def test_switched_off(self):
        game = self.game("A", "B", equal=False)
        self.tiles(game, 2, 0)
        self.turn(game)
        self.assertEqual((game.d["phase"], game.d["places"]), ("won", [0, 1]))
        self.assertFalse(game.can_go_on())

    def test_alone(self):
        game = self.game("A", goal=2)
        self.turn(game)
        game.next({})
        self.turn(game)
        self.assertEqual((game.d["phase"], game.d["places"]), ("won", [0]))
        self.assertFalse(game.can_go_on())

    def test_a_game_saved_by_the_previous_version(self):
        game = self.game("A", "B", "C", equal=False)
        self.turn(game)
        game.next({})
        for k in ("lap", "tied", "first", "songs", "began", "mix", "guesses", "others"):
            game.d.pop(k)
        for k in ("order", "equal", "everyone", "film", "partial"):
            game.d["settings"].pop(k)
        for t in game.d["teams"]:
            t.pop("half"), t.pop("points"), t["stats"].pop("knew")
        old = self.g.open_game(game.d)
        names = []
        for _ in range(6):
            names.append(old.active["name"])
            self.turn(old)
            old.view()
            if old.d["phase"] == "won":
                break
            old.next({})
        self.assertEqual("".join(names), "BCABCA"[:len(names)])
        old.result()

    def test_the_starter_has_no_advantage(self):
        """Equal players: each of five should win about a fifth of the games."""
        luck, wins = random.Random(3), Counter()
        self.g.write_json = lambda *a: None
        self.g.log = lambda *a: None
        for _ in range(400):
            game = self.game(*"ABCDE", goal=3, cards=1)
            while game.d["phase"] != "won":
                game.d["song"]["year"] = luck.randint(1950, 2020)
                self.turn(game, luck.random() < 0.6)
                if game.d["phase"] != "won":
                    game.next({})
            self.g.HISTORY.clear()
            wins[game.d["places"][0]] += 1
        self.assertGreater(min(wins.values()), 50, wins)
        self.assertLess(max(wins.values()), 112, wins)


class KnowItAll(Fair):
    """Pätemismode: the others name the song too, for half a token."""
    def begin(self, **changes):
        game = self.game("A", "B", "C", everyone=True, tokens=0, goal=10, **changes)
        game.d["song"].update(artist="Dingo", title="Autiotalo", also_artists=[], also_titles=[])
        return game

    def test_two_halves_make_a_token(self):
        game = self.begin()
        for n in (1, 2):
            game.name({"team": 1, "artist": "dingo", "title": "autiotalo"})
            game.name({"team": 2, "artist": "dingo", "title": "x"})
            self.turn(game)
            b, c = game.d["teams"][1:]
            self.assertEqual((b["tokens"], b["half"]), (n // 2, n % 2))
            self.assertEqual((c["tokens"], c["half"]), (0, 0))
            self.assertEqual([(o["team"], o["title_ok"]) for o in game.d["others"]],
                             [(1, True), (2, False)])
            game.d["turn"], game.d["lap"] = 2, []
            game.next({})
            game.d["song"].update(artist="Dingo", title="Autiotalo", also_artists=[], also_titles=[])
        self.assertEqual(game.d["teams"][1]["stats"]["knew"], 2)

    def test_never_more_than_five(self):
        game = self.begin()
        game.d["teams"][1].update(tokens=5)
        game.name({"team": 1, "artist": "dingo", "title": "autiotalo"})
        self.turn(game)
        self.assertEqual((game.d["teams"][1]["tokens"], game.d["teams"][1]["half"]), (5, 0))

    def test_answers_stay_secret_until_the_reveal(self):
        game = self.begin()
        game.name({"team": 1, "artist": "dingo", "title": "autiotalo"})
        self.assertNotIn("autiotalo", str(game.view()))
        self.turn(game)
        self.assertIn("autiotalo", str(game.view()["others"]))

    def test_also_while_others_steal_but_not_after(self):
        game = self.begin()
        self.tiles(game, 2, 0, 0)
        game.d["teams"][1]["tokens"] = 1
        game.lock({}, time_up=True)
        self.assertEqual(game.d["phase"], "steal")
        game.name({"team": 2, "artist": "dingo", "title": "autiotalo"})
        game.reveal({})
        self.assertEqual(game.d["teams"][2]["half"], 1)
        self.refuses("right now", game.name, {"team": 2, "artist": "x", "title": "y"})

    def test_only_when_it_is_switched_on(self):
        self.refuses("whose turn", self.game("A", "B").name, {"team": 1, "artist": "x", "title": "y"})
        self.refuses("whose turn", self.begin().name, {"team": 7, "artist": "x", "title": "y"})

    def test_a_bad_song_takes_the_half_back(self):
        game = self.begin()
        game.name({"team": 1, "artist": "dingo", "title": "autiotalo"})
        self.turn(game)
        game.bad({})
        self.assertEqual(game.d["teams"][1]["half"], 0)
