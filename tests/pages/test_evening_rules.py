"""The rules of a game evening, played on phones in the browser: a token for naming the song,
steals that win a tile, and tokens that are spent. (A 4-player game on 2026-12-31 earned no
token in 16 songs.)"""
from browser import PageCase


class NamingOnThePhone(PageCase):
    def game_at(self, gap_right, **changes):
        game = self.a_game("Aino", "Mikko", "Liisa", "Pekka", cards=2, steal=15, **changes)
        game.d["turn"] = 0
        song, cards = game.d["song"], game.active["cards"]
        right = sum(c["year"] <= song["year"] for c in cards)
        return game, song, right if gap_right else (right + 1) % (len(cards) + 1)

    def play(self, game, song, gap, artist, title):
        self.show(game)
        aino = self.phone_page("Aino")
        aino.fill("#nA", artist)
        aino.fill("#nT", title)
        aino.locator("#line .gap").nth(gap).click()
        aino.wait_for_function("G.gap === %d" % gap)
        aino.click('text="Lock in"')
        aino.wait_for_function("G.phase !== 'guess'")                # the lock has reached the game
        return aino

    def test_the_right_names_and_place_earn_a_token(self):
        game, song, gap = self.game_at(True)
        aino = self.play(game, song, gap, song["artist"], song["title"])
        tv = self.tv()
        if self.g.GAME.d["phase"] == "steal":                      # the others pass
            self.ask("/api/reveal", {"round": self.g.GAME.d["round"]})
        tv.wait_for_selector("text=✓ +1 token (tap to undo)")       # the main screen shows it
        aino.wait_for_selector("text=Fix it on the main screen")
        self.assertTrue(self.g.GAME.d["naming"]["artist_ok"] and self.g.GAME.d["naming"]["title_ok"])
        before = self.g.GAME.d["teams"][0]["tokens"]
        self.ask("/api/next", {"round": self.g.GAME.d["round"]})
        self.assertEqual(self.g.GAME.d["teams"][0]["tokens"], before + 1)

    def test_the_right_names_and_a_wrong_place_earn_a_token_too(self):
        """The classic rules (the default from 3.3.0 on): naming is its own token."""
        game, song, gap = self.game_at(False)
        self.assertEqual(game.d["settings"]["earn"], "names")
        self.play(game, song, gap, song["artist"].upper(), song["title"].lower())
        if self.g.GAME.d["phase"] == "steal":
            self.ask("/api/reveal", {"round": self.g.GAME.d["round"]})
        self.assertIs(self.g.GAME.d["bonus"], True)


class FourPhonesAndTheTV(PageCase):
    """Everything open at once, as on a game evening: the TV and four phones."""

    def test_naming_survives_the_others_and_the_tv(self):
        game = self.a_game("Aino", "Mikko", "Liisa", "Pekka", cards=2, steal=15)
        game.d["turn"] = 0
        song, cards = game.d["song"], game.active["cards"]
        gap = sum(c["year"] <= song["year"] for c in cards)
        self.show(game)
        tv = self.tv()
        phones = {n: self.phone_page(n) for n in ("Aino", "Mikko", "Liisa", "Pekka")}
        aino = phones["Aino"]
        aino.fill("#nA", song["artist"])
        aino.fill("#nT", song["title"])
        aino.locator("#line .gap").nth(gap).click()
        aino.wait_for_function("G.gap === %d" % gap)
        tv.wait_for_timeout(800)                                     # everybody polls meanwhile
        self.assertEqual(self.g.GAME.d["naming"], {"artist": song["artist"], "title": song["title"]})
        tv.click('text="Lock in"')                                   # locked on the main screen
        tv.wait_for_function("G.phase !== 'guess'")
        self.assertEqual(self.g.GAME.d["naming"], {"artist": song["artist"], "title": song["title"]})
        for n in ("Mikko", "Liisa", "Pekka"):                        # nobody steals
            p = phones[n]
            p.wait_for_function("G.phase === 'steal' || G.phase === 'revealed'")
            if p.evaluate("G.phase") == "steal" and p.locator('text="No steal"').count():
                p.click('text="No steal"')
        tv.wait_for_function("G.phase === 'revealed'")
        d = self.g.GAME.d
        self.assertTrue(d["naming"] and d["naming"]["artist_ok"] and d["naming"]["title_ok"], d["naming"])
        self.assertIs(d["bonus"], True)


class SleepingPhones(PageCase):
    """Phones stop asking when their screens lock (people listen to the song). After 15 s
    the main screen thinks there are no phones, and shows its own empty name fields."""

    def test_locking_on_the_tv_keeps_what_the_phone_typed(self):
        game = self.a_game("Aino", "Mikko", "Liisa", "Pekka", cards=2, steal=15)
        game.d["turn"] = 0
        song, cards = game.d["song"], game.active["cards"]
        gap = sum(c["year"] <= song["year"] for c in cards)
        self.show(game)
        tv, aino = self.tv(), self.phone_page("Aino")
        aino.fill("#nA", song["artist"])
        aino.fill("#nT", song["title"])
        aino.locator("#line .gap").nth(gap).click()
        aino.wait_for_function("G.gap === %d" % gap)
        aino.close()                                                 # the phone's screen locks
        self.g.PHONE_SEEN = 0                                        # 15 s later
        self.g.changed()
        tv.wait_for_function("!phones")
        tv.click('text="Lock in"')
        tv.wait_for_function("G.phase !== 'guess'")
        self.assertEqual(self.g.GAME.d["naming"], {"artist": song["artist"], "title": song["title"]})


class PlayingOnTheHost(PageCase):
    """One player with a phone, another on the main screen (2027-01-01: the main screen hid
    its name fields as soon as any phone was there)."""

    def test_the_main_screen_asks_the_names_of_the_player_without_a_phone(self):
        game = self.a_game("Aino", "Mikko", cards=2, phones="own")
        game.d["turn"] = 1                                           # Mikko: no phone
        song, cards = game.d["song"], game.active["cards"]
        gap = sum(c["year"] <= song["year"] for c in cards)
        self.show(game)
        aino, tv = self.phone_page("Aino"), self.tv()
        aino.wait_for_function("me_ === 'Aino'")
        tv.wait_for_function("G.with_phone.includes(0) && phones")
        tv.wait_for_selector("#name", state="visible")               # Mikko types here
        tv.fill("#nA", song["artist"])
        tv.fill("#nT", song["title"])
        tv.locator("#line .gap").nth(gap).click()
        tv.wait_for_function("G.gap === %d" % gap)
        tv.click('text="Lock in"')
        tv.wait_for_function("G.phase !== 'guess'")
        if self.g.GAME.d["phase"] == "steal":
            self.ask("/api/reveal", {"round": self.g.GAME.d["round"]})
        self.assertIs(self.g.GAME.d["bonus"], True)

    def test_on_a_phone_players_turn_the_main_screen_leaves_the_names_to_the_phone(self):
        game = self.a_game("Aino", "Mikko", cards=2, phones="own")
        game.d["turn"] = 0                                           # Aino: has a phone
        self.show(game)
        aino, tv = self.phone_page("Aino"), self.tv()
        aino.wait_for_function("me_ === 'Aino'")
        tv.wait_for_function("G.with_phone.includes(0) && phones")
        self.assertTrue(tv.is_hidden("#name"))


class EarnedTokenShows(PageCase):
    """An earned token is paid with the next song: it shows at once as (+1), also when the
    song won the game (2027-01-01: it never showed then)."""

    def test_revealed_and_won(self):
        game = self.a_game("Aino", "Mikko", cards=2, phase="revealed")
        game.d["bonus"] = True
        self.show(game)
        tv, aino = self.tv(), self.phone_page("Aino")
        turn = game.d["teams"][game.d["turn"]]["name"]
        for page in (tv, self.phone_page(turn)):
            page.wait_for_selector("text=Tokens: 2 (+1)")
        game.d["bonus"] = "half"
        self.show(game, tv)
        tv.wait_for_selector("text=Tokens: 2 (+½)")
