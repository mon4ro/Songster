"""The TV page in a real browser."""
import os

from browser import LAYOUT, OVERLAPS, PageCase


class TvLooks(PageCase):
    def test_every_situation_fits_the_screen(self):
        tv = self.tv()
        for phase in ("guess", "steal", "revealed", "won"):
            for cards, missed, long in ((0, 0, 0), (1, 1, 0), (5, 3, 1), (9, 12, 1), (18, 8, 0)):
                if phase == "steal" and not cards:
                    continue
                with self.subTest(phase=phase, cards=cards, missed=missed, long=long):
                    self.show(self.a_game("Aino", "Mikko", "Maximilian Pitkäni", "D", cards=cards,
                                          missed=missed, phase=phase, long=long), tv)
                    self.assertEqual(tv.evaluate(LAYOUT), [])

    def test_no_scrolling_during_a_game(self):
        """On a laptop too, with everything that a turn can show."""
        tv = self.tv()
        for phase in ("guess", "steal", "revealed"):
            for cards in (0, 4, 9, 18):
                for phones in (False, True):
                    if phase == "steal" and not cards:
                        continue
                    game = self.a_game("Aino", "Mikko", "Liisa", cards=cards, missed=5, phase=phase)
                    game.d["deadline"] = self.g.time.time() + 100
                    self.g.PHONE_SEEN = self.g.time.time() if phones else 0
                    self.show(game, tv)
                    with self.subTest(phase=phase, cards=cards, phones=phones):
                        self.assertLessEqual(
                            tv.evaluate("document.documentElement.scrollHeight"), 780)
                        self.assertEqual(tv.evaluate(OVERLAPS), [])

    def test_a_small_window(self):
        tv = self.tv(800, 900)
        self.assertEqual(tv.evaluate(LAYOUT), [])
        self.show(self.a_game("Aino", "Mikko", cards=6, missed=6), tv)
        self.assertEqual(tv.evaluate(LAYOUT), [])

    def test_names_are_text_not_code(self):
        tv = self.tv()
        self.show(self.a_game("<img src=x>", "B"), tv)
        self.assertIn("<img src=x>", tv.inner_text("#teams"))
        self.assertEqual(tv.locator("#teams img").count(), 0)


class TvWorks(PageCase):
    def test_settings_reach_the_game(self):
        tv = self.tv()
        tv.locator("#names input").nth(0).fill("Aino")
        tv.locator("#names input").nth(1).fill("Mikko")
        for name, value in (("sound", "1"), ("region", "60"), ("mode", "metal,4"), ("era", "new"),
                            ("level", "hard"), ("goal", "classic,7"), ("history", "players"),
                            ("turnTime", "45"), ("stealTime", "0"), ("tokens", "1"), ("cards", "0"),
                            ("earn", "names"), ("partial", "half"), ("naming", "strict"), ("order", "random"), ("equal", ""),
                            ("everyone", "1"), ("rising", "grow"), ("phones", "passed"),
                            ("screens", "1"), ("start", "middle")):
            self.choose(tv, name, value)
        tv.click("#begin")
        tv.wait_for_selector("#table")
        s = dict(self.g.GAME.d["settings"])
        self.assertFalse(s.pop("kids") or s.pop("film"))
        self.assertEqual({k: s[k] for k in s if k not in ("genres", "eras")}, {
            "teams": ["Aino", "Mikko"], "sound": True, "finnish": 60, "level": "hard", "goal": 7,
            "game": "classic", "history": "players", "tokens": 1, "cards": 0, "earn": "names", "partial": "half", "turn": 45, "steal": 0, "naming": "strict",
            "screens": 1, "start": "middle", "order": "random", "equal": False,
            "everyone": True, "known": True, "rising": "grow", "phones": "passed"})
        self.assertEqual((s["genres"]["metal"], s["genres"]["jazz"]), (40, 10))
        self.assertGreater(s["eras"]["2010s"], 7)
        self.assertEqual(s["eras"]["1950s"], 0)

    def test_the_childrens_game(self):
        tv = self.tv()
        tv.locator("#names input").nth(0).fill("Aino")
        self.choose(tv, "goal", "classic,15")
        self.choose(tv, "naming", "strict")
        self.choose(tv, "mode", "kids")
        tv.wait_for_selector("text=50 Finnish children's songs")
        self.assertEqual(tv.input_value("#goal"), "lightning,5")
        self.assertEqual(tv.eval_on_selector_all("#goal option:not(:disabled)",
                                                 "o => o.map(x => x.value)"),
                         ["lightning,3", "lightning,5"])
        for hidden in ("#region", "#era", "#level", "#fine"):
            self.assertFalse(tv.is_visible(hidden), hidden)
        self.assertEqual(tv.evaluate(LAYOUT), [])
        self.choose(tv, "mode", "metal,4")                  # and back
        self.assertEqual((tv.input_value("#goal"), tv.input_value("#naming")),
                         ("classic,15", "strict"))
        self.assertTrue(tv.is_visible("#region") and not tv.evaluate("$('fine').hidden"))
        self.choose(tv, "mode", "kids")
        self.choose(tv, "goal", "lightning,3")
        tv.click("#begin")
        tv.wait_for_selector("#table")
        d = self.g.GAME.d
        self.assertEqual((d["settings"]["kids"], d["settings"]["goal"], d["settings"]["naming"]),
                         (True, 3, "aloud"))
        self.assertEqual(d["song"]["genre"], "lastenlaulut")

    def test_every_choice_on_the_page_is_known_to_the_game(self):
        """A choice that the game doesn't know would quietly become the default."""
        tv = self.tv()
        tv.locator("#names input").nth(0).fill("Aino")
        for name, key, read in (("turnTime", "turn", int), ("stealTime", "steal", int),
                                ("tokens", "tokens", int), ("cards", "cards", int), ("earn", "earn", str),
                                ("partial", "partial", str),
                                ("history", "history", str), ("naming", "naming", str),
                                ("screens", "screens", int), ("start", "start", str),
                                ("level", "level", str), ("region", "finnish", int),
                                ("order", "order", str)):
            for value in tv.eval_on_selector_all("#%s option" % name, "o => o.map(x => x.value)"):
                self.choose(tv, name, value)
                self.assertEqual(self.g.clean_settings(tv.evaluate("settings()"))[key], read(value))

    def test_the_page_starts_with_the_classic_rules(self):
        tv = self.tv()
        tv.locator("#names input").nth(0).fill("Aino")
        tv.click("#begin")
        tv.wait_for_selector("#table")
        team = self.g.GAME.d["teams"][0]
        self.assertEqual([self.g.GAME.d["settings"][k] for k in ("partial", "earn")], ["", "names"])
        self.assertEqual((team["tokens"], len(team["cards"])), (2, 1))
        self.assertEqual(tv.locator("#line .card").count(), 1)

    def test_the_rules_are_said_in_words(self):
        tv = self.tv()
        rules = lambda: tv.inner_text("#rulesNow")
        self.assertEqual(rules(), "Rules: classic, except everyone gets equal turns")
        for name, value, said in (("tokens", "0", "no tokens at the start"), ("cards", "0", "no card at the start"),
                                  ("earn", "all", "a token needs the right place too"),
                                  ("partial", "half", "half a token for one right name"),
                                  ("everyone", "1", "others can name the song too")):
            self.choose(tv, name, value)
            self.assertIn(said, rules())
        self.assertEqual(tv.evaluate(LAYOUT), [])
        self.reach(tv, "#rulesNow")
        tv.click("#rulesNow")
        tv.click("#useClassic")
        self.assertEqual(rules(), "Rules: classic")
        self.assertTrue(tv.is_disabled("#useClassic"))
        s = tv.evaluate("settings()")
        self.assertEqual([s[k] for k in ("game", "goal", "equal", "everyone", "cards", "tokens", "earn", "partial")],
                         ["classic", 10, False, False, 1, 2, "names", ""])
        for other in ("points,10", "trial,7"):
            self.choose(tv, "goal", other)
            self.assertFalse(tv.is_visible("#rules"))

    def test_an_error_is_shown(self):
        tv = self.tv()
        tv.click("#begin")
        tv.wait_for_selector("text=Add at least one player")

    def test_the_version_is_on_both_screens(self):
        tv = self.tv()
        self.assertEqual(tv.inner_text("#build"), "Songster " + self.g.version_text())
        self.assertRegex(tv.inner_text("#build"), r"^Songster \d+\.\d+\.\d+ \(\d{4}-\d\d-\d\d \d\d:\d\d\)$")
        self.show(self.a_game("A", "B"), tv)
        tv.reload()                                      # also when opened during a game
        tv.wait_for_selector("text=Songster " + self.g.version_text())

    def test_a_round_with_a_steal(self):
        tv = self.tv()
        game = self.a_game("Aino", "Mikko", cards=2)
        game.d["song"]["year"] = 2025
        self.show(game, tv)
        self.assertTrue(tv.is_disabled("text=Lock in"))
        tv.locator("#line .gap").nth(0).click()
        tv.wait_for_selector(".gap.me")
        tv.click("text=Lock in")
        tv.click("text=Mikko steals (1 token)")
        tv.locator("#line .gap").nth(2).click()
        tv.wait_for_selector("text=Stolen by Mikko!")
        tv.wait_for_selector("#missed >> text=Missed (1)")          # there and visible
        self.assertIn("2025", tv.inner_text("#missed"))
        tv.click("text=Next song")
        tv.wait_for_selector("text=Mikko's turn")

    def test_playing_on_for_the_next_places(self):
        tv = self.tv()
        self.show(self.a_game("Aino", "Mikko", "Liisa", cards=3, goal=4, phase="won"), tv)
        tv.wait_for_selector("text=Aino wins the game!")
        tv.wait_for_selector("text=Do you want to continue with the remaining players?")
        self.assertEqual(tv.evaluate(OVERLAPS), [])
        tv.click("text=Continue: play for 2nd place")
        tv.wait_for_selector("text=Mikko's turn")
        self.assertIn("1st place", tv.inner_text("#teams"))
        game = self.g.GAME
        game.active["cards"] = [dict(game.d["song"], id=str(y), year=y) for y in (1, 2, 3)]
        game.place({"gap": 3})
        game.lock({})
        if game.d["phase"] == "steal":
            game.reveal({})
        self.show(game, tv)
        tv.wait_for_selector("text=Mikko finishes 2nd!")
        self.assertIn("3rd Liisa", tv.inner_text("#places"))
        tv.click("text=New game")
        tv.wait_for_selector("#begin")

    def test_buying_a_tile(self):
        tv = self.tv()
        game = self.a_game("Aino", "Mikko", cards=3)
        self.show(game, tv)
        self.assertFalse(tv.is_visible("text=Buy this tile"))
        game.active["tokens"] = 5
        self.show(game, tv)
        self.assertEqual(tv.evaluate(LAYOUT) + tv.evaluate(OVERLAPS), [])
        tv.click("text=Buy this tile (3 tokens)")
        tv.wait_for_selector("text=Aino bought this tile.")
        self.assertFalse(tv.is_visible("text=+1 token"))

    def test_typed_names_are_sent_with_the_lock(self):
        tv = self.tv()
        game = self.a_game("Aino", "Mikko", cards=0)
        song = game.d["song"]
        self.show(game, tv)
        tv.fill("#nA", song["artist"])
        tv.fill("#nT", song["title"])
        tv.click("text=Lock in")
        tv.wait_for_selector("text=✓ Artist")
        tv.wait_for_selector("text=✓ Song")
        self.assertTrue(self.g.GAME.d["bonus"])

    def test_typing_is_not_disturbed_by_news(self):
        tv = self.tv()
        self.show(self.a_game("Aino", "Mikko"), tv)
        tv.fill("#nA", "Half a na")
        self.g.changed()
        self.update(tv)
        self.assertEqual(tv.input_value("#nA"), "Half a na")
        self.assertEqual(tv.evaluate("document.activeElement.id"), "nA")

    def test_keyboard(self):
        tv = self.tv()
        self.show(self.a_game("Aino", "Mikko", cards=3), tv)
        tv.keyboard.press("ArrowLeft")
        tv.wait_for_function("G.gap === 0")
        tv.keyboard.press("ArrowRight")
        tv.wait_for_function("G.gap === 1")
        tv.keyboard.press("Enter")
        tv.wait_for_function("G.phase === 'steal'")

    def test_the_sound_states(self):
        tv = self.tv()
        self.show(self.a_game("Aino", "Mikko"), tv)
        for state, message, wanted in (("searching", "", "Finding the next song"),
                                       ("error", "Music is closed.", "Press play to try again")):
            self.player.set(state, message)
            self.update(tv)
            self.assertIn(wanted, tv.inner_text("#note"))

    def test_the_countdown(self):
        tv = self.tv()
        game = self.a_game("Aino", "Mikko")
        game.d["deadline"] = self.g.time.time() + 65
        self.show(game, tv)
        self.assertRegex(tv.inner_text("#time"), r"^1:0[45]$")

    def test_pause_and_end(self):
        tv = self.tv()
        self.show(self.a_game("Aino", "Mikko"), tv)
        tv.click('#fl >> text="Pause"')
        tv.wait_for_selector("#paused h2")
        tv.click("#paused >> text=Continue")
        tv.wait_for_selector("#paused", state="hidden")
        tv.click("#quit")                                           # asks first (3.9.0)
        self.assertIsNotNone(self.g.GAME)
        tv.click("#endCount")
        tv.wait_for_selector("#begin")
        self.assertIsNone(self.g.GAME)

    def test_a_report(self):
        tv = self.tv()
        self.show(self.a_game("Aino", "Mikko", phase="revealed"), tv)
        tv.click("text=Report this song")
        tv.click("text=Another title should be accepted")
        tv.fill("#repText", "Toinen nimi")
        tv.click("#repSend")
        tv.wait_for_selector("#report", state="hidden")
        entry = self.read("reports.json")["reports"][0]
        self.assertEqual((entry["details"], entry["by"]), ("Toinen nimi", "TV page"))
        self.assertIn("title", entry["problem"])

    def test_lost_contact(self):
        tv = self.tv()
        tv.route("**/api/**", lambda route: route.abort())
        tv.evaluate("refresh()")
        tv.wait_for_selector("text=Lost contact")

    def test_an_update_reloads_the_page(self):
        tv = self.tv()
        tv.evaluate("window.old = 1")
        self.g.VERSION = "newer"
        self.g.changed()
        tv.evaluate("refresh()")
        tv.wait_for_function("window.old === undefined")

    def test_adding_an_artist(self):
        asked = []
        self.g.add_artist = lambda *a: (asked.append(a), self.g.ADDED.update(
            message="Added 2 songs", busy=False), self.g.changed())
        tv = self.tv()
        self.reach(tv, "#addArtist")
        tv.fill("#addArtist", "Dirty Loops")
        self.choose(tv, "addGenre", "jazz")
        tv.click("#addGo")
        tv.wait_for_selector("text=Added 2 songs")
        self.assertEqual(asked, [("Dirty Loops", "jazz", "")])


class StartPage(PageCase):
    def test_a_neighbouring_era_comes_along(self):
        tv = self.tv()
        eras = "vals($('es'))"
        was = tv.evaluate(eras)
        self.reach(tv, "#es")
        tv.locator("#es [data-k='1980s']").fill(str(was["1980s"] + 20))
        now = tv.evaluate(eras)
        self.assertEqual({k: now[k] - was[k] for k in was if now[k] != was[k]},
                         {"1960s": 5, "1970s": 10, "1980s": 20, "1990s": 10, "2000s": 5})
        self.assertEqual(tv.input_value("#era"), "own")

    def test_an_era_that_is_off_stays_off(self):
        tv = self.tv()
        self.reach(tv, "#es")
        tv.locator("#es .sl", has_text="1970s").locator("[type=checkbox]").uncheck()
        tv.locator("#es [data-k='1980s']").fill("50")
        s = tv.evaluate("settings()")
        self.assertEqual((s["eras"]["1970s"], s["eras"]["1980s"]), (0, 50))
        tv.locator("#gs .sl", has_text="jazz").locator("[type=checkbox]").uncheck()
        self.assertEqual(tv.evaluate("settings()")["genres"]["jazz"], 0)
        self.assertEqual(tv.input_value("#mode"), "own")

    def test_the_text_tells_what_comes(self):
        tv = self.tv()
        self.choose(tv, "region", "0")
        self.choose(tv, "era", "80s")
        mix = self.g.Picker(self.g.clean_settings(dict(tv.evaluate("settings()"), teams=["x"]))).mix()
        # The first mix may mention the 1980s too: wait for this one's own share.
        self.reach(tv, "#es")
        tv.locator("#es .sl", has_text="1980s").filter(
            has_text="%d%%" % (100 * mix["era"]["1980s"] + 0.5)).wait_for()
        self.assertIn("from the 1980s", tv.inner_text("#mixInfo"))
        self.assertGreater(mix["era"]["1980s"], 0.4)
        self.assertNotIn("Finnish", tv.inner_text("#mixInfo"))

    def test_points_and_film_hide_what_they_do_not_use(self):
        tv = self.tv()
        self.choose(tv, "naming", "aloud")
        self.choose(tv, "goal", "points,15")
        for hidden in ("#tokens", "#cards", "#earn", "#partial", "#stealTime", "#order", "#equal", "#everyone"):
            self.assertFalse(tv.is_visible(hidden), hidden)
        self.assertEqual(tv.input_value("#naming"), "lenient")
        self.choose(tv, "mode", "film")
        self.assertFalse(tv.is_visible("#fine") or tv.is_visible("#region"))
        self.assertIn("film's premiere", tv.inner_text("#modeInfo"))
        self.assertEqual(tv.evaluate(LAYOUT), [])
        tv.locator("#names input").nth(0).fill("Aino")
        tv.click("#begin")
        tv.wait_for_selector("text=Song 1 of 15")
        self.assertEqual(self.g.GAME.d["song"]["genre"], "film music")

    def test_the_ensemble_the_party_mix_and_everything(self):
        tv = self.tv()
        def chosen():
            s = tv.evaluate("settings()")
            return s["known"], {k for k, v in s["genres"].items() if v}
        everything = set(self.g.GENRES) - {"lastenlaulut"}
        self.assertEqual(chosen(), (True, everything - {"anime/J-pop"}))                     # the default
        self.choose(tv, "mode", "party")
        self.assertEqual(chosen(), (True, everything - {
            "punk", "jazz", "classical", "progressive", "anime/J-pop"}))
        self.choose(tv, "mode", "all")
        self.assertEqual(chosen(), (False, everything))
        self.choose(tv, "mode", "punk,6")                                # all of its artists
        self.assertFalse(chosen()[0])
        self.choose(tv, "mode", "metal,4")
        self.assertTrue(chosen()[0])
        self.choose(tv, "mode", "anime/J-pop,6")
        self.assertEqual(tv.evaluate("settings()")["genres"]["anime/J-pop"], 30)
        self.assertEqual(tv.evaluate(LAYOUT), [])

    def last(self, **settings):
        """The start page after a game with these settings."""
        tv = self.tv()
        tv.evaluate("last => { S.last = last; fillSetup() }", dict(self.settings(), **settings))
        s = tv.evaluate("settings()")
        return tv.input_value("#mode"), s["known"], s["genres"]

    def test_the_last_games_music_comes_back(self):
        for mode in ("", "party", "all", "metal,4", "indie,6", "anime/J-pop,6"):
            tv = self.tv()
            self.choose(tv, "mode", mode)
            s = tv.evaluate("settings()")
            self.assertEqual(self.last(genres=s["genres"], known=s["known"]),
                             (mode, s["known"], s["genres"]))

    def test_a_game_from_before_indie(self):
        old = {k: v for k, v in self.g.GENRES.items() if k != "indie"} | {"anime/J-pop": 5}
        self.assertEqual(self.last(genres=old), ("", True, self.g.GENRES))
        mode, known, genres = self.last(genres=dict(old, jazz=0))          # their own mix
        self.assertEqual((mode, known, genres["jazz"], genres["indie"]), ("own", False, 0, 8))

    def test_everything_is_as_in_the_last_game(self):
        tv = self.tv()
        tv.locator("#names input").nth(0).fill("Aino")
        tv.locator("#names input").nth(1).fill("Mikko")
        for name, value in (("goal", "classic,10"), ("region", "60"), ("turnTime", "45"),
                            ("equal", ""), ("everyone", "1"), ("era", "90s"), ("mode", "metal,4")):
            self.choose(tv, name, value)
        self.reach(tv, "#gs")
        tv.locator("#gs [data-k='jazz']").fill("33")
        tv.keyboard.press("Escape")                                   # close Settings
        sent = tv.evaluate("settings()")
        tv.click("#begin")
        tv.wait_for_selector("#table")
        self.phone("/api/quit", {})
        again = self.tv()
        self.assertEqual(again.evaluate("settings()"), sent)

    def test_games_and_statistics(self):
        self.g.RESULTS += [{"began": 1_798_000_000 + i * 9000, "time": 1_798_002_400 + i * 9000,
                            "game": "classic", "goal": 7, "songs": 30, "winner": "Aino",
                            "mix": {"genre": {"pop": 0.5, "rock": 0.5}, "era": {"1980s": 1},
                                    "region": {"INT": 1}},
                            "players": [dict(name=n, turns=9, placed=5, named=2, stolen=1, knew=0,
                                             tiles=t, points=0, place=p)
                                        for n, t, p in (("Aino", 7, 1), ("Mikko", 4, 2))]}
                           for i in range(10)]
        self.g.PLAYED.append({"game": 1_798_000_000, "round": 1, "genre": "pop", "era": "1980s",
                              "region": "INT", "wait": 4.5})
        tv = self.tv()
        self.reach(tv, "#games")
        tv.wait_for_selector("#games td")
        self.assertEqual(tv.locator("#games tr").count(), 9)
        self.assertIn("40 min", tv.inner_text("#games"))
        self.assertIn("Aino 7, Mikko 4", tv.inner_text("#games"))
        self.assertIn("4.5 s", tv.inner_text("#waitInfo"))
        self.assertIn("1 / 1", tv.inner_text("#played"))
        self.assertEqual(tv.evaluate(LAYOUT), [])
        tv.click("text=Show all games")
        tv.wait_for_function("document.querySelectorAll('#games tr').length === 11")


class SortedAndCounted(PageCase):
    def results(self):
        people = (("Aino", 40, 20, 9, 1), ("Mikko", 40, 30, 2, 5), ("Liisa", 2, 2, 0, 0))
        self.g.RESULTS[:] = [{"began": 1, "time": 2, "game": "classic", "goal": 7, "winner": "Aino",
                              "players": [dict(name=n, turns=t, placed=p, named=k, stolen=s, knew=0, tiles=5,
                                               points=0, place=i) for i, (n, t, p, k, s) in enumerate(people, 1)]}]

    def names(self, tv):
        return tv.locator("#board td:first-child").all_inner_texts()

    def test_the_leaderboard_is_sorted_by_the_heading_pressed(self):
        self.results()
        tv = self.tv()
        self.reach(tv, "#board")
        self.assertEqual(self.names(tv), ["Aino", "Liisa", "Mikko"])         # by wins, as before
        tv.click("#board th button:has-text('Right place')")
        self.assertEqual(self.names(tv), ["Liisa", "Mikko", "Aino"])         # by the percentage: 100%, 75%, 50%
        self.assertEqual(tv.get_attribute("#board th:has-text('Right place')", "aria-sort"), "descending")
        tv.click("#board th button:has-text('Right place')")
        self.assertEqual(self.names(tv), ["Aino", "Mikko", "Liisa"])
        tv.click("#board th button:has-text('Turns')")                      # the turns have a column of their own
        self.assertEqual(self.names(tv)[2], "Liisa")
        tv.click("#board th button:has-text('Steals')")
        self.g.changed()                                                     # news: the order stays
        tv.wait_for_timeout(1200)
        self.assertEqual(self.names(tv), ["Mikko", "Aino", "Liisa"])
        tv.click("#board th button:has-text('Name')")
        self.assertEqual(self.names(tv), ["Aino", "Liisa", "Mikko"])         # names from A
        self.assertNotIn("turns)", tv.inner_text("#board"))
        self.assertEqual(tv.evaluate(LAYOUT), [])

    def test_players_with_few_turns_can_be_hidden(self):
        self.results()
        tv = self.tv()
        self.reach(tv, "#board")
        self.assertIn("Liisa", self.names(tv))
        self.assertFalse(tv.is_visible("#fewHidden"))
        tv.check("#fewTurns")                                                # Liisa has 2 turns
        self.assertEqual(sorted(self.names(tv)), ["Aino", "Mikko"])
        self.assertEqual(tv.inner_text("#fewHidden"), "1 player is hidden.")
        tv.reload()                                                          # the choice is remembered
        self.reach(tv, "#board")
        self.assertTrue(tv.is_checked("#fewTurns"))
        self.assertNotIn("Liisa", self.names(tv))
        tv.uncheck("#fewTurns")
        self.assertIn("Liisa", self.names(tv))
        self.assertEqual(tv.evaluate(LAYOUT), [])

    def test_a_players_statistics(self):
        self.results()
        one = {"game": 1, "round": 1, "time": 1, "bought": False}
        self.g.PLAYED[:] = [dict(one, player="Aino", right=i % 4 > 0, era="1980s", genre="pop", typed=True,
                                 artist_ok=i < 4, title_ok=i < 2, steals=[{"player": "Aino", "right": i < 3}])
                            for i in range(8)] + [
            dict(one, player="Aino", right=False, era="1960s", genre="soul/funk/disco")] * 5 + [
            dict(one, player="Mikko", right=True, era="1990s", genre="rock")]
        tv = self.tv()
        self.reach(tv, "#statWho")
        tv.wait_for_selector("#statBox >> text=Strongest: 1980s (75%) and pop (75%). Weakest: 1960s (0%)")
        self.assertIn("6 / 8", tv.inner_text("#statBox"))
        facts = " ".join(tv.inner_text("#statBox .facts").split())
        for fact in ("50% artists named right", "25% songs named right, of 8", "3 of 8 steals right"):
            self.assertIn(fact, facts)
        self.assertEqual(tv.locator("#statBox .board td:first-child").all_inner_texts(), ["Liisa", "Mikko"])
        self.assertEqual(tv.evaluate(LAYOUT), [])
        tv.select_option("#statWho", "Mikko")
        self.assertIn("1 / 1", tv.inner_text("#statBox"))
        self.assertNotIn("Strongest", tv.inner_text("#statBox"))
        self.assertNotIn("named right", tv.inner_text("#statBox"))    # nothing known: nothing said

    def test_no_statistics_yet(self):
        tv = self.tv()
        self.reach(tv, "#statWho")
        tv.wait_for_selector("text=Nothing yet: play a game")
        self.assertTrue(tv.is_hidden("#statWho"))


class Compatibility(PageCase):
    def test_an_untested_mac_is_told_first(self):
        self.g.COMPAT.update(ok=None, text="macOS 27.0 with Music 1.7 hasn't been tested yet.")
        tv = self.tv()
        text = tv.inner_text("#soundInfo")
        self.assertTrue(text.startswith("macOS 27.0 with Music 1.7 hasn't been tested yet."), text)
        self.assertIn("Using ", text)                      # the rest is still there


class PlayerAppStatus(PageCase):
    CLOSED = {"text": "Spotify isn't open.", "stops": True, "link": "spotify:",
              "name": "Open Spotify"}

    def test_it_is_told_above_the_start_button_only_when_there_is_sound(self):
        self.g.TROUBLE["now"] = self.CLOSED
        tv = self.tv()
        self.assertEqual(tv.inner_text("#appInfo"), "Spotify isn't open. Open Spotify")
        self.assertEqual(tv.get_attribute("#appInfo a", "href"), "spotify:")
        self.assertEqual(tv.evaluate(LAYOUT), [])
        self.choose(tv, "sound", "")
        self.assertFalse(tv.is_visible("#appInfo"))
        self.choose(tv, "sound", "1")
        self.assertTrue(tv.is_visible("#appInfo"))
        self.g.TROUBLE["now"] = None                       # it was opened: the line goes away
        self.g.changed()
        self.update(tv)
        self.assertFalse(tv.is_visible("#appInfo"))

    def test_starting_says_why_not(self):
        self.g.PLAYER.app.trouble = lambda: self.CLOSED
        tv = self.tv()
        tv.locator("#names input").nth(0).fill("Aino")
        tv.click("#begin")
        tv.wait_for_selector("#oops:has-text(\"Spotify isn't open.\")")
        self.assertIsNone(self.g.GAME)


class FixNames(PageCase):
    files = {"results.json": [
        {"time": 1798470000 + i, "game": "lightning", "goal": 5, "winner": w, "songs": 8,
         "players": [{"name": n, "turns": 4, "placed": 3} for n in names]}
        for i, (w, names) in enumerate([("test1", ["test1", "Aino"]), ("Aino", ["Aino", "Mikko"]),
                                        ("Ainoo", ["Ainoo", "Mikko"])])]}

    def names(self, tv):
        return tv.eval_on_selector_all("#board tr", "r => r.slice(1).map(x => x.cells[0].textContent)")

    def test_merge_hide_and_undo(self):
        tv = self.tv()
        self.reach(tv, "#fixNames")
        tv.click("#fixNames summary")
        self.choose(tv, "fixFrom", "Ainoo")
        self.choose(tv, "fixInto", "Aino")
        tv.click("#fixMerge")
        tv.wait_for_selector("#fixList >> text=Ainoo is shown as Aino.")
        self.choose(tv, "fixHide", "test1")
        tv.click("#fixHideBtn")
        tv.wait_for_selector("#fixList >> text=test1 is hidden.")
        self.assertEqual(self.names(tv), ["Aino", "Mikko"])
        self.assertEqual(tv.evaluate(LAYOUT), [])
        tv.click("#fixList li:has-text('test1') button")
        tv.wait_for_function("[...document.querySelectorAll('#board td')].some(c => c.textContent === 'test1')")
        self.assertEqual(sorted(self.names(tv)), ["Aino", "Mikko", "test1"])

    def test_rename(self):
        tv = self.tv()
        self.reach(tv, "#fixNames")
        tv.click("#fixNames summary")
        self.choose(tv, "fixRename", "Mikko")
        tv.fill("#fixTo", "Mikko K")
        tv.click("#fixRenameBtn")
        tv.wait_for_selector("#fixList >> text=Mikko is shown as Mikko K.")
        self.assertIn("Mikko K", self.names(tv))
        self.assertEqual(tv.input_value("#fixTo"), "")

    def test_everyone_hidden_can_still_be_undone(self):
        tv = self.tv()
        self.reach(tv, "#fixNames")
        tv.click("#fixNames summary")
        for name in ("test1", "Aino", "Mikko", "Ainoo"):
            self.choose(tv, "fixHide", name)
            tv.click("#fixHideBtn")
            tv.wait_for_selector("#fixList >> text=%s is hidden." % name)
        self.assertFalse(tv.is_hidden("#boardBox"))
        self.assertTrue(tv.is_hidden("#board"))


class SoundLine(PageCase):
    """The start page says which music service this computer uses, and whether it's ready."""

    def line(self, **setup):
        tv = self.tv()
        setup.setdefault("apps", [setup.get("app", "Music")])  # one service: no choice
        for k, v in setup.items():
            tv.evaluate("([k, v]) => { S[k] = v; soundInfo() }", [k, v])
        return tv.inner_text("#soundLine"), tv.evaluate("document.getElementById('soundLine').className")

    def test_music_on_a_mac(self):
        text, cls = self.line(app="Music", message="", trouble=None, compat="", clicking=True)
        self.assertEqual(text, "Sound: Apple Music (the Music app)\nready")
        self.assertEqual(cls, "")

    def test_spotify_and_its_trouble(self):
        text, _ = self.line(app="Spotify", message="", trouble=None, compat="", clicking=True)
        self.assertEqual(text, "Sound: Spotify (the Spotify app)\nready")
        text, cls = self.line(app="Spotify", trouble={"text": "Spotify isn't open."})
        self.assertEqual(text, "Sound: Spotify (the Spotify app)\nSpotify isn't open.")
        self.assertEqual(cls, "warn")

    def test_untested_or_library_only(self):
        text, _ = self.line(app="Music", message="", trouble=None, compat="Not tested.", clicking=True)
        self.assertIn("not tested on this computer yet", text)
        text, _ = self.line(app="Music", message="", trouble=None, compat="", clicking=False)
        self.assertIn("only songs in your Music library", text)
        text, _ = self.line(app="Music", message="Sound needs a Mac with the Music app.")
        self.assertIn("Sound needs a Mac with the Music app.", text)


class SoundChoice(PageCase):
    """A Mac with both Music and Spotify: the Sound line is a choice."""

    def setUp(self):
        super().setUp()
        import shutil, sys, tempfile
        if sys.platform != "darwin":
            self.skipTest("Music and Spotify side by side are on a Mac")
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "component"))
        from test_spotify_mac import FakeSpotify
        place = tempfile.mkdtemp(prefix="Spotify.app")
        self.addCleanup(shutil.rmtree, place, True)
        self.g.SPOTIFY_MAC = (place,)
        self.g.osa = FakeSpotify(self.clock).run

    def test_choose_spotify_and_back(self):
        tv = self.tv()
        self.assertTrue(tv.is_visible("#soundPick"))
        self.assertEqual(tv.eval_on_selector_all("#soundPick option", "o => o.map(x => x.textContent)"),
                         ["Apple Music (the Music app)", "Spotify (the Spotify app)"])
        self.choose(tv, "soundPick", "Spotify")
        tv.wait_for_function("S.app === 'Spotify'")
        self.assertEqual(self.g.PLAYER.app.name, "Spotify")
        self.choose(tv, "soundPick", "Music")
        tv.wait_for_function("S.app === 'Music'")

    def test_only_music_is_plain_text(self):
        self.g.SPOTIFY_MAC = ("/nowhere/Spotify.app",)
        tv = self.tv()
        self.assertTrue(tv.is_hidden("#soundPick"))
        self.assertTrue(tv.inner_text("#soundLine").startswith("Sound: Apple Music (the Music app)"))


class HelpAndUpdates(PageCase):
    def test_make_a_report_and_write_an_email(self):
        import sys
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "component"))
        from test_help import STAND_IN
        os.makedirs(os.path.dirname(self.path("songster_report.py")), exist_ok=True)
        with open(self.path("songster_report.py"), "w") as f:
            f.write(STAND_IN)
        opened = []
        self.g.OPEN["it"] = lambda target, reveal=False: opened.append((target, reveal))
        tv = self.tv()
        self.reach(tv, "#said")
        self.assertTrue(tv.is_hidden("#reportDone"))
        tv.fill("#said", "The third song never started")
        tv.click("#makeReport")
        tv.wait_for_selector("text=Making the report")
        self.assertTrue(tv.is_disabled("#makeReport"))
        open(self.path("go"), "w").close()
        tv.wait_for_selector("text=Your report is ready: Songster report 2026-12-31 10.00.zip")
        self.assertEqual(self.read("said.txt"), "The third song never started")
        self.assertEqual(tv.input_value("#said"), "The third song never started")  # kept
        tv.click("#emailReport")
        tv.wait_for_function("true")
        self.until_opened = lambda: len(opened) >= 2
        for _ in range(100):
            if len(opened) >= 2:
                break
            tv.wait_for_timeout(20)
        self.assertTrue(opened[0][0].startswith("mailto:"))
        self.assertEqual(tv.evaluate(LAYOUT), [])

    def test_an_update_and_whats_new(self):
        self.g.HELP["update"].update(newest="2.13.0", checked=True,
                                     news=["## 2.13.0", "- Snow on the start page", "## 2.12.1", "- A fix"])
        self.g.RELEASE = "2.12.0"
        tv = self.tv()
        tv.click("#menuBtn")
        tv.click("text=2.13.0 is out")                               # the notes are open right away
        tv.wait_for_selector("text=Songster 2.13.0 is available (you have 2.12.0).")
        self.assertTrue(tv.is_hidden("#seeNews"))
        self.assertTrue(tv.is_visible("text=Snow on the start page"))
        self.assertEqual(tv.locator("#newsList li.head").all_inner_texts(), ["2.13.0", "2.12.1"])
        tv.click("#updateNow")
        tv.wait_for_selector("#updateSays:has-text('double-click update_songster')")
        tv.click("#notNow")
        self.assertTrue(tv.is_hidden("#newsBox"))
        tv.click("#seeNews")
        self.assertTrue(tv.is_visible("text=Snow on the start page"))
        self.assertEqual(tv.evaluate(LAYOUT), [])

    def test_many_versions_and_update_now_stays_in_sight(self):
        news = [x for n in range(12) for x in ("## 3.%d.0" % (20 - n), "- Something new " * 12, "- A fix")]
        self.g.HELP["update"].update(newest="3.20.0", checked=True, news=news)
        tv = self.tv()
        self.reach(tv, "#checkUpdates")
        self.assertEqual(tv.locator("#newsList li.head").count(), 12)
        self.assertLess(tv.locator("#updateNow").bounding_box()["y"], tv.viewport_size["height"] - 60)
        self.assertEqual(tv.evaluate(LAYOUT), [])

    def test_after_an_update_the_new_versions_notes_are_shown(self):
        self.g.HELP["update"]["result"] = {"ok": True, "version": "3.9.0", "crashed": False, "news": [
            "## 3.9.0", "- End a game early", "## 3.8.1", "- <b>A fix</b>"]}
        tv = self.tv()
        tv.wait_for_selector("text=Songster is now 3.9.0.")
        self.assertEqual(tv.locator("#resultNewsList li.head").all_inner_texts(), ["3.9.0", "3.8.1"])
        self.assertTrue(tv.is_visible("text=<b>A fix</b>"))          # text, never as HTML
        self.assertEqual(tv.evaluate(LAYOUT), [])
        tv.click("#updateResultOk")
        self.assertTrue(tv.is_hidden("#resultNews"))

    def test_update_now_under_the_starter(self):
        from unittest import mock
        stopped = []
        self.g.EXIT["it"] = stopped.append
        self.g.HELP["update"].update(newest="2.13.0", checked=True, news=["## 2.13.0", "- Snow"])
        tv = self.tv()
        self.reach(tv, "#updateNow")
        with mock.patch.dict(os.environ, {"SONGSTER_STARTER": "1"}):
            tv.click("#updateNow")
            tv.wait_for_selector("text=Updating. This takes about a minute")
        self.assertTrue(tv.is_disabled("#updateNow"))
        self.assertTrue(tv.is_hidden("#oops"))

    def test_the_last_update_is_told(self):
        self.g.HELP["update"]["result"] = {"ok": False, "version": "2.12.0", "crashed": True}
        tv = self.tv()
        tv.wait_for_selector("text=The update didn't work, so you still have 2.12.0. Nothing was lost.")
        self.assertTrue(tv.is_visible("#updateReport"))
        self.assertTrue(tv.is_hidden("#resultNews"))
        tv.click("#updateResultOk")
        self.assertTrue(tv.is_hidden("#updateResult"))

    def test_the_sound_test_is_shown(self):
        self.g.HELP["sound"].update(busy=False, done="3 of 4 songs played. Make a report, so that it can be fixed.",
                                    results=[{"song": "a-ha - Take On Me", "ok": True, "said": "plays: Take on Me"},
                                             {"song": "Antonio Vivaldi - Spring", "ok": False, "said": "it didn't start"}])
        tv = self.tv()
        self.reach(tv, "#soundTest")
        tv.wait_for_selector("text=3 of 4 songs played")
        self.assertEqual(tv.locator("#soundList li").all_inner_texts(),
                         ["✓ a-ha - Take On Me: plays: Take on Me", "✗ Antonio Vivaldi - Spring: it didn't start"])
        self.assertTrue(tv.is_enabled("#soundTest"))
        self.assertEqual(tv.evaluate(LAYOUT), [])


class EveryIdOnce(PageCase):
    def test_no_id_is_used_twice(self):
        tv = self.tv()
        twice = tv.evaluate("""(() => { const seen = {}, twice = [];
            for (const e of document.querySelectorAll('[id]')) { if (seen[e.id]) twice.push(e.id); seen[e.id] = 1 }
            return twice })()""")
        self.assertEqual(twice, [])

    def test_close_songster(self):
        stopped = []
        self.g.EXIT["it"] = stopped.append
        tv = self.tv()
        self.reach(tv, "#closeSongster")
        tv.click("#closeSongster")
        tv.wait_for_selector("text=Songster is closed. You can close this page.")
        self.assertTrue(tv.is_disabled("#closeSongster"))
        tv.wait_for_function("true")
        for _ in range(100):
            if stopped:
                break
            tv.wait_for_timeout(20)
        self.assertEqual(stopped, [0])


class HarderTowardsTheEnd(PageCase):
    def test_the_setting_is_sent_and_remembered(self):
        tv = self.tv()
        self.assertEqual(tv.input_value("#rising"), "")
        self.choose(tv, "rising", "grow")
        self.assertEqual(tv.evaluate("settings().rising"), "grow")
        self.g.LAST.update(self.settings("Aino", "Mikko", rising="grow"))  # as a game saves them
        tv.reload()
        tv.wait_for_function("S && S.last")
        self.assertEqual(tv.input_value("#rising"), "grow")


class GoingBack(PageCase):
    def test_earlier_versions_to_go_back_to(self):
        self.g.HELP["update"].update(checked=True, older=["3.3.0", "3.2.0"])
        tv = self.tv()
        self.reach(tv, "#backBox")
        tv.wait_for_selector("#backBox", state="visible")
        self.assertEqual(tv.locator("#backTo option").all_inner_texts(), ["Songster 3.3.0", "Songster 3.2.0"])
        tv.on("dialog", lambda d: d.dismiss())                      # "Go back to ...?" No
        tv.click("#goBack")
        self.assertFalse(self.g.os.path.exists(self.path("data/update_wanted.json")))
        self.assertEqual(tv.evaluate(LAYOUT), [])

    def test_nothing_to_go_back_to(self):
        self.g.HELP["update"].update(checked=True, older=[])
        tv = self.tv()
        self.assertTrue(tv.is_hidden("#backBox"))


class JoiningAfterWifi(PageCase):
    def test_the_qr_code_changes_when_the_computer_joins_a_wifi(self):
        self.g.refresh_join("127.0.0.1")
        tv = self.tv()
        tv.wait_for_selector("#offline1", state="visible")
        self.assertIn("127.0.0.1", tv.inner_text("#link"))
        self.g.refresh_join("192.168.1.23")
        self.g.changed()
        tv.wait_for_function("document.getElementById('link').textContent.includes('192.168.1.23')")
        self.assertTrue(tv.is_hidden("#offline1"))
        self.assertEqual(tv.evaluate(LAYOUT), [])


class OneScreenStartPage(PageCase):
    """3.6.0: the start page fits one screen; the rest is in the menu and the panels."""

    def test_no_scrolling_on_a_laptop_screen(self):
        tv = self.tv(1440, 900)
        for i, n in enumerate(("Aino", "Mikko", "Liisa")):
            tv.locator("#names input").nth(i).fill(n)
        tv.wait_for_timeout(300)
        self.assertLessEqual(tv.evaluate("document.documentElement.scrollHeight"), 900)
        self.assertTrue(tv.is_visible("#begin") and tv.is_visible(".right .phones") and tv.is_visible("#goal"))
        self.assertEqual(tv.evaluate(LAYOUT), [])

    def test_the_menu_opens_and_closes(self):
        tv = self.tv()
        tv.click("#menuBtn")
        self.assertTrue(tv.is_visible("#menu"))
        tv.mouse.click(200, 500)                                    # somewhere else
        self.assertTrue(tv.is_hidden("#menu"))
        tv.click("#menuBtn")
        tv.keyboard.press("Escape")
        self.assertTrue(tv.is_hidden("#menu"))
        tv.click("#menuBtn")
        tv.click("[data-open='addPanel']")
        self.assertTrue(tv.is_visible("#addArtist") and tv.is_hidden("#menu"))
        tv.click("#addPanel [data-close]")
        self.assertTrue(tv.is_hidden("#addPanel"))

    def test_an_update_puts_a_dot_on_the_menu(self):
        self.g.HELP["update"].update(checked=True, newest="9.9.9")
        tv = self.tv()
        tv.wait_for_selector("#menuDot", state="visible")
        tv.click("#menuBtn")
        self.assertIn("9.9.9 is out", tv.inner_text("#menu"))

    def test_the_summary_follows_the_settings(self):
        tv = self.tv()
        self.assertIn("2 tokens", tv.inner_text("#summary"))
        self.choose(tv, "tokens", "1")
        self.choose(tv, "phones", "passed")
        text = tv.inner_text("#summary")
        self.assertIn("1 tokens", text)
        self.assertIn("one phone passed around", text)

    def test_the_short_leaderboard_opens_the_whole(self):
        self.g.RESULTS[:] = [{"began": 1, "time": 2, "game": "lightning", "goal": 5, "kids": False,
                              "film": False, "winner": "Aino", "players": [
                                  {"name": n, "tiles": 5 if n == "Aino" else 3, "turns": 5, "placed": 4,
                                   "named": 1, "stolen": 0, "knew": 0, "points": 0,
                                   "place": 1 if n == "Aino" else None} for n in ("Aino", "Mikko")]}]
        tv = self.tv()
        tv.wait_for_selector("#boardMini >> text=Aino")
        self.assertIn("1 win", tv.inner_text("#boardMini"))
        tv.click("text=All games, tokens and hits")
        tv.wait_for_selector("#boardBox >> text=Right place")

    def test_how_the_last_update_went_opens_by_itself(self):
        self.g.HELP["update"]["result"] = {"ok": True, "version": "3.6.0", "crashed": False}
        tv = self.tv()
        tv.wait_for_selector("#helpPanel", state="visible")
        self.assertIn("Songster is now 3.6.0", tv.inner_text("#helpPanel"))


class InGameScreens(PageCase):
    """3.6.0: the game fits the screen, also 8 players on a 720p TV with a long timeline."""

    def test_eight_players_on_a_small_tv(self):
        names = ["Aino-Maria", "Mikko", "Liisa", "Pekka", "Hempukka", "Keisari", "Iso-A", "Tuuli"]
        for phase in ("guess", "steal", "revealed"):
            with self.subTest(phase):
                game = self.a_game(*names, cards=9, phase=phase, tokens=2, steal=15, goal=15)
                self.show(game)
                tv = self.tv(1280, 720)
                tv.wait_for_timeout(300)
                self.assertLessEqual(tv.evaluate("document.documentElement.scrollHeight"), 720)
                self.assertEqual(tv.evaluate(LAYOUT), [])
                tops = tv.evaluate("[...document.querySelectorAll('#teams .team')].map(e => e.offsetTop)")
                self.assertEqual(len(set(tops)), 1, "the player boxes are in one row")


class EndingEarly(PageCase):
    """3.9.0: End game asks: end and count it, save it for later, or keep playing."""

    def test_keep_playing_save_and_continue(self):
        self.show(self.a_game("Aino", "Mikko", cards=2))
        tv = self.tv()
        tv.click("#quit")
        tv.wait_for_selector("#endPanel", state="visible")
        tv.click("#endPanel >> text=Keep playing")
        self.assertTrue(tv.is_hidden("#endPanel"))
        self.assertIsNotNone(self.g.GAME)
        tv.click("#quit")
        tv.click("#endSave")
        tv.wait_for_selector("#savedBox >> text=Aino, Mikko")
        self.assertIsNone(self.g.GAME)
        self.assertEqual(self.g.RESULTS, [])                            # not counted
        tv.click("#savedBox >> text=Continue")
        tv.wait_for_selector("#table", state="visible")
        self.assertEqual([t["name"] for t in self.g.GAME.d["teams"]], ["Aino", "Mikko"])
        self.assertEqual(tv.evaluate(LAYOUT), [])

    def test_end_and_count_it(self):
        game = self.a_game("Aino", "Mikko", cards=2, phase="revealed")
        self.show(game)
        tv = self.tv()
        tv.click("#quit")
        tv.click("#endCount")
        tv.wait_for_selector("#setup", state="visible")
        self.assertIsNone(self.g.GAME)


class DefaultSettings(PageCase):
    def test_defaults_are_one_screen_and_a_minute_and_a_half(self):
        tv = self.tv()
        self.assertEqual((tv.input_value("#screens"), tv.input_value("#turnTime")), ("1", "90"))

    def test_the_defaults_button_puts_everything_back(self):
        tv = self.tv()
        for name, value in (("tokens", "0"), ("earn", "all"), ("screens", "2"), ("mode", "metal,4"),
                            ("era", "80s"), ("level", "hard"), ("goal", "lightning,3"), ("equal", "")):
            self.choose(tv, name, value)
        tv.click("#defaults")
        got = {k: tv.input_value("#" + k) for k in ("tokens", "earn", "screens", "mode", "era", "level", "turnTime",
                                                    "goal", "equal")}
        self.assertEqual(got, {"tokens": "2", "earn": "names", "screens": "1", "mode": "", "era": "all",
                               "level": "normal", "turnTime": "90", "goal": "classic,10", "equal": "1"})
        # decided with the user on 2027-01-02: the classic rules, but everyone gets equal turns
        self.assertEqual(tv.inner_text("#rulesNow"), "Rules: classic, except everyone gets equal turns")

    def test_throw_it_away(self):
        self.show(self.a_game("Aino", "Mikko", cards=2))
        tv = self.tv()
        tv.click("#quit")
        tv.once("dialog", lambda d: d.dismiss())                       # "Throw this game away?" No
        tv.click("#endDiscard")
        self.assertIsNotNone(self.g.GAME)
        tv.once("dialog", lambda d: d.accept())
        tv.click("#endDiscard")
        tv.wait_for_selector("#setup", state="visible")
        self.assertIsNone(self.g.GAME)
        self.assertEqual(self.g.RESULTS, [])


class HelpPanelOrder(PageCase):
    """2027-01-01: the controls and what the newest version brings come first; the notes of
    every installed version (a long list after a big update) at the bottom."""

    def test_controls_first_the_long_list_last(self):
        self.g.HELP["update"].update(checked=True, newest="9.9.9", news=["## 9.9.9", "- Snow"], older=["3.9.0"],
                                     result={"ok": True, "version": "3.10.0", "crashed": False,
                                             "news": ["## 3.10.0", "- A", "## 3.9.0", "- B"]})
        tv = self.tv()
        tv.wait_for_selector("#helpPanel", state="visible")
        order = tv.evaluate("""['updateResult', 'checkUpdates', 'newsBox', 'backBox', 'resultNews']
            .map(id => document.getElementById(id)).map(e => [...document.querySelectorAll('#helpBox *')].indexOf(e))""")
        self.assertEqual(order, sorted(order))


class PlaceCountedAsRight(PageCase):
    def wrong_reveal(self):
        game = self.a_game("Aino", "Mikko", cards=2)
        for t in game.d["teams"]:
            t["tokens"] = 0                             # nobody can steal: straight to the answer
        years = [c["year"] for c in game.d["teams"][0]["cards"]]
        game.d["song"]["year"] = max(years) + 5        # after both cards: the first place is wrong
        game.place({"gap": 0})
        game.lock({})
        self.show(game)
        return game

    def test_the_main_screen_counts_it_and_can_undo(self):
        game = self.wrong_reveal()
        tv, aino = self.tv(), self.phone_page("Aino")
        tv.wait_for_selector("#award")
        self.assertIn("Count the place as right", tv.inner_text("#award"))
        self.assertEqual(aino.locator("text=Count the place as right").count(), 0)   # not on phones
        tv.click("#award")
        tv.wait_for_selector("text=Right! Aino keeps the card.")
        tv.wait_for_selector("#awarded")
        self.assertEqual(len(self.g.GAME.d["teams"][0]["cards"]), 3)
        self.assertEqual(tv.evaluate(LAYOUT), [])
        tv.click("text=Undo: the place was wrong")
        tv.wait_for_selector("text=Not there. The card is gone.")
        self.assertEqual(len(self.g.GAME.d["teams"][0]["cards"]), 2)

    def test_not_offered_when_the_place_was_right(self):
        game = self.a_game("Aino", "Mikko", cards=2)
        for t in game.d["teams"]:
            t["tokens"] = 0                             # nobody can steal: straight to the answer
        game.d["song"]["year"] = max(c["year"] for c in game.d["teams"][0]["cards"]) + 5
        game.place({"gap": 2})
        game.lock({})
        self.show(game)
        tv = self.tv()
        tv.wait_for_selector("text=Right! Aino keeps the card.")
        self.assertEqual(tv.locator("#award").count(), 0)


class RevealMoves(PageCase):
    """The reveal moves once: the year turns over, a right card lands, a wrong place shakes."""

    def game_at_the_lock(self):
        game = self.a_game("Aino", "Mikko", cards=2)
        for t in game.d["teams"]:
            t["tokens"] = 0
        game.d["song"]["year"] = max(c["year"] for c in game.d["teams"][0]["cards"]) + 5
        self.show(game)
        return game

    def test_once_per_reveal(self):
        game = self.game_at_the_lock()
        tv = self.tv()
        tv.wait_for_selector("text=Lock in")
        game.place({"gap": 2})
        game.lock({})
        self.g.changed()
        tv.wait_for_selector(".big.flip")
        self.assertEqual(tv.locator(".card.new.arrive").count(), 1)
        self.assertEqual(tv.locator("#teams .team.on .n b.bump").count(), 1)   # 2 tiles became 3
        self.g.changed()                                                    # news that changes nothing
        tv.wait_for_timeout(1200)
        self.assertEqual(tv.locator(".big.flip, .card.arrive, .bump").count(), 0)
        self.assertEqual(tv.evaluate(LAYOUT), [])

    def test_a_wrong_place_shakes_and_counting_it_right_moves_again(self):
        game = self.game_at_the_lock()
        tv = self.tv()
        tv.wait_for_selector("text=Lock in")
        game.place({"gap": 0})
        game.lock({})
        self.g.changed()
        tv.wait_for_selector(".gap.me.miss")
        self.assertEqual(tv.locator(".card.arrive").count(), 0)
        tv.wait_for_timeout(300)
        tv.click("#award")
        tv.wait_for_selector(".card.new.arrive")

    def test_still_for_reduced_motion(self):
        game = self.game_at_the_lock()
        tv = self.tv()
        tv.emulate_media(reduced_motion="reduce")
        tv.wait_for_selector("text=Lock in")
        game.place({"gap": 2})
        game.lock({})
        self.g.changed()
        tv.wait_for_selector(".big.flip")
        self.assertEqual(tv.eval_on_selector(".big.flip", "e => getComputedStyle(e).animationName"), "none")
        self.assertEqual(tv.eval_on_selector(".card.arrive", "e => getComputedStyle(e).animationName"), "none")


class SongsAndLibrary(PageCase):
    """The menu's Songs and library: search, filters, headings, Leave out and Remove."""

    def panel(self):
        tv = self.tv(1440, 900)
        tv.evaluate("openPanel('libPanel')")
        tv.wait_for_selector("#libRows tr")
        return tv

    def shown(self, tv):
        return tv.evaluate("[...document.querySelectorAll('#libRows tr')].map(r => [+r.children[0].textContent, r.children[1].textContent, r.children[2].textContent])")

    def test_search_filters_and_headings(self):
        tv = self.panel()
        every = len(self.g.SONGS)
        self.assertIn("%d songs, the first 50 shown" % every, tv.inner_text("#libFound"))
        song = next(s for s in self.g.SONGS.values() if s["year"] >= 1960)
        tv.fill("#libQ", song["title"])
        tv.wait_for_timeout(200)
        self.assertIn([song["year"], song["title"], song["artist"]], self.shown(tv))
        tv.fill("#libQ", "")
        tv.click("#libEras button:has-text('1980s')")
        years = [r[0] for r in self.shown(tv)]
        self.assertTrue(years and all(1980 <= y < 1990 for y in years))
        tv.click("#libPanel th[data-k='1']")                              # Year again: newest first
        years = [r[0] for r in self.shown(tv)]
        self.assertEqual(years, sorted(years, reverse=True))
        tv.click("#libClear")
        tv.select_option("#libRegion", "FI")
        region = {(s["title"], s["artist"]): s["region"] for s in self.g.SONGS.values()}
        self.assertTrue(self.shown(tv) and all(region[(r[1], r[2])] == "FI" for r in self.shown(tv)))
        self.assertEqual(tv.evaluate(LAYOUT), [])

    def test_an_artist_shows_only_their_songs(self):
        tv = self.panel()
        artist = tv.locator("#libRows .who").first.inner_text()
        tv.locator("#libRows .who").first.click()
        self.assertEqual(tv.input_value("#libQ"), artist)
        self.assertTrue(all(artist.lower() in (r[1] + " " + r[2]).lower() for r in self.shown(tv)))

    def test_leave_out_and_put_back(self):
        tv = self.panel()
        title = self.shown(tv)[0][1]
        song = next(i for i, s in self.g.SONGS.items() if s["title"] == title)
        tv.locator("#libRows tr").first.locator("text=Leave out").click()
        tv.wait_for_function("id => LIB.rows.some(r => r[0] === id && r[8] === 'out')", arg=song)
        self.assertIn(song, self.g.BAD)
        tv.select_option("#libFrom", "out")
        self.assertEqual([r[1] for r in self.shown(tv)], [title])
        tv.click("text=Put back")
        tv.wait_for_function("() => !document.querySelectorAll('#libRows tr').length")
        self.assertNotIn(song, self.g.BAD)

    def test_removing_a_song_added_by_you(self):
        self.g.SONGS["Aino Band - Kesä"] = dict(next(iter(self.g.SONGS.values())), id="Aino Band - Kesä", artist="Aino Band",
                                                title="Kesä", year=2001, **{"from": "added"})
        removed = []
        self.g.remove_added = lambda song_id: (removed.append(song_id), self.g.SONGS.pop(song_id))
        tv = self.panel()
        tv.select_option("#libFrom", "added")
        self.assertEqual([r[1] for r in self.shown(tv)], ["Kesä"])
        self.assertEqual(tv.locator("#libRows >> text=Leave out").count(), 0)     # added songs are removed instead
        tv.once("dialog", lambda d: d.accept())
        tv.click("#libRows >> text=Remove")
        tv.wait_for_function("() => !document.querySelectorAll('#libRows tr').length")
        self.assertEqual(removed, ["Aino Band - Kesä"])


class AskForSongsPage(PageCase):
    def test_the_button_sends_what_is_typed_and_says_what_to_do(self):
        asked = []
        self.g.ask_for_songs = lambda artist, title, genre: asked.append((artist, title, genre))
        tv = self.tv()
        tv.evaluate("openPanel('addPanel')")
        self.assertIn("only on this computer", tv.inner_text("#addPanel"))
        tv.fill("#addArtist", "Aino Band")
        tv.fill("#addTitle", "Kesä")
        tv.click("#askSongs")
        tv.wait_for_selector("text=An email opened with the songs in it")
        self.assertEqual(asked[0][:2], ("Aino Band", "Kesä"))
        self.assertEqual(self.g.ADDED.get("busy"), False)                 # asking adds nothing
        self.assertEqual(tv.evaluate(LAYOUT), [])
