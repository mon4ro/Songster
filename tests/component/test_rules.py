"""The rules of the game, one situation at a time."""
from helpers import Case

RIGHT = {"artist": "Jennifer Lopez", "title": "On the Floor"}


class Rules(Case):
    def setUp(self):
        super().setUp()
        self.silent_player()

    def table(self, year=2011, cards=(1980, 2000), tokens=2, teams="ABCD", **changes):
        """A game where team A has these cards, and the song is from this year."""
        game = self.g.Game.new(self.settings(*teams, sound=True, **changes))
        for t in game.d["teams"]:
            t["tokens"] = tokens
        game.d["teams"][0]["cards"] = [dict(game.d["song"], id=str(y), year=y) for y in cards]
        game.d["song"].update(RIGHT, year=year, also_artists=[], also_titles=[])
        game.d["gap"] = None
        return game

    def tokens(self, game):
        return [t["tokens"] for t in game.d["teams"]]

    def pass_all(self, game):
        for i in list(game.thieves()):
            if game.d["phase"] == "steal" and i not in [s["team"] for s in game.d["steals"]]:
                game.no_steal({"team": i})


class Turn(Rules):
    def test_boards_start_empty_and_the_first_tile_is_free(self):
        game = self.g.Game.new(self.settings("A", "B", sound=True))
        self.assertEqual([t["cards"] for t in game.d["teams"]], [[], []])
        game.lock({})
        self.assertEqual((game.d["phase"], game.d["result"]["right"]), ("revealed", True))
        self.assertEqual(len(game.d["teams"][0]["cards"]), 1)

    def test_no_steal_round_before_anyone_has_earned_a_token(self):
        """It kept everybody waiting for 15 seconds, for nothing."""
        game = self.g.Game.new(self.settings("A", "B", "C", sound=True, goal=20))
        for _ in range(12):
            if game.active["cards"]:
                game.place({"gap": 0})
            game.lock({"artist": "wrong", "title": "wrong"})
            self.assertEqual(game.d["phase"], "revealed")
            game.next({})
        self.assertEqual(self.tokens(game), [0, 0, 0])

    def test_one_right_answer_opens_stealing_for_that_player_only(self):
        game = self.g.Game.new(self.settings("A", "B", "C", sound=True, goal=20))
        for n in range(3):
            song = game.d["song"]
            game.lock({"artist": song["artist"], "title": song["title"]} if n == 0 else {})
            game.next({})
        self.assertEqual(self.tokens(game), [1, 0, 0])
        game.lock({}, time_up=True)                    # A's own turn: nobody else has one
        self.assertEqual(game.d["phase"], "revealed")
        game.next({})
        game.lock({}, time_up=True)                    # B's turn
        self.assertEqual((game.d["phase"], game.thieves()), ("steal", [0]))

    def test_everybody_starts_without_tokens(self):
        game = self.g.Game.new(self.settings("A", "B", "C"))
        self.assertEqual(self.tokens(game), [0, 0, 0])
        self.assertEqual((game.d["turn"], game.d["round"]), (0, 1))

    def test_what_was_drawn_is_logged_and_remembered(self):
        game = self.g.Game.new(self.settings("Aino", "Mikko"))
        song = game.d["song"]
        text = self.read("game_log.txt")
        self.assertIn("NEW GAME | Aino, Mikko", text)
        self.assertIn("song | %s | %d" % (song["id"], song["year"]), text)
        self.assertEqual(self.read("game_heard.json"), {song["id"]: ["aino", "mikko"]})
        self.assertEqual(list(self.read("game_history.json")), [song["id"]])
        game.lock({})
        self.assertIn("winner: | Aino", self.read("game_log.txt"))

    def test_right_place(self):
        game = self.table()
        game.place({"gap": 2})
        game.lock({})
        self.pass_all(game)
        self.assertEqual([c["year"] for c in game.active["cards"]], [1980, 2000, 2011])
        self.assertEqual(game.active["missed"], [])
        self.assertEqual(game.active["stats"]["placed"], 1)

    def test_wrong_place_goes_to_the_missed_songs(self):
        game = self.table()
        game.place({"gap": 0})
        game.lock({})
        self.pass_all(game)
        self.assertEqual(len(game.active["cards"]), 2)
        self.assertEqual(game.active["missed"], [dict(RIGHT, year=2011, stolen=None)])
        self.assertIsNone(game.d["result"]["winner"])

    def test_a_place_must_be_chosen_and_exist(self):
        game = self.table()
        self.refuses("Choose a place", game.lock, {})
        self.refuses("No such place", game.place, {"gap": 3})
        self.refuses("No such place", game.place, {"gap": -1})

    def test_the_turn_goes_round(self):
        game = self.table(teams="ABC")
        for wanted in (1, 2, 0):
            game.lock({}, time_up=True)
            if game.d["phase"] == "steal":
                game.reveal({})
            game.next({})
            self.assertEqual(game.d["turn"], wanted)

    def test_nothing_changes_after_the_answer_is_shown(self):
        game = self.table()
        game.place({"gap": 2})
        game.lock({})
        self.pass_all(game)
        for do in (game.place, game.lock, game.name, game.skip, game.swap, game.unsteal):
            self.refuses("isn't possible", do, {"gap": 0, "team": None})

    def test_winning(self):
        game = self.table(cards=(1950, 1960, 1970, 1980), goal=5)
        game.place({"gap": 4})
        game.lock({})
        self.pass_all(game)
        self.assertEqual(game.d["phase"], "won")
        self.refuses("isn't possible", game.next, {})

    def test_a_thief_can_win_too(self):
        game = self.table(cards=(1980,), goal=2)
        game.d["teams"][1]["cards"] = [dict(game.d["song"], year=1970)]
        game.place({"gap": 0})
        game.lock({})
        game.place({"gap": 1, "team": 1})
        self.assertEqual((game.d["phase"], game.d["result"]["winner"]), ("won", 1))


class Tokens(Rules):
    def earned(self, gap, naming="lenient", **typed):
        game = self.table(naming=naming, earn="all")          # the place is needed too
        game.place({"gap": gap})
        game.lock(typed)
        self.pass_all(game)
        game.next({})
        return game.d["teams"][0]["tokens"] - 2

    def test_only_for_place_artist_and_song_together(self):
        self.assertEqual(self.earned(2, **RIGHT), 1)
        self.assertEqual(self.earned(0, **RIGHT), 0)
        self.assertEqual(self.earned(2, artist="Jennifer Lopez", title="Jenny"), 0)
        self.assertEqual(self.earned(2, artist="Shakira", title="On the Floor"), 0)
        self.assertEqual(self.earned(2, artist="", title=""), 0)

    def test_strict_and_lenient(self):
        typo = {"artist": "jenifer lopez", "title": "on the flor"}
        self.assertEqual(self.earned(2, **typo), 1)
        self.assertEqual(self.earned(2, naming="strict", **typo), 0)

    def test_said_aloud_the_players_decide(self):
        game = self.table(naming="aloud")
        game.place({"gap": 2})
        game.lock(RIGHT)
        self.pass_all(game)
        self.assertIsNone(game.d["naming"])
        self.assertFalse(game.d["bonus"])
        game.bonus({})
        game.next({})
        self.assertEqual(game.d["teams"][0]["tokens"], 3)

    def test_the_players_can_overrule_but_not_a_wrong_place(self):
        game = self.table()
        game.place({"gap": 2})
        game.lock(RIGHT)
        self.pass_all(game)
        game.bonus({})
        self.assertFalse(game.d["bonus"])
        game = self.table(earn="all")
        game.place({"gap": 0})
        game.lock(RIGHT)
        self.pass_all(game)
        self.refuses("right place too", game.bonus, {})

    def test_never_more_than_five(self):
        game = self.table(tokens=5)
        game.place({"gap": 2})
        game.lock(RIGHT)
        self.pass_all(game)
        game.next({})
        self.assertEqual(game.d["teams"][0]["tokens"], 5)

    def test_skipping_costs_one(self):
        game = self.table(tokens=1)
        old = game.d["song"]["id"]
        game.skip({})
        self.assertNotEqual(game.d["song"]["id"], old)
        self.assertEqual((self.tokens(game)[0], game.d["turn"]), (0, 0))
        self.refuses("costs a token", game.skip, {})

    def test_swapping_is_free(self):
        game = self.table()
        game.swap({})
        self.assertEqual(self.tokens(game), [2] * 4)

    def test_typed_text_is_kept_until_the_time_is_up(self):
        game = self.table()
        game.place({"gap": 2})
        game.name(RIGHT)
        game.lock({}, time_up=True)
        self.pass_all(game)
        self.assertTrue(game.d["bonus"])
        game.next({})
        self.assertFalse(game.d["bonus"])

    def test_long_text_is_cut(self):
        game = self.table()
        game.name({"artist": "x" * 500, "title": None})
        self.assertEqual(game.d["naming"], {"artist": "x" * 80, "title": ""})


class Stealing(Rules):
    def locked(self, gap=0, **k):
        game = self.table(cards=(1980, 1990, 2000), **k)
        if gap is not None:
            game.place({"gap": gap})
        game.lock({}, time_up=gap is None)
        return game

    def test_only_after_the_lock(self):
        self.refuses("isn't possible", self.table().place, {"gap": 1, "team": 1})

    def test_the_locked_guess_stays(self):
        game = self.locked()
        for do, what in ((game.place, {"gap": 1}), (game.name, RIGHT), (game.lock, {})):
            self.refuses("isn't possible", do, what)
        self.refuses("can't steal", game.place, {"gap": 1, "team": 0})

    def test_a_place_can_be_taken_only_once(self):
        game = self.locked()
        self.refuses("taken", game.place, {"gap": 0, "team": 1})
        game.place({"gap": 3, "team": 2})
        self.refuses("taken", game.place, {"gap": 3, "team": 1})
        game.place({"gap": 1, "team": 2})           # moving frees the old place
        game.place({"gap": 3, "team": 1})
        self.assertEqual(game.d["steals"], [{"team": 2, "gap": 1}, {"team": 1, "gap": 3}])

    def test_the_thief_gets_the_song_and_all_thieves_pay(self):
        game = self.locked()
        game.place({"gap": 3, "team": 2})
        game.place({"gap": 1, "team": 1})
        game.no_steal({"team": 3})
        self.assertEqual((game.d["phase"], game.d["result"]["winner"]), ("revealed", 2))
        self.assertEqual(self.tokens(game), [2, 1, 1, 2])
        self.assertEqual(game.d["teams"][0]["missed"][0]["stolen"], "C")
        self.assertEqual(game.d["teams"][2]["stats"]["stolen"], 1)

    def test_nothing_to_steal_when_the_guess_was_right(self):
        game = self.locked(gap=3)
        game.place({"gap": 2, "team": 1})
        self.pass_all(game)
        self.assertEqual(game.d["result"], {"winner": 0, "right": True, "bought": False})
        self.assertEqual(self.tokens(game), [2, 1, 2, 2])

    def test_changing_ones_mind(self):
        game = self.locked()
        game.place({"gap": 3, "team": 1})
        game.unsteal({"team": 1})
        self.assertEqual(game.d["steals"], [])
        game.no_steal({"team": 1})
        game.place({"gap": 3, "team": 1})
        self.assertEqual((game.d["passed"], len(game.d["steals"])), ([], 1))

    def test_passing_cancels_ones_own_steal(self):
        game = self.locked()
        game.place({"gap": 3, "team": 1})
        game.no_steal({"team": 1})
        self.assertEqual((game.d["steals"], game.d["passed"]), ([], [1]))
        self.refuses("isn't possible", self.table().no_steal, {"team": 1})

    def test_no_tokens_no_stealing(self):
        self.assertEqual(self.locked(tokens=0).d["phase"], "revealed")
        game = self.locked(tokens=0, gap=None)
        self.assertEqual(game.d["phase"], "revealed")
        self.assertFalse(game.d["result"]["right"])

    def test_after_running_out_of_time_every_place_is_free(self):
        game = self.locked(gap=None)
        for gap, team in ((3, 3), (0, 1)):
            game.place({"gap": gap, "team": team})
        game.no_steal({"team": 2})
        self.assertEqual(game.d["result"]["winner"], 3)

    def test_it_ends_when_all_places_are_taken(self):
        game = self.table(cards=(1980,))
        game.place({"gap": 0})
        game.lock({})
        game.place({"gap": 1, "team": 1})
        self.assertEqual(game.d["phase"], "revealed")

    def test_alone_there_is_nobody_to_steal(self):
        game = self.table(teams="A")
        game.place({"gap": 0})
        game.lock({})
        self.assertEqual(game.d["phase"], "revealed")

    def test_the_view_shows_who_steals_where(self):
        game = self.locked()
        game.place({"gap": 3, "team": 2})
        view = game.view()
        self.assertEqual((view["thieves"], view["steals"]), ([1, 2, 3], [{"team": 2, "gap": 3}]))


class ClassicRules(Rules):
    """The official rules that can be chosen."""

    def test_two_tokens_at_the_start(self):
        game = self.g.Game.new(self.settings("A", "B", tokens=2))
        self.assertEqual(self.tokens(game), [2, 2])

    def test_one_card_each_at_the_start(self):
        given = self.settings("A", "B", "C", sound=True)
        del given["tokens"], given["cards"]                # what you get without choosing
        game = self.g.Game.new(given)
        self.assertEqual(self.tokens(game), [2, 2, 2])
        cards = [t["cards"] for t in game.d["teams"]]
        self.assertEqual([len(c) for c in cards], [1, 1, 1])
        ids = {c[0]["id"] for c in cards} | {game.d["song"]["id"]}
        self.assertEqual(len(ids), 4)                      # all different, and not drawn again
        self.assertTrue(ids <= set(self.g.HISTORY))
        self.assertIsNone(game.d["gap"])                   # the first song needs a real guess
        self.assertEqual([t["stats"]["placed"] for t in game.d["teams"]], [0, 0, 0])
        game.place({"gap": 0})
        game.lock({})
        self.assertEqual((game.d["phase"], game.thieves()), ("steal", [1, 2]))

    def test_the_first_card_counts_towards_the_goal(self):
        game = self.g.Game.new(self.settings("A", "B", sound=True, cards=1, goal=2))
        year = game.active["cards"][0]["year"]
        game.place({"gap": int(game.d["song"]["year"] >= year)})
        game.lock({})
        self.assertEqual((game.d["phase"], game.d["places"]), ("won", [0, 1]))

    def test_a_token_for_the_names_alone(self):
        for earn, gained in (("names", 1), ("all", 0)):
            game = self.table(earn=earn)
            game.place({"gap": 0})                        # wrong
            game.lock(RIGHT)
            self.pass_all(game)
            self.assertIsNone(game.d["result"]["winner"])
            game.next({})
            self.assertEqual(game.d["teams"][0]["tokens"], 2 + gained, earn)

    def half(self, typed, place=1, **changes):
        """Team A's (tokens, half) after this answer to a song that belongs in place 2."""
        game = self.table(**dict({"partial": "half"}, **changes))
        game.place({"gap": 2 if place else 0})
        game.lock(typed)
        self.pass_all(game)
        stats = game.d["teams"][0]["stats"]
        story = self.g.played_song(game)
        game.next({})
        a = game.d["teams"][0]
        self.assertEqual(story["named"], stats["named"] == 1)      # only a whole answer counts
        return a["tokens"], a["half"]

    def test_half_a_token_for_one_of_the_names(self):
        artist, title = dict(RIGHT, title="Wrong"), dict(RIGHT, artist="")
        for one in (artist, title):
            self.assertEqual(self.half(one), (2, 1))
            self.assertEqual(self.half(one, partial=""), (2, 0))          # classic: nothing
        self.assertEqual(self.half(RIGHT), (3, 0))                        # both: one token, no more
        self.assertEqual(self.half({"artist": "x", "title": "y"}), (2, 0))
        # The place counts for the half just as it does for the whole token.
        self.assertEqual(self.half(artist, place=0, earn="all"), (2, 0))
        self.assertEqual(self.half(artist, place=0, earn="names"), (2, 1))
        self.assertEqual(self.half(artist, tokens=5), (5, 0))             # never more than five

    def test_two_halves_make_a_token(self):
        game = self.table(partial="half")
        game.d["teams"][0]["half"] = 1
        game.place({"gap": 2})
        game.lock(dict(RIGHT, title=""))
        self.pass_all(game)
        self.assertEqual(game.d["bonus"], "half")
        game.next({})
        self.assertEqual((game.d["teams"][0]["tokens"], game.d["teams"][0]["half"]), (3, 0))

    def test_players_overrule_the_half(self):
        game = self.table(partial="half", naming="aloud")
        game.place({"gap": 2})
        game.lock({})
        self.pass_all(game)
        for press, now in (({"half": True}, "half"), ({}, True), ({"half": True}, "half"),
                           ({"half": True}, False), ({}, True), ({}, False)):
            game.bonus(press)
            self.assertEqual(game.d["bonus"], now)
        game = self.table()
        game.place({"gap": 2})
        game.lock({})
        self.pass_all(game)
        self.refuses("Half tokens", game.bonus, {"half": True})

    def test_a_tile_for_three_tokens(self):
        game = self.table(year=1990, tokens=3)
        game.buy({})
        self.assertEqual([c["year"] for c in game.active["cards"]], [1980, 1990, 2000])
        self.assertEqual((game.d["phase"], self.tokens(game)[0]), ("revealed", 0))
        self.assertEqual(game.active["missed"], [])
        self.refuses("right place too", game.bonus, {})   # no token back for a bought tile
        game.next({})
        self.assertEqual((game.d["turn"], self.tokens(game)[0]), (1, 0))

    def test_a_tile_costs_three(self):
        self.refuses("costs 3 tokens", self.table(tokens=2).buy, {})
        game = self.table(tokens=3)
        game.lock({}, time_up=True)
        self.refuses("isn't possible", game.buy, {})

    def test_a_bought_tile_can_be_undone(self):
        game = self.table(tokens=3)
        game.buy({})
        game.bad({})
        self.assertEqual((self.tokens(game)[0], len(game.active["cards"])), (3, 2))


class PlayingOn(Rules):
    """After the first winner, the others can fight for the next places."""

    def finish(self, game):
        """The team at turn reaches the goal now."""
        song = game.d["song"]
        game.active["cards"] = [dict(song, id="old %d" % i, year=1000 + i)
                                for i in range(game.d["settings"]["goal"] - 1)]
        game.place({"gap": len(game.active["cards"])})
        game.lock({})
        if game.d["phase"] == "steal":
            game.reveal({})

    def test_down_to_the_last_place(self):
        game = self.g.Game.new(self.settings("A", "B", "C", "D", sound=True, tokens=2))
        self.finish(game)                                                      # A
        self.assertEqual((game.d["phase"], game.d["places"]), ("won", [0]))
        self.assertTrue(game.view()["can_go_on"])
        game.go_on({})
        self.assertEqual((game.d["phase"], game.d["turn"]), ("guess", 1))
        game.lock({})                                                          # B's first tile
        game.next({})
        self.finish(game)                                                      # C
        self.assertEqual((game.d["phase"], game.d["places"]), ("revealed", [0, 2]))
        game.next({})
        self.assertEqual(game.d["turn"], 3)
        game.lock({})
        game.next({})
        self.assertEqual(game.d["turn"], 1)                                    # A has finished
        self.finish(game)                                                      # B; D is last
        self.assertEqual((game.d["phase"], game.d["places"]), ("won", [0, 2, 1, 3]))
        self.assertFalse(game.view()["can_go_on"])
        self.refuses("nobody left", game.go_on, {})
        result = game.result()
        self.assertEqual(result["winner"], "A")
        self.assertEqual([p["place"] for p in result["players"]], [1, 3, 2, 4])

    def test_the_winner_no_longer_steals(self):
        game = self.g.Game.new(self.settings("A", "B", "C", sound=True, tokens=2))
        self.finish(game)
        game.go_on({})
        game.active["cards"] = [dict(game.d["song"], id="x", year=1000)]
        game.place({"gap": 0})
        game.lock({})
        self.assertEqual(game.thieves(), [2])
        self.refuses("can't steal", game.place, {"gap": 1, "team": 0})

    def test_with_two_players_there_is_nothing_to_play_for(self):
        game = self.g.Game.new(self.settings("A", "B", sound=True))
        self.finish(game)
        self.assertEqual((game.d["phase"], game.d["places"]), ("won", [0, 1]))
        self.assertFalse(game.view()["can_go_on"])

    def test_alone(self):
        game = self.g.Game.new(self.settings("A", sound=True))
        self.finish(game)
        self.assertEqual((game.d["phase"], game.d["places"]), ("won", [0]))

    def test_only_after_a_win(self):
        self.refuses("isn't possible", self.table().go_on, {})

    def test_a_bad_winning_song_takes_the_place_back(self):
        game = self.g.Game.new(self.settings("A", "B", "C", sound=True))
        self.finish(game)
        game.bad({})
        self.assertEqual((game.d["phase"], game.d["places"], game.d["turn"]), ("guess", [], 0))

    def test_a_game_saved_by_an_older_version(self):
        game = self.g.Game.new(self.settings("A", "B", "C", sound=True))
        self.finish(game)
        old = {k: v for k, v in game.d.items() if k not in ("places", "before_places")}
        again = self.g.Game(old)
        self.assertEqual(again.d["places"], [0])
        again.go_on({})
        self.assertEqual(again.d["turn"], 1)


class Time(Rules):
    def play(self, **changes):
        self.g.GAME = self.table(**changes)
        return lambda: self.g.GAME

    def wait(self, seconds):
        for _ in range(int(seconds * 5)):
            self.clock.sleep(0.2)
            self.g.check_time()

    def test_the_turn_ends_when_time_is_up(self):
        game = self.play(turn=30)
        game().start_clock(200)
        game().place({"gap": 2})
        self.wait(29)
        self.assertEqual(game().d["phase"], "guess")
        self.wait(2)
        self.assertEqual(game().d["phase"], "steal")
        self.wait(14)
        self.assertEqual(game().d["phase"], "steal")
        self.wait(3)
        self.assertEqual((game().d["phase"], game().d["result"]["winner"]), ("revealed", 0))
        self.wait(60)
        self.assertEqual(game().d["phase"], "revealed")

    def test_last_letters_still_arrive(self):
        """Phones send what was typed when the clock shows 0."""
        game = self.play(turn=15)
        game().start_clock(200)
        self.clock.sleep(15.5)
        self.g.check_time()
        self.assertEqual(game().d["phase"], "guess")

    def test_full_song(self):
        game = self.play(turn=0)
        game().start_clock(234)
        self.assertEqual(game().view()["left"], 234)

    def test_stealing_without_a_limit(self):
        game = self.play(steal=0)
        game().lock({}, time_up=True)
        self.wait(300)
        self.assertEqual(game().d["phase"], "steal")

    def test_no_time_runs_before_the_song(self):
        game = self.play()
        self.assertNotIn("left", game().view())
        self.wait(200)
        self.assertEqual(game().d["phase"], "guess")

    def test_it_is_saved(self):
        self.play(turn=15)().start_clock(1)
        self.wait(17)
        self.assertEqual(self.read("game_save.json")["phase"], "steal")


class Breaks(Rules):
    def test_nothing_moves_and_the_time_is_kept(self):
        game = self.table()
        game.start_clock(60)
        self.clock.sleep(50)
        game.freeze({})
        self.clock.sleep(1000)
        self.g.GAME = game
        self.g.check_time()
        self.assertEqual((game.view()["left"], game.view()["paused"]), (70, True))
        for do in (game.place, game.lock, game.skip, game.swap, game.name):
            self.refuses("paused", do, {"gap": 0})
        game.freeze({})                       # pressed twice
        game.unfreeze({})
        self.assertEqual((game.view()["left"], game.view()["paused"]), (70, False))
        game.unfreeze({})
        self.assertEqual(game.view()["left"], 70)

    def test_during_stealing(self):
        game = self.table()
        game.place({"gap": 0})
        game.lock({})
        game.freeze({})
        self.refuses("paused", game.place, {"gap": 1, "team": 1})
        game.unfreeze({})
        game.place({"gap": 1, "team": 1})

    def test_the_last_moment_gets_a_few_seconds(self):
        game = self.table(turn=15)
        game.start_clock(1)
        self.clock.sleep(15)
        game.freeze({})
        game.unfreeze({})
        self.assertEqual(game.view()["left"], 3)


class ThrownOut(Rules):
    def test_the_round_is_undone_and_the_song_never_returns(self):
        game = self.table()
        song = game.d["song"]["id"]
        game.place({"gap": 0})
        game.lock({})
        game.place({"gap": 1, "team": 1})
        self.pass_all(game)
        game.bad({"reason": "wrong year"})
        self.assertEqual(self.tokens(game), [2] * 4)
        self.assertEqual((game.active["missed"], game.active["stats"]["turns"]), ([], 0))
        self.assertEqual((game.d["turn"], game.d["phase"]), (0, "guess"))
        self.assertEqual(self.read("bad_songs.json"), {song: "wrong year"})

    def test_only_after_the_answer(self):
        game = self.table()
        self.refuses("isn't possible", game.bad, {})
        self.assertEqual(self.g.BAD, {})

    def test_even_a_win(self):
        game = self.table(cards=(1980,), goal=2)
        game.place({"gap": 1})
        game.lock({})
        self.pass_all(game)
        self.assertEqual(game.d["phase"], "won")
        game.bad({})
        self.assertEqual((game.d["phase"], len(game.active["cards"])), ("guess", 1))


class Secrets(Rules):
    def test_the_song_is_not_in_what_the_pages_get(self):
        import json
        game = self.table()
        game.name({"artist": "my secret guess", "title": ""})
        for step in ("guess", "steal"):
            text = json.dumps(game.view())
            for secret in ("Jennifer Lopez", "On the Floor", "2011", "secret"):
                self.assertNotIn(secret, text, step)
            if step == "guess":
                game.lock({}, time_up=True)
        game.reveal({})
        self.assertEqual(game.view()["song"]["title"], "On the Floor")

    def test_without_sound_only_the_year_is_secret(self):
        game = self.g.Game.new(self.settings("A", "B"))
        view = game.view()
        self.assertTrue(view["song"]["title"] and view["song"]["year"] is None)
        self.assertIn("left", view)

    def test_no_naming_without_sound(self):
        game = self.g.Game.new(self.settings("A", "B"))
        game.lock({"artist": game.d["song"]["artist"], "title": game.d["song"]["title"]})
        self.assertIsNone(game.d["naming"])
        self.assertFalse(game.d["bonus"])


class EmptyNamesWipeNothing(Case):
    """2026-12-31: a screen's untouched name fields replaced what the player had typed."""

    def setUp(self):
        super().setUp()
        self.silent_player()

    def test_an_empty_answer_doesnt_replace_a_typed_one(self):
        game = self.g.Game.new(self.settings("Aino", "Mikko", sound=True))
        game.name({"artist": "Queen", "title": "Bohemian Rhapsody"})
        game.name({"artist": "", "title": ""})                       # the TV's empty fields
        self.assertEqual(game.d["naming"], {"artist": "Queen", "title": "Bohemian Rhapsody"})
        game.name({"artist": "Queen", "title": ""})                   # a real change still counts
        self.assertEqual(game.d["naming"]["title"], "")

    def test_locking_with_empty_fields_keeps_the_answer(self):
        game = self.g.Game.new(self.settings("Aino", "Mikko", sound=True, cards=1))
        game.name({"artist": "Queen", "title": "Bohemian Rhapsody"})
        game.place({"gap": 0})
        game.lock({"artist": "", "title": ""})
        self.assertEqual({k: game.d["naming"][k] for k in ("artist", "title")},
                         {"artist": "Queen", "title": "Bohemian Rhapsody"})  # checked at the reveal

    def test_others_guesses_too(self):
        game = self.g.Game.new(self.settings("Aino", "Mikko", sound=True, everyone=True))
        other = 1 - game.d["turn"]
        game.name({"team": other, "artist": "Queen", "title": "x"})
        game.name({"team": other, "artist": "", "title": ""})
        self.assertEqual(game.d["guesses"][str(other)]["artist"], "Queen")


class WhatIsRecorded(Rules):
    """Each song's record tells the steals and the name check, for when a report comes."""

    def test_steals_and_names_are_recorded(self):
        game = self.table(year=2011, cards=(1980, 2000), tokens=2, steal=15)
        game.name(dict(RIGHT))
        game.place({"gap": 0})                                       # wrong
        game.lock({})
        game.place({"gap": 2, "team": 1})                            # right
        game.place({"gap": 1, "team": 2})                            # wrong
        if game.d["phase"] == "steal":
            game.reveal({})
        entry = self.g.played_song(game)
        self.assertEqual(entry["steals"], [{"player": "B", "right": True}, {"player": "C", "right": False}])
        self.assertEqual((entry["typed"], entry["artist_ok"], entry["title_ok"]), (True, True, True))
        self.assertEqual(entry["winner"], "B")
        self.assertEqual(entry["tokens"]["B"], 1)
        story = " | ".join(game.story())
        self.assertIn("named: artist right, song right", story)
        self.assertIn("steals: B right, C wrong", story)



for _name in [n for n in dir(Rules) if n.startswith("test_") and n not in WhatIsRecorded.__dict__]:
    setattr(WhatIsRecorded, _name, None)  # only its own test, not Rules' again


class GapsFromPlantedBugs(Rules):
    """Rules that bug planting on 2027-01-01 showed untested."""

    def test_buying_places_the_tile_and_costs_three(self):
        game = self.table(year=1990, cards=(1980, 2000), tokens=3)
        game.buy({})
        self.assertEqual([c["year"] for c in game.d["teams"][0]["cards"]], [1980, 1990, 2000])
        self.assertEqual(game.d["teams"][0]["tokens"], 0)
        self.assertEqual(game.d["phase"], "revealed")
        self.assertTrue(game.d["result"]["bought"])
        self.assertIn(game.d["bonus"], (False, None))               # no token for a bought tile
        with self.assertRaises(self.g.Oops):
            self.table(tokens=2).buy({})

    def test_the_winning_turns_token_is_in_the_result(self):
        game = self.table(year=2011, cards=(1980, 2000), goal=3, equal=False)
        game.name(dict(RIGHT))
        game.place({"gap": 2})
        game.lock({})
        self.pass_all(game)
        self.assertEqual(game.d["phase"], "won")
        self.assertIs(game.d["bonus"], True)
        a = next(p for p in game.result()["players"] if p["name"] == "A")
        self.assertEqual(a["named"], 1)                              # counted though never paid

    def test_no_overrule_before_the_answer(self):
        game = self.table()
        with self.assertRaises(self.g.Oops):
            game.bonus({})

    def test_no_pass_outside_the_steal(self):
        game = self.table()
        with self.assertRaises(self.g.Oops):
            game.no_steal({"team": 1})


for _name in [n for n in dir(Rules) if n.startswith("test_") and n not in GapsFromPlantedBugs.__dict__]:
    setattr(GapsFromPlantedBugs, _name, None)


class CountedAsRight(Rules):
    """The main screen's "Count the place as right": the players agree it was close enough."""

    def wrong(self, **k):
        game = self.table(cards=(1980, 1990, 2000), **k)   # the song is from 2011: gap 3 is right
        game.place({"gap": 1})
        game.lock({})
        return game

    def test_the_tile_is_given_and_taken_back(self):
        game = self.wrong(tokens=0)
        self.assertEqual(game.d["phase"], "revealed")
        before = __import__("copy").deepcopy(game.d["teams"])
        game.award({})
        a = game.d["teams"][0]
        self.assertEqual(game.d["result"], {"winner": 0, "right": True, "bought": False, "awarded": True})
        self.assertEqual([c["year"] for c in a["cards"]], [1980, 1990, 2000, 2011])
        self.assertEqual((a["stats"]["placed"], a["stats"]["turns"], a["missed"]), (1, 1, []))
        game.award({})                                        # pressed again: as it really was
        self.assertEqual(game.d["teams"], before)
        self.assertEqual((game.d["result"]["winner"], game.d["result"]["awarded"]), (None, False))

    def test_a_stolen_tile_goes_to_the_player_instead(self):
        game = self.table(cards=(1980, 1990, 2000))
        game.place({"gap": 1})
        game.lock({})
        game.place({"gap": 3, "team": 2})                      # C steals it, rightly
        self.pass_all(game)
        self.assertEqual(game.d["result"]["winner"], 2)
        game.award({})
        self.assertEqual(game.d["result"]["winner"], 0)
        self.assertEqual(len(game.d["teams"][2]["cards"]), 0)
        self.assertEqual(game.d["teams"][2]["stats"]["stolen"], 0)
        self.assertEqual(self.tokens(game), [2, 2, 1, 2])      # the steal was still paid for
        self.assertEqual(game.d["stolen_by"], [{"team": 2, "right": True}])
        game.award({})
        self.assertEqual((game.d["result"]["winner"], len(game.d["teams"][2]["cards"])), (2, 1))

    def test_the_tile_that_wins_the_game(self):
        game = self.wrong(tokens=0, goal=4, equal=False)
        self.assertEqual(game.d["phase"], "revealed")
        game.award({})
        self.assertEqual((game.d["phase"], game.d["places"]), ("won", [0]))
        game.award({})
        self.assertEqual((game.d["phase"], game.d["places"]), ("revealed", []))

    def test_a_token_that_needs_the_right_place(self):
        game = self.table(cards=(1980, 1990, 2000), tokens=0, earn="all")
        game.place({"gap": 1})
        game.lock(dict(RIGHT))
        self.assertFalse(game.d["bonus"])                      # both names, but the wrong place
        game.award({})
        self.assertIs(game.d["bonus"], True)

    def test_refused_when_right_or_bought(self):
        game = self.table(cards=(1980, 1990, 2000), tokens=0)
        game.place({"gap": 3})
        game.lock({})
        self.refuses("right already", game.award, {})
        game = self.table(tokens=3)
        game.buy({})
        self.refuses("bought", game.award, {})
        self.refuses("isn't possible", self.table().award, {})  # before the reveal
