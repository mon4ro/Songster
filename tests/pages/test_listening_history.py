"""The start page's line about Apple Music's listening history."""
from browser import PageCase, LAYOUT


class HistoryLine(PageCase):
    def setUp(self):
        super().setUp()
        self.g.LISTENING.update(here=True, state="", busy="", error="")
        self.player.clicker = object()
        self.asked = []
        self.g.start_history = lambda what: self.asked.append(what)

    def line(self, tv, state, busy="", error=""):
        self.g.LISTENING.update(state=state, busy=busy, error=error)
        self.g.changed()
        want = "mixed" if state not in ("on", "off") else str(state == "on").lower()
        tv.wait_for_function("([w, b]) => { const s = document.getElementById('historySwitch');"
                             " return s.getAttribute('aria-checked') === w && s.classList.contains('busy') === b }",
                             arg=[want, bool(busy)])
        return tv.inner_text("#historyLine")

    def switch(self, tv):
        s = tv.locator("#historySwitch")
        return s.get_attribute("aria-checked"), s.is_disabled(), s.inner_text()

    def test_each_state_and_the_switch(self):
        tv = self.tv()
        tv.wait_for_selector("#historyLine:not([hidden])")
        self.assertIn("not checked", self.line(tv, ""))
        self.assertFalse(tv.is_visible("#historySwitch"))          # nothing to turn before it is known
        self.assertTrue(tv.is_visible("#historyCheck"))
        self.line(tv, "on")
        self.assertEqual(self.switch(tv), ("true", False, "On"))
        tv.wait_for_timeout(300)
        on = tv.locator("#historySwitch .knob").bounding_box()["x"]
        tv.click("#historySwitch")
        self.line(tv, "off")
        self.assertEqual(self.switch(tv), ("false", False, "Off"))
        tv.wait_for_timeout(300)                                   # the knob has moved to the left
        self.assertLess(tv.locator("#historySwitch .knob").bounding_box()["x"], on - 20)
        tv.click("#historySwitch")
        tv.click("#historyCheck")
        tv.wait_for_timeout(300)
        self.assertEqual(self.asked, ["off", "on", "check"])
        self.assertIn("hands off", self.line(tv, "on", busy="off"))
        self.assertTrue(tv.locator("#historySwitch").is_disabled())
        self.assertFalse(tv.is_visible("#historyCheck"))
        self.assertIn("Music > Settings", self.line(tv, "unknown", error="Change it by hand in Music > Settings > General."))
        self.assertFalse(tv.is_visible("#historySwitch"))
        self.assertIn("by hand", tv.get_attribute("#historyLine", "title"))
        self.assertEqual(tv.evaluate(LAYOUT), [])

    def test_hidden_on_windows_with_music_and_a_note_with_spotify(self):
        self.g.LISTENING["here"] = False
        tv = self.tv()
        tv.wait_for_selector("#soundLine")
        tv.wait_for_timeout(300)
        self.assertFalse(tv.is_visible("#historyLine"))
        self.player.app.name = "Spotify"
        self.g.changed()
        tv.wait_for_selector("#historyLine:not([hidden])")
        self.assertIn("Private session", tv.inner_text("#historyLine"))
        self.assertFalse(tv.is_visible("#historySwitch") or tv.is_visible("#historyCheck"))

    def test_the_menu_stays_in_its_row_in_every_state(self):
        for lang in ("en", "fi"):
            self.g.LANG["now"] = lang
            tv = self.tv(1280, 800)
            for app, st in (("Music", dict(state="on")), ("Music", dict(state="off")), ("Music", dict(state="on", busy="off")),
                            ("Music", dict(state="unknown", error="Change it by hand in Music > Settings > General.")),
                            ("Music", dict(state="")), ("Spotify", dict(state=""))):
                with self.subTest(lang=lang, app=app, **st):
                    self.player.app.name = app
                    self.g.LISTENING.update(busy="", error="")
                    self.g.LISTENING.update(**st)
                    self.g.changed()
                    tv.wait_for_timeout(900)
                    box, menu = tv.locator("#historyLine").bounding_box(), tv.locator("#menuBtn").bounding_box()
                    self.assertLess(abs((box["y"] + box["height"] / 2) - (menu["y"] + menu["height"] / 2)), 12)
                    self.assertLessEqual(menu["x"] + menu["width"], 1280)
                    self.assertEqual(tv.evaluate(LAYOUT), [])
            tv.close()

    def test_closing_while_it_is_off_reminds(self):
        closed = []
        self.g.EXIT["it"] = closed.append
        self.g.LISTENING["state"] = "off"
        tv = self.tv()
        tv.wait_for_selector("#historySwitch[aria-checked=false]")
        said = []
        tv.on("dialog", lambda d: (said.append(d.message), d.dismiss()))
        self.reach(tv, "#closeSongster")
        tv.click("#closeSongster")
        tv.wait_for_timeout(400)
        self.assertTrue(said and "still off" in said[0], said)
        self.assertEqual(closed, [])                          # dismissed: Songster stays open


class BackOnChoice(PageCase):
    def setUp(self):
        super().setUp()
        self.g.LISTENING.update(here=True, state="off", busy="", error="", on_close=False)
        self.player.clicker = object()

    def open_tab(self, tv):
        self.reach(tv, "#listenClose")

    def test_in_the_menu_only_with_music_and_kept_by_defaults(self):
        tv = self.tv()
        self.open_tab(tv)
        self.assertTrue(tv.is_visible("#listenClose"))
        self.assertFalse(tv.is_checked("#listenClose"))
        tv.check("#listenClose")
        tv.wait_for_function("() => S.history && S.history.on_close === true")
        self.assertIs(self.g.LISTENING["on_close"], True)
        self.assertTrue(tv.is_visible("#listenClose"))         # the menu stays open for it
        tv.keyboard.press("Escape")
        tv.click("#defaults")                                  # a game's settings, not this one
        self.assertIs(self.g.LISTENING["on_close"], True)
        self.player.app.name = "Spotify"
        self.g.changed()
        tv.wait_for_function("() => document.getElementById('listenCloseBox').hidden")
        self.assertEqual(tv.evaluate(LAYOUT), [])

    def test_closing_with_the_choice_says_so_and_doesnt_ask(self):
        self.g.LISTENING["on_close"] = True
        self.g.EXIT["it"] = lambda code: None
        self.g.history_back_on = lambda: None
        tv = self.tv()
        tv.wait_for_selector("#historySwitch[aria-checked=false]")
        asked = []
        tv.on("dialog", lambda d: (asked.append(d.message), d.accept()))
        self.reach(tv, "#closeSongster")
        tv.click("#closeSongster")
        tv.wait_for_function("() => document.getElementById('closeInfo').textContent.includes('back on')")
        self.assertEqual(asked, [])
