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
        tv.wait_for_function("t => document.getElementById('historyText').textContent.includes(t)",
                             arg={"on": "on.", "off": "off.", "": "not checked"}.get(state, "") if not (busy or error) else
                             ("opening" if busy else error[:20]))
        return tv.inner_text("#historyLine")

    def test_each_state_and_its_buttons(self):
        tv = self.tv()
        tv.wait_for_selector("#historyLine:not([hidden])")
        self.assertIn("not checked yet", self.line(tv, ""))
        self.assertTrue(tv.is_visible("#historyCheck"))
        self.assertFalse(tv.is_visible("#historyDo"))         # nothing to turn before it is known
        self.assertIn("Turn off", self.line(tv, "on"))
        self.assertIn("warn", tv.get_attribute("#historyLine", "class"))
        tv.click("#historyDo")
        self.assertIn("Turn back on", self.line(tv, "off"))
        self.assertNotIn("warn", tv.get_attribute("#historyLine", "class") or "")
        tv.click("#historyDo")
        tv.click("#historyCheck")
        tv.wait_for_timeout(300)
        self.assertEqual(self.asked, ["off", "on", "check"])
        self.line(tv, "off", busy="off")
        self.assertFalse(tv.is_visible("#historyDo") or tv.is_visible("#historyCheck"))
        self.assertIn("Music > Settings", self.line(tv, "unknown", error="Couldn't read Music's settings. See Music > Settings > General > Use Listening History."))
        self.assertEqual(tv.evaluate(LAYOUT), [])

    def test_hidden_with_spotify_or_on_windows(self):
        self.g.LISTENING["here"] = False
        tv = self.tv()
        tv.wait_for_selector("#soundLine")
        tv.wait_for_timeout(300)
        self.assertFalse(tv.is_visible("#historyLine"))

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
