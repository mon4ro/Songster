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
        tag = "changing" if busy else {"on": "On", "off": "Off", "": "not checked"}.get(state, "couldn't read")
        tv.wait_for_function("t => document.getElementById('historyTag').textContent.includes(t)", arg=tag)
        return tv.inner_text("#historyLine")

    def test_each_state_and_its_buttons(self):
        tv = self.tv()
        tv.wait_for_selector("#historyLine:not([hidden])")
        self.assertIn("not checked", self.line(tv, ""))
        self.assertTrue(tv.is_visible("#historyCheck"))
        self.assertFalse(tv.is_visible("#historyDo"))         # nothing to turn before it is known
        self.assertIn("Turn off", self.line(tv, "on"))
        self.assertIn("warn", tv.get_attribute("#historyTag", "class"))
        tv.click("#historyDo")
        self.assertIn("Turn back on", self.line(tv, "off"))
        self.assertIn("good", tv.get_attribute("#historyTag", "class"))
        tv.click("#historyDo")
        tv.click("#historyCheck")
        tv.wait_for_timeout(300)
        self.assertEqual(self.asked, ["off", "on", "check"])
        self.line(tv, "off", busy="off")
        self.assertFalse(tv.is_visible("#historyDo") or tv.is_visible("#historyCheck"))
        self.assertIn("Music > Settings", self.line(tv, "unknown", error="Change it by hand in Music > Settings > General."))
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
        self.assertFalse(tv.is_visible("#historyDo") or tv.is_visible("#historyCheck"))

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
                    tag = ("in Spotify" if app == "Spotify" else "changing" if st.get("busy") else
                           {"on": "On", "off": "Off", "": "not checked"}.get(st["state"], "couldn't read"))
                    if lang == "en":
                        tv.wait_for_function("t => document.getElementById('historyTag').textContent.includes(t)", arg=tag)
                    tv.wait_for_timeout(900)
                    box, menu = tv.locator("#historyLine").bounding_box(), tv.locator("#menuBtn").bounding_box()
                    self.assertLess(abs((box["y"] + box["height"] / 2) - (menu["y"] + menu["height"] / 2)), 12)
                    self.assertLessEqual(menu["x"] + menu["width"], 1280)
                    self.assertEqual(tv.evaluate(LAYOUT), [])
            tv.close()

    def test_closing_while_it_is_off_reminds(self):
        closed = []
        self.g.EXIT["it"] = closed.append
        self.line(self.tv(), "off") if False else None
        self.g.LISTENING["state"] = "off"
        tv = self.tv()
        tv.wait_for_selector("text=Turn back on")
        said = []
        tv.on("dialog", lambda d: (said.append(d.message), d.dismiss()))
        self.reach(tv, "#closeSongster")
        tv.click("#closeSongster")
        tv.wait_for_timeout(400)
        self.assertTrue(said and "still off" in said[0], said)
        self.assertEqual(closed, [])                          # dismissed: Songster stays open
