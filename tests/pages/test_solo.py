"""A score run in the browser: one player on one screen, and the bests on the start page."""
from browser import LAYOUT, OVERLAPS, PageCase


class ScoreRunPage(PageCase):
    def solo(self, goal=10, last=False):
        g = self.g
        game = g.Game.new(self.settings("Aino", sound=True, game="solo", goal=goal))
        if last:
            game.d["number"] = goal
        game.start_clock(120)
        return game

    def right_place(self, game):
        g, line, year = self.g, game.d["line"], game.d["song"]["year"]
        return next(i for i in range(len(line) + 1) if g.fits(line, i, year))

    def test_it_is_in_the_game_menu(self):
        tv = self.tv()
        tv.select_option("#goal", "solo,10")
        self.assertIn("for all three right within 15 seconds 2 more", tv.inner_text("#modeInfo"))
        self.assertTrue(tv.is_hidden("#stealTime"))

    def test_one_screen_place_name_and_lock_in(self):
        game = self.solo(last=True)
        tv = self.tv()
        self.show(game, tv)
        self.assertEqual(tv.evaluate(LAYOUT), [])
        lock = tv.locator("#stage button", has_text="Lock in")
        self.assertTrue(lock.is_disabled())                      # a place comes first
        tv.locator("#line button.gap").nth(self.right_place(game)).click()
        tv.wait_for_selector("#line button.gap.me")
        tv.fill("#nA", game.d["song"]["artist"])
        tv.fill("#nT", game.d["song"]["title"])
        lock.click()
        tv.wait_for_selector("text=Score 7 of 70. Your first score run of 10 songs.")
        speed = tv.inner_text("table.scores")
        self.assertIn("Speed", speed)
        self.assertRegex(speed, r"\+2 \(\d+ s\)")
        self.assertEqual(self.g.GAME.d["teams"][0]["points"], 7)
        self.assertEqual(tv.evaluate(LAYOUT) + tv.evaluate(OVERLAPS), [])

    def test_the_end_says_how_it_went_against_the_best(self):
        self.g.RESULTS.append({"time": 1_798_000_000, "game": "points", "goal": 10, "solo": True,
                               "winner": "Aino", "songs": 10,
                               "players": [{"name": "Aino", "points": 5, "turns": 10, "placed": 1}]})
        game = self.solo(last=True)
        tv = self.tv()
        self.show(game, tv)
        tv.locator("#line button.gap").nth(self.right_place(game)).click()
        tv.wait_for_selector("#line button.gap.me")
        tv.fill("#nA", game.d["song"]["artist"])
        tv.fill("#nT", game.d["song"]["title"])
        tv.locator("#stage button", has_text="Lock in").click()
        tv.wait_for_selector("text=New best! The old one was 5.")

    def test_with_a_phone_the_phone_answers(self):
        game = self.solo()
        self.show(game)
        phone = self.phone_page("Aino")
        tv = self.tv()
        self.show(game, tv, phone)
        self.assertEqual(tv.locator("#line button.gap").count(), 0)  # the TV only shows it
        phone.wait_for_selector("text=Where does it go?")


class SoloBests(PageCase):
    files = {"results.json": [
        {"time": 1_798_000_000 + i, "game": "points", "goal": goal, "solo": True, "winner": n,
         "songs": goal, "players": [{"name": n, "points": p, "turns": goal, "placed": 1}]}
        for i, (n, goal, p) in enumerate([("Aino", 10, 41), ("Aino", 10, 52), ("Mikko", 15, 60)])]}

    def test_the_start_page_shows_them(self):
        tv = self.tv()
        table = tv.inner_text("#soloBoard")
        self.assertIn("10 songs", table)
        self.assertIn("15 songs", table)
        self.assertIn("52 (2 runs)", table)
        self.assertIn("60 (1 run)", table)
        self.assertTrue(tv.is_hidden("#board"))                 # no group games yet
        self.assertEqual(tv.evaluate(LAYOUT), [])


class TimeTrialPage(PageCase):
    def trial(self, goal=5):
        game = self.g.Game.new(self.settings("Aino", sound=True, game="trial", goal=goal))
        game.start_clock(120)
        return game

    def gaps(self, game, right=True):
        cards, year = game.active["cards"], game.d["song"]["year"]
        return [i for i in range(len(cards) + 1) if self.g.fits(cards, i, year) == right]

    def test_it_is_in_the_game_menu(self):
        tv = self.tv()
        tv.select_option("#goal", "trial,7")
        info = tv.inner_text("#modeInfo")
        self.assertIn("build a timeline of 7 tiles", info)
        self.assertIn("a wrong one costs 20 seconds", info)
        for hidden in ("#naming", "#tokens", "#stealTime"):
            self.assertTrue(tv.is_hidden(hidden), hidden)

    def test_one_screen_to_the_end(self):
        game = self.trial(goal=2)
        tv = self.tv()
        self.show(game, tv)
        self.assertIn("Time 0:00", tv.inner_text("#teams"))
        self.assertNotIn("Skip song", tv.inner_text("#foot"))          # no tokens to pay with
        self.assertEqual(tv.locator("#nA").count() and tv.is_visible("#nA"), False)  # no naming
        tv.locator("#line button.gap").nth(self.gaps(game)[0]).click()
        tv.locator("#stage button", has_text="Lock in").click()
        tv.wait_for_selector("text=2 tiles in")
        self.assertIn("Your first time trial of 2 tiles.", tv.inner_text("#stage"))
        self.assertEqual(tv.evaluate(LAYOUT) + tv.evaluate(OVERLAPS), [])

    def test_a_wrong_place_costs_twenty_seconds(self):
        game = self.trial()
        wrong = self.gaps(game, right=False)
        if not wrong:
            self.skipTest("this song fits everywhere")
        tv = self.tv()
        self.show(game, tv)
        tv.locator("#line button.gap").nth(wrong[0]).click()
        tv.locator("#stage button", has_text="Lock in").click()
        tv.wait_for_selector("text=Not there: +20 seconds.")
        self.assertRegex(tv.inner_text("#teams"), r"Time 0:2\d \(1 wrong, \+20 s\)")


class TrialBestsPage(PageCase):
    files = {"results.json": [
        {"time": 1_798_000_000 + i, "game": "lightning", "goal": 5, "trial": True, "seconds": s,
         "winner": "Aino", "songs": 5, "players": [{"name": "Aino", "tiles": 5, "turns": 5, "placed": 5}]}
        for i, s in enumerate([95.5, 71.0])]}

    def test_the_best_time_on_the_start_page(self):
        table = self.tv().inner_text("#soloBoard")
        self.assertIn("5 tiles", table)
        self.assertIn("1:11 (2 runs)", table)


class PlayingAlone(PageCase):
    def test_one_name_points_to_the_games_for_one(self):
        tv = self.tv()
        names = tv.locator("#names input")
        self.assertTrue(tv.is_hidden("#soloHint"))
        names.nth(0).fill("Aino")
        tv.wait_for_selector("#soloHint", state="visible")
        self.assertIn("Playing alone?", tv.inner_text("#soloHint"))
        names.nth(1).fill("Mikko")
        tv.wait_for_selector("#soloHint", state="hidden")
        names.nth(1).fill("")
        tv.click("#soloTrial")
        self.assertEqual(tv.input_value("#goal"), "trial,7")
        self.assertIn("build a timeline of 7 tiles", tv.inner_text("#modeInfo"))
        self.assertTrue(tv.is_hidden("#soloHint"))       # chosen: no need to point any more
        tv.select_option("#goal", "lightning,5")
        tv.wait_for_selector("#soloHint", state="visible")
        tv.click("#soloRun")
        self.assertEqual(tv.input_value("#goal"), "solo,10")
