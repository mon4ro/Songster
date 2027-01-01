"""The phone page in a real browser, alone and together with others."""
from browser import LAYOUT, PageCase


class PhoneLooks(PageCase):
    def test_every_situation_fits_a_small_phone(self):
        self.show(self.a_game("Aino", "Mikko"))
        mine, other = self.phone_page("Aino", 340, 640), self.phone_page("Mikko", 340, 640)
        for phase in ("guess", "steal", "revealed", "won"):
            for cards, missed, long in ((0, 0, 0), (5, 3, 1), (18, 8, 0)):
                if phase == "steal" and not cards:
                    continue
                self.show(self.a_game("Aino", "Mikko", "Maximilian Pitkäni", cards=cards,
                                      missed=missed, phase=phase, long=long), mine, other)
                for who, page in (("turn", mine), ("other", other)):
                    with self.subTest(phase=phase, cards=cards, long=long, who=who):
                        self.assertEqual(page.evaluate(LAYOUT), [])

    def test_the_last_button_is_not_under_the_bar(self):
        self.show(self.a_game("Aino", "Mikko", cards=8, missed=3))
        page = self.phone_page("Aino")
        page.evaluate("scrollTo(0, document.body.scrollHeight)")
        last = page.locator("text=Doesn't play: swap").bounding_box()
        self.assertLessEqual(last["y"] + last["height"], page.locator("#bar").bounding_box()["y"])


class PhoneWorks(PageCase):
    def test_before_the_game(self):
        page = self.phone_page()
        self.assertIn("Who are you?", page.inner_text("#main"))               # the lobby (3.8.0)

    def test_a_wrong_key(self):
        page = self.open("/p?k=wrong1", 390, 780)
        page.wait_for_selector("text=Scan the QR code")

    def test_it_remembers_the_player(self):
        self.show(self.a_game("Aino", "Mikko"))
        page = self.phone_page("Aino")
        page.wait_for_selector("text=Your turn")
        page.reload()
        page.wait_for_selector("text=Your turn")

    def test_only_the_player_at_turn_can_guess(self):
        self.show(self.a_game("Aino", "Mikko", cards=2))
        page = self.phone_page("Mikko")
        page.wait_for_selector("text=Aino's turn")
        self.assertEqual(page.locator("#line .gap:not(:disabled)").count(), 0)
        self.assertFalse(page.is_visible("text=Lock in"))

    def test_a_guess_with_names_and_a_steal_seen_by_a_third(self):
        game = self.a_game("Aino", "Mikko", "Liisa", cards=2)
        game.d["song"]["year"] = 2025
        self.show(game)
        aino, mikko, liisa = (self.phone_page(n) for n in ("Aino", "Mikko", "Liisa"))
        aino.locator("#line .gap").nth(0).click()
        aino.wait_for_function("G.gap === 0")
        aino.fill("#nA", "Someone")
        aino.click('text="Lock in"')
        aino.wait_for_selector("text=Locked in")
        self.assertEqual(self.g.GAME.d["naming"], {"artist": "Someone", "title": ""})
        self.update(mikko, liisa)
        self.assertEqual(mikko.locator("#line .gap:not(:disabled)").count(), 2)
        mikko.locator("#line .gap").nth(2).click()
        mikko.wait_for_selector("text=Your steal is in")
        self.update(liisa)
        self.assertIn("Mikko steals", liisa.inner_text("#line"))
        self.assertEqual(liisa.locator("#line .gap:not(:disabled)").count(), 1)
        liisa.click('text="No steal"')
        liisa.wait_for_selector("text=Stolen by Mikko!")
        self.update(aino)
        self.assertIn("✗ Artist: Someone", aino.inner_text("#main"))
        aino.click("text=Next song")
        self.update(mikko)
        mikko.wait_for_selector("text=Your turn")

    def test_playing_on_from_any_phone(self):
        self.show(self.a_game("Aino", "Mikko", "Liisa", cards=3, goal=4, phase="won"))
        aino, liisa = self.phone_page("Aino", 340, 640), self.phone_page("Liisa", 340, 640)
        for page in (aino, liisa):
            page.wait_for_selector("text=Do you want to continue with the remaining players?")
            self.assertEqual(page.evaluate(LAYOUT), [])
        liisa.click("text=Continue for 2nd place")
        self.update(aino)
        aino.wait_for_selector("text=You finished 1st. The others play on.")
        self.assertEqual(self.g.GAME.d["turn"], 1)

    def test_one_phone_for_everyone(self):
        game = self.a_game("Aino", "Mikko", cards=1)
        game.d["song"]["year"] = 2025
        self.show(game)
        page = self.phone_page()
        page.click("text=One phone for everyone")
        page.wait_for_selector("text=Phone to Aino")
        page.locator("#line .gap").nth(0).click()
        page.wait_for_function("G.gap === 0")
        page.click('text="Lock in"')
        page.click("text=Mikko steals")
        page.locator("#line .gap").nth(1).click()
        page.wait_for_selector("text=Stolen by Mikko!")

    def test_typed_text_is_sent_when_time_runs_out(self):
        game = self.a_game("Aino", "Mikko", cards=1)
        self.show(game)
        page = self.phone_page("Aino")
        self.g.GAME.d["deadline"] = self.g.time.time() + 0.6
        self.g.changed()
        self.update(page)
        page.fill("#nT", "Last letters")
        page.wait_for_function("sentAt === G.round")
        page.wait_for_timeout(100)
        self.assertEqual(self.g.GAME.d["naming"]["title"], "Last letters")

    def test_news_does_not_close_the_keyboard(self):
        self.show(self.a_game("Aino", "Mikko"))
        page = self.phone_page("Aino")
        page.fill("#nA", "Half a na")
        self.g.changed()
        self.update(page)
        self.assertEqual((page.evaluate("document.activeElement.id"), page.input_value("#nA")),
                         ("nA", "Half a na"))

    def test_the_next_song_starts_with_empty_fields(self):
        self.show(self.a_game("Aino"))
        page = self.phone_page("Aino")
        page.fill("#nA", "Old answer")
        self.ask("/api/swap", {})
        self.update(page)
        self.assertEqual(page.input_value("#nA"), "")

    def test_pause_and_end_from_any_phone(self):
        self.show(self.a_game("Aino", "Mikko"))
        page = self.phone_page("Mikko")
        page.click('[aria-label="Pause the game"]')
        page.wait_for_selector("#paused h2")
        page.click("text=End game")
        self.assertIsNotNone(self.g.GAME)
        page.click("text=Press again to end")
        page.wait_for_selector("text=Who are you?")
        self.assertIsNone(self.g.GAME)

    def test_a_report_with_another_song(self):
        self.show(self.a_game("Aino", "Mikko", phase="revealed"))
        song = self.g.GAME.d["song"]["id"]
        page = self.phone_page("Mikko")
        page.click("text=Report this song")
        page.click("text=Nobody knows it")
        page.click("#repReplay")
        page.wait_for_function("G.phase === 'guess'")
        self.assertEqual(self.read("bad_songs.json"), {song: "nobody knows it"})
        self.assertEqual(self.read("reports.json")["reports"][0]["by"], "Mikko")


class LobbyOnPhones(PageCase):
    """Before the game, phones choose their names, and the main screen shows who has joined."""

    def setUp(self):
        super().setUp()
        self.g.LOBBY["phones"].clear()
        self.g.RESULTS[:] = [{"began": 1, "time": 2, "game": "lightning", "goal": 5, "kids": False,
                              "film": False, "winner": "Aino", "players": [
                                  {"name": n, "tiles": 5, "turns": 5, "placed": 4, "named": 1,
                                   "stolen": 0, "knew": 0, "points": 0, "place": None}
                                  for n in ("Aino", "Mikko")]}]

    def test_from_the_phones_to_the_game(self):
        tv = self.tv()
        aino, new = self.phone_page(), self.phone_page()
        aino.wait_for_selector("text=Who are you?")
        aino.click('text="Aino"')                                       # a recent player
        aino.wait_for_selector("text=You're in as Aino")
        new.fill("#newName", "Liisa")                                   # someone new
        new.click('text="Join"')
        new.wait_for_selector("text=You're in as Liisa")
        tv.wait_for_function("[...document.querySelectorAll('#names input')].map(b => b.value).join() .includes('Liisa')")
        self.assertEqual([x for x in tv.evaluate("[...document.querySelectorAll('#names input')].map(b => b.value)") if x],
                         ["Aino", "Liisa"])
        self.assertIn("Aino ✓", tv.text_content("#joinedChips"))
        tv.locator("#names input").nth(2).fill("Pekka")                 # plays on the main screen
        self.assertIn("Pekka · plays here", tv.text_content("#joinedChips"))
        new.click("text=Not you? Change")                              # Liisa leaves again
        new.wait_for_selector("text=Who are you?")
        tv.wait_for_function("!document.getElementById('joinedChips').textContent.includes('Liisa')")
        self.assertNotIn("Liisa", tv.evaluate("[...document.querySelectorAll('#names input')].map(b => b.value).join()"))
        tv.click("#begin")
        tv.wait_for_selector("#table", state="visible")
        aino.wait_for_function("me_ === 'Aino'")                        # tied without choosing again
        self.assertEqual(aino.locator("text=Who's holding this phone?").count(), 0)

    def test_the_main_screen_removes_a_phone(self):
        tv, phone = self.tv(), self.phone_page()
        phone.click('text="Mikko"')
        tv.wait_for_selector("#joinedChips >> text=Mikko ✓")
        tv.click("#joinedChips button")
        phone.wait_for_selector("text=Who are you?")
        tv.wait_for_function("![...document.querySelectorAll('#names input')].some(b => b.value === 'Mikko')")

    def test_a_half_typed_name_stays_while_others_join(self):
        a, b = self.phone_page(), self.phone_page()
        a.fill("#newName", "Lii")
        b.click('text="Mikko"')
        a.wait_for_timeout(1500)                                        # a.redraws meanwhile
        self.assertEqual(a.input_value("#newName"), "Lii")
