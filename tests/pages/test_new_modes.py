"""Points mode, Pätemismode, film music, facts and rematch on both pages."""
from browser import LAYOUT, OVERLAPS, PageCase

FACT = {"text": "The song was written in ten minutes after a dream, and the group refused at first "
                "to record it because they thought that it sounded like an advertisement for "
                "toothpaste. It was recorded in a studio in Stockholm in one night.",
        "url": "https://en.wikipedia.org/wiki/X", "source": "Wikipedia"}


class Looks(PageCase):
    def test_points_mode_fits(self):
        tv = self.tv()
        self.show(self.a_game(*"ABCDEFGH", game="points"))
        mine, all_ = self.phone_page("A", 340, 640), self.phone_page(None, 340, 640)
        all_.click("text=One phone for everyone")
        self.g.FACTS.update(dict.fromkeys(self.g.SONGS, FACT))
        for phase in ("guess", "revealed", "won"):
            for players in ("AB", "ABCDEFGH"):
                for cards, long in ((1, 0), (9, 1), (20, 0)):
                    self.show(self.a_game(*players, game="points", goal=20, cards=cards,
                                          phase=phase, long=long), tv, mine, all_)
                    for page in (tv, mine, all_):
                        with self.subTest(phase=phase, players=players, cards=cards,
                                          tv=page is tv):
                            self.assertEqual(page.evaluate(LAYOUT), [])
                    if len(players) < 4 and phase != "won":
                        self.assertLessEqual(
                            tv.evaluate("document.documentElement.scrollHeight"), 780)
                        self.assertEqual(tv.evaluate(OVERLAPS), [])

    def test_everything_at_once_after_an_answer(self):
        """A fact, both names, others who knew, extra songs: nothing on top of anything."""
        tv = self.tv()
        self.show(self.a_game("Aino", "Mikko", "Liisa", everyone=True))
        phone = self.phone_page("Mikko", 340, 640)
        self.g.FACTS.update(dict.fromkeys(self.g.SONGS, FACT))
        for cards in (2, 9):
            game = self.a_game("Aino", "Mikko", "Liisa", "D", cards=cards, missed=8, everyone=True,
                               equal=True)
            song = game.d["song"]
            song.update(artist="Toto", title="Africa")  # one line: a longer name makes the page scroll a little
            answer = {"artist": song["artist"], "title": song["title"]}
            for i in (1, 2):
                game.name(dict(answer, team=i))
            game.place({"gap": next(i for i in range(cards + 1) if self.g.fits(
                game.active["cards"], i, song["year"]))})
            game.lock(answer)
            game.reveal({})
            game.d["tied"] = [0, 1]
            self.show(game, tv, phone)
            for page in (tv, phone):
                self.assertEqual(page.evaluate(LAYOUT), [])
                self.assertIn("toothpaste", page.inner_text("body"))
                self.assertIn("Mikko and Liisa knew it too", page.inner_text("body"))
                self.assertIn("Aino and Mikko are level", page.inner_text("body"))
            self.assertEqual(tv.evaluate(OVERLAPS), [])
            self.assertLessEqual(tv.evaluate("document.documentElement.scrollHeight"), 780)


class PointsMode(PageCase):
    def begin(self, *teams):
        game = self.a_game(*teams, game="points", goal=10, cards=3)
        for a in game.d["answers"]:
            a.update(gap=None, artist="", title="", locked=False)
        game.d["song"]["year"] = 2025
        self.show(game)
        return game

    def test_a_song_from_two_phones(self):
        song = self.begin("Aino", "Mikko").d["song"]
        aino, mikko, tv = self.phone_page("Aino"), self.phone_page("Mikko"), self.tv()
        self.assertTrue(aino.is_disabled('text="Lock in"'))
        aino.locator("#line .gap").nth(3).click()
        aino.wait_for_selector("text=Aino ✓")
        aino.fill("#nA", song["artist"])
        aino.fill("#nT", song["title"])
        aino.click('text="Lock in"')
        aino.wait_for_selector("text=Still thinking: Mikko.")
        self.update(tv, mikko)
        self.assertIn("✓ Ready", tv.inner_text("#teams"))
        self.assertNotIn(song["title"], mikko.inner_text("body"))
        mikko.locator("#line .gap").nth(2).click()
        mikko.wait_for_selector("text=Mikko ✓")
        mikko.click('text="Lock in"')
        mikko.wait_for_selector("text=+1 point")
        mikko.wait_for_selector("text=One place off")
        self.update(aino, tv)
        aino.wait_for_selector("text=+5 points")
        self.assertEqual([t["points"] for t in self.g.GAME.d["teams"]], [5, 1])
        tv.click("text=Next song")
        self.update(aino)
        self.assertEqual(aino.input_value("#nA"), "")
        self.assertFalse(aino.is_visible("text=Aino ✓"))

    def test_changing_a_locked_answer(self):
        self.begin("Aino", "Mikko")
        aino = self.phone_page("Aino")
        aino.locator("#line .gap").nth(1).click()
        aino.fill("#nA", "Somebody")
        aino.click('text="Lock in"')
        aino.click("text=Change my answer")
        aino.wait_for_selector("#nA")
        self.assertEqual(aino.input_value("#nA"), "Somebody")
        aino.reload()                                         # the place is still shown
        aino.wait_for_selector("text=Aino ✓")

    def test_one_phone_goes_round(self):
        self.begin("Aino", "Mikko")
        page = self.phone_page()
        page.click("text=One phone for everyone")
        page.wait_for_selector("text=Phone to Aino")
        page.locator("#line .gap").nth(0).click()
        page.fill("#nA", "Secret")
        page.click('text="Lock in"')
        page.wait_for_selector("text=Phone to Mikko")
        self.assertEqual(page.input_value("#nA"), "")
        page.locator("#line .gap").nth(3).click()
        page.click('text="Lock in"')
        page.wait_for_function("G.phase === 'revealed'")
        self.assertEqual([x["points"] for x in self.g.GAME.d["scores"]], [0, 3])

    def test_the_end_and_a_rematch(self):
        self.show(self.a_game("Aino", "Mikko", game="points", goal=10, cards=3, phase="won"))
        page, tv = self.phone_page("Mikko"), self.tv()
        tv.wait_for_selector("text=Rematch")
        self.assertRegex(tv.inner_text("#stage"), "wins the game!|share the win!")
        page.click("text=Rematch: same players and settings")
        page.wait_for_function("G.number === 1")
        self.assertEqual(self.g.GAME.d["settings"]["game"], "points")


class Extras(PageCase):
    def test_paatemismode_from_another_phone(self):
        game = self.a_game("Aino", "Mikko", cards=2, everyone=True, tokens=0)
        self.show(game)
        for t in game.d["teams"]:
            t["tokens"] = 0
        aino, mikko = self.phone_page("Aino"), self.phone_page("Mikko")
        self.assertIn("half a token", mikko.inner_text("#nameWhy"))
        self.assertIn("for a token", aino.inner_text("#nameWhy"))
        mikko.fill("#nA", game.d["song"]["artist"])
        mikko.fill("#nT", game.d["song"]["title"])
        mikko.locator("#nT").blur()
        mikko.wait_for_timeout(150)
        aino.locator("#line .gap").nth(0).click()
        aino.wait_for_function("G.gap === 0")
        aino.click('text="Lock in"')
        aino.wait_for_selector("text=Mikko knew it too")
        self.update(mikko)
        self.assertIn("Tokens: ½", mikko.inner_text("#head"))

    def test_half_a_token_for_the_artist(self):
        game = self.a_game("Aino", "Mikko", cards=2, tokens=0, partial="half", earn="names")
        for t in game.d["teams"]:
            t.update(tokens=0)
        self.show(game)
        aino, tv = self.phone_page("Aino"), self.tv()
        self.assertIn("half a token", aino.inner_text("#nameWhy"))
        aino.fill("#nA", game.d["song"]["artist"])
        aino.locator("#line .gap").nth(0).click()
        aino.wait_for_function("G.gap === 0")
        aino.click('text="Lock in"')
        tv.wait_for_selector("text=✓ +½ token (tap to undo)")
        aino.wait_for_selector("text=Fix it on the main screen")       # fair play: not on phones
        self.assertEqual(aino.locator("text=✓ +½ token (tap to undo)").count(), 0)
        for page in (aino, tv):
            self.assertEqual(page.evaluate(LAYOUT), [])
        tv.click("text=Count it as right: +1 token")                   # the friends say it was right
        tv.wait_for_selector("text=✓ +1 token (tap to undo)")
        tv.click("text=Count one as right: +½ token")
        tv.wait_for_selector("text=✓ +½ token (tap to undo)")
        aino.click('text="Next song"')
        tv.wait_for_selector("text=Tokens: ½")

    def test_no_half_button_with_the_classic_rules(self):
        self.show(self.a_game("Aino", "Mikko", cards=2, earn="names", phase="revealed"))
        self.assertNotIn("½", self.tv().inner_text("#stage"))

    def test_no_fields_on_other_phones_when_it_is_off(self):
        self.show(self.a_game("Aino", "Mikko", cards=2))
        self.assertFalse(self.phone_page("Mikko").is_visible("#name"))

    def test_tokens_are_named(self):
        """They were a row of dots that nobody recognised."""
        self.show(self.a_game("Aino", "Mikko"))
        self.assertIn("Tokens: 2", self.phone_page("Mikko").inner_text("#head"))
        tv = self.tv()
        self.assertEqual(tv.inner_text("#teams").count("Tokens: 2"), 2)
        self.g.GAME.d["teams"][1]["half"] = 1
        self.g.changed()
        self.update(tv)
        self.assertEqual(tv.inner_text("#teams").count("Tokens: 2½"), 1)

    def test_film_music_asks_for_the_film(self):
        self.show(self.a_game("Aino", "Mikko", film=True))
        page = self.phone_page("Aino")
        self.assertEqual(page.get_attribute("#nA", "placeholder"), "Composer")
        self.assertEqual(page.get_attribute("#nT", "placeholder"), "Film")
        self.assertIn("Name the film", page.inner_text("#nameWhy"))

    def test_the_last_round_is_announced(self):
        game = self.a_game("Aino", "Mikko", cards=4, goal=4, equal=True)
        game.d["turn"], game.d["lap"] = 1, []
        self.show(game)
        for page in (self.tv(), self.phone_page("Mikko")):
            self.assertIn("Aino has 4 tiles. Those who can still reach it finish the round.",
                          page.inner_text("body"))

    def test_a_player_without_a_chance_is_told_why(self):
        game = self.a_game("Aino", "Mikko", "Liisa", cards=4, goal=4, equal=True, phase="won")
        game.d.update(places=[0], no_turn=[2])
        self.show(game)
        for page in (self.tv(), self.phone_page("Liisa")):
            self.assertIn("No turn for Liisa: 4 tiles are out of reach.", page.inner_text("body"))


class OwnPhones(PageCase):
    """Each player has their own phone: it plays only for its player, and can't switch later."""

    def test_two_phones_each_their_own_player(self):
        game = self.a_game("Aino", "Mikko", cards=2, tokens=2, phones="own")
        game.d["turn"] = 0
        self.show(game)
        aino, mikko = self.phone_page(), self.phone_page()
        self.assertEqual(aino.locator('text="One phone for everyone"').count(), 0)
        self.assertIn("only until the first song is over", aino.inner_text("#main"))
        aino.click('text="Aino"')
        aino.wait_for_function("me_ === 'Aino'")
        mikko.click('text="Aino"')                                   # taken
        mikko.wait_for_selector("text=Another phone plays as Aino already.")
        mikko.click('text="Mikko"')
        mikko.wait_for_function("me_ === 'Mikko'")
        self.assertEqual(self.g.phone_player(self.g.GAME, aino.evaluate("PHONE_ID")), 0)
        # Later in the game the name can't be opened for another player.
        self.g.GAME.d["round"] = 3
        self.g.changed()
        self.update(aino)
        aino.wait_for_function("mayChange === false")
        self.assertEqual(aino.locator("#head button", has_text="Aino").count(), 0)
        self.assertIn("Aino", aino.inner_text("#head"))

    def test_a_reload_remembers_the_player(self):
        game = self.a_game("Aino", "Mikko", cards=2, phones="own")
        self.show(game)
        aino = self.phone_page("Aino")
        aino.wait_for_function("me_ === 'Aino'")
        aino.reload()
        aino.wait_for_function("started && me_ === 'Aino'")
        self.assertIn("Aino", aino.inner_text("#head"))

    def test_developer_mode_is_shown(self):
        self.g.DEV["on"] = True
        self.addCleanup(self.g.DEV.update, on=False)
        game = self.a_game("Aino", "Mikko", cards=2, phones="own")
        self.show(game)
        tv, phone = self.tv(), self.phone_page("Mikko")
        tv.wait_for_selector("#devMode", state="visible")
        phone.wait_for_selector("text=Developer mode")
